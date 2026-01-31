"""Session Manager service client."""

from typing import Optional, List, Dict, Any
from shared.utils.http_client import ServiceClient
import structlog

logger = structlog.get_logger()


class SessionClient(ServiceClient):
    """Client for Session Manager service."""

    async def create_session(
        self,
        session_id: str,
        user_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Create a new session."""
        data = {
            "session_id": session_id,
            "user_id": user_id,
            "metadata": metadata or {},
        }
        try:
            return await self.post("/sessions", data)
        except Exception as e:
            logger.error("create_session_failed", session_id=session_id, error=str(e))
            # Return minimal session info on failure
            return {"session_id": session_id, "user_id": user_id}

    async def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        """Get session details."""
        try:
            return await self.get(f"/sessions/{session_id}")
        except Exception as e:
            logger.warning("get_session_failed", session_id=session_id, error=str(e))
            return None

    async def add_message(
        self,
        session_id: str,
        role: str,
        content: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Add a message to session."""
        data = {
            "role": role,
            "content": content,
            "metadata": metadata or {},
        }
        try:
            return await self.post(f"/sessions/{session_id}/messages", data)
        except Exception as e:
            logger.error(
                "add_message_failed",
                session_id=session_id,
                role=role,
                error=str(e),
            )
            return {"role": role, "content": content}

    async def get_messages(
        self,
        session_id: str,
        limit: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """Get messages from session."""
        params = {}
        if limit:
            params["limit"] = limit

        try:
            result = await self.get(f"/sessions/{session_id}/messages", params=params)
            return result.get("messages", [])
        except Exception as e:
            logger.warning("get_messages_failed", session_id=session_id, error=str(e))
            return []

    async def update_title(self, session_id: str, title: str) -> Dict[str, Any]:
        """Update session title."""
        try:
            return await self.patch(f"/sessions/{session_id}/title", {"title": title})
        except Exception as e:
            logger.error("update_title_failed", session_id=session_id, error=str(e))
            return {}
