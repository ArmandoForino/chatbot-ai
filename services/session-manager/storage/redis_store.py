"""Redis session store (hot storage)."""

import json
from datetime import datetime
from typing import List, Dict, Any, Optional
import redis.asyncio as aioredis
import structlog

from config import config
from shared.utils.id_generator import generate_message_id

logger = structlog.get_logger()


class RedisSessionStore:
    """Hot storage for sessions in Redis."""

    def __init__(self, redis_client: aioredis.Redis):
        self.redis = redis_client
        self.ttl = config.session_ttl

    def _session_key(self, session_id: str) -> str:
        return f"session:{session_id}"

    def _messages_key(self, session_id: str) -> str:
        return f"session:{session_id}:messages"

    def _metadata_key(self, session_id: str) -> str:
        return f"session:{session_id}:metadata"

    def _user_sessions_key(self, user_id: str) -> str:
        return f"user:{user_id}:sessions"

    async def create_session(
        self,
        session_id: str,
        user_id: Optional[str] = None,
        title: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Create a new session."""
        now = datetime.utcnow()
        session = {
            "session_id": session_id,
            "user_id": user_id,
            "title": title,
            "status": "active",
            "message_count": 0,
            "total_tokens_used": 0,
            "metadata": metadata or {},
            "created_at": now.isoformat(),
            "last_activity_at": now.isoformat(),
        }

        # Store session metadata
        await self.redis.hset(
            self._metadata_key(session_id),
            mapping={k: json.dumps(v) if isinstance(v, (dict, list)) else str(v) if v is not None else ""
                     for k, v in session.items()}
        )
        await self.redis.expire(self._metadata_key(session_id), self.ttl)

        # Add to user sessions index if user_id provided
        if user_id:
            await self.redis.sadd(self._user_sessions_key(user_id), session_id)
            await self.redis.expire(self._user_sessions_key(user_id), self.ttl * 2)  # Keep index longer

        logger.info("session_created_in_redis", session_id=session_id)

        # Return session with datetime objects (not ISO strings) for consistency with get_session
        session["created_at"] = now
        session["last_activity_at"] = now
        return session

    async def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        """Get session from Redis."""
        data = await self.redis.hgetall(self._metadata_key(session_id))

        if not data:
            return None

        session = {}
        for k, v in data.items():
            key = k if isinstance(k, str) else k.decode()
            value = v if isinstance(v, str) else v.decode()

            if key in ["metadata"]:
                try:
                    session[key] = json.loads(value) if value else {}
                except json.JSONDecodeError:
                    session[key] = {}
            elif key in ["message_count", "total_tokens_used"]:
                session[key] = int(value) if value else 0
            elif key in ["created_at", "last_activity_at"]:
                session[key] = datetime.fromisoformat(value) if value else datetime.utcnow()
            else:
                session[key] = value if value else None

        return session

    async def update_session(
        self,
        session_id: str,
        title: Optional[str] = None,
        status: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Optional[Dict[str, Any]]:
        """Update session in Redis."""
        exists = await self.redis.exists(self._metadata_key(session_id))
        if not exists:
            return None

        updates = {"last_activity_at": datetime.utcnow().isoformat()}

        if title is not None:
            updates["title"] = title
        if status is not None:
            updates["status"] = status
        if metadata is not None:
            updates["metadata"] = json.dumps(metadata)

        await self.redis.hset(self._metadata_key(session_id), mapping=updates)
        await self.redis.expire(self._metadata_key(session_id), self.ttl)

        return await self.get_session(session_id)

    async def add_message(
        self,
        session_id: str,
        role: str,
        content: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Add message to session."""
        message_id = generate_message_id()
        now = datetime.utcnow()

        message = {
            "message_id": message_id,
            "session_id": session_id,
            "role": role,
            "content": content,
            "timestamp": now.isoformat(),
            "metadata": metadata or {},
        }

        # Check message count and enforce limit
        messages_key = self._messages_key(session_id)
        current_count = await self.redis.llen(messages_key)

        if current_count >= config.max_messages_per_session:
            # Remove oldest message to make room for new one
            removed = await self.redis.lpop(messages_key)
            if removed:
                logger.debug(
                    "message_truncated",
                    session_id=session_id,
                    limit=config.max_messages_per_session
                )

        # Add to messages list
        await self.redis.rpush(
            messages_key,
            json.dumps(message)
        )
        await self.redis.expire(messages_key, self.ttl)

        # Update session
        await self.redis.hincrby(self._metadata_key(session_id), "message_count", 1)
        await self.redis.hset(
            self._metadata_key(session_id),
            "last_activity_at",
            now.isoformat()
        )
        await self.redis.expire(self._metadata_key(session_id), self.ttl)

        logger.debug("message_added", session_id=session_id, message_id=message_id)

        return message

    async def get_messages(
        self,
        session_id: str,
        limit: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """Get messages from session."""
        if limit:
            data = await self.redis.lrange(self._messages_key(session_id), -limit, -1)
        else:
            data = await self.redis.lrange(self._messages_key(session_id), 0, -1)

        messages = []
        for item in data:
            try:
                msg_data = json.loads(item)
                if "timestamp" in msg_data and isinstance(msg_data["timestamp"], str):
                    msg_data["timestamp"] = datetime.fromisoformat(msg_data["timestamp"])
                messages.append(msg_data)
            except json.JSONDecodeError:
                continue

        return messages

    async def delete_session(self, session_id: str) -> bool:
        """Delete session from Redis."""
        # Get session first to find user_id
        session = await self.get_session(session_id)

        keys_deleted = await self.redis.delete(
            self._metadata_key(session_id),
            self._messages_key(session_id)
        )

        # Remove from user sessions index if user_id exists
        if session and session.get("user_id"):
            await self.redis.srem(self._user_sessions_key(session["user_id"]), session_id)

        if keys_deleted > 0:
            logger.info("session_deleted_from_redis", session_id=session_id)
            return True
        return False

    async def list_sessions(
        self,
        user_id: Optional[str] = None,
        limit: int = 20,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        """List sessions from Redis."""
        sessions = []
        cursor = 0

        while True:
            cursor, keys = await self.redis.scan(
                cursor,
                match="session:*:metadata",
                count=100
            )

            for key in keys:
                key_str = key if isinstance(key, str) else key.decode()
                session_id = key_str.split(":")[1]
                session = await self.get_session(session_id)

                if session:
                    if user_id is None or session.get("user_id") == user_id:
                        sessions.append(session)

            if cursor == 0:
                break

        # Sort by last activity
        sessions.sort(
            key=lambda s: s.get("last_activity_at", datetime.min),
            reverse=True
        )

        return sessions[offset:offset + limit]

    async def session_exists(self, session_id: str) -> bool:
        """Check if session exists in Redis."""
        return await self.redis.exists(self._metadata_key(session_id)) > 0

    async def update_token_usage(self, session_id: str, tokens_used: int) -> bool:
        """Update total tokens used for a session."""
        exists = await self.redis.exists(self._metadata_key(session_id))
        if not exists:
            return False

        await self.redis.hincrby(self._metadata_key(session_id), "total_tokens_used", tokens_used)
        await self.redis.expire(self._metadata_key(session_id), self.ttl)

        logger.debug("tokens_updated", session_id=session_id, tokens_added=tokens_used)
        return True

    async def get_user_sessions(self, user_id: str) -> List[str]:
        """Get all session IDs for a user using index."""
        session_ids = await self.redis.smembers(self._user_sessions_key(user_id))
        return [sid if isinstance(sid, str) else sid.decode() for sid in session_ids]
