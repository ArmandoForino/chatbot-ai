"""PostgreSQL session store (cold storage)."""

from datetime import datetime
from typing import Optional, Dict, Any, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, delete
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import String, DateTime, Integer, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
import uuid
import structlog

from shared.config.postgres import Base
from shared.utils.id_generator import generate_message_id

logger = structlog.get_logger()


class Session(Base):
    """Session database model."""

    __tablename__ = "sessions"

    session_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(PG_UUID(as_uuid=True), nullable=True)
    title: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(String(50), default="active")
    message_count: Mapped[int] = mapped_column(Integer, default=0)
    extra_metadata: Mapped[Dict] = mapped_column("metadata", JSONB, nullable=False, default=lambda: {})
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.utcnow())
    last_activity_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.utcnow())
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class Message(Base):
    """Message database model."""

    __tablename__ = "messages"

    message_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    session_id: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(50), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    tool_calls: Mapped[Optional[Dict]] = mapped_column(JSONB, nullable=True)
    tool_call_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    extra_metadata: Mapped[Dict] = mapped_column("metadata", JSONB, nullable=False, default=lambda: {})
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.utcnow())


class PostgresSessionStore:
    """Cold storage for sessions in PostgreSQL."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def save_session(self, session_data: Dict[str, Any]):
        """Save or update session in PostgreSQL."""
        # Check if exists
        result = await self.session.execute(
            select(Session).where(Session.session_id == session_data["session_id"])
        )
        existing = result.scalar_one_or_none()

        if existing:
            # Update existing
            await self.session.execute(
                update(Session)
                .where(Session.session_id == session_data["session_id"])
                .values(
                    user_id=session_data.get("user_id"),
                    title=session_data.get("title"),
                    status=session_data.get("status", "active"),
                    message_count=session_data.get("message_count", 0),
                    extra_metadata=session_data.get("metadata", {}),
                    last_activity_at=session_data.get("last_activity_at", datetime.utcnow()),
                )
            )
        else:
            # Create new
            session_obj = Session(
                session_id=session_data["session_id"],
                user_id=session_data.get("user_id"),
                title=session_data.get("title"),
                status=session_data.get("status", "active"),
                message_count=session_data.get("message_count", 0),
                extra_metadata=session_data.get("metadata", {}),
                created_at=session_data.get("created_at", datetime.utcnow()),
                last_activity_at=session_data.get("last_activity_at", datetime.utcnow()),
            )
            self.session.add(session_obj)

        await self.session.commit()
        logger.debug("session_saved_to_postgres", session_id=session_data["session_id"])

    async def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        """Get session from PostgreSQL."""
        result = await self.session.execute(
            select(Session).where(Session.session_id == session_id)
        )
        session = result.scalar_one_or_none()

        return self._session_to_dict(session) if session else None

    async def save_message(self, message_data: Dict[str, Any]):
        """Save message to PostgreSQL."""
        message = Message(
            message_id=message_data.get("message_id", generate_message_id()),
            session_id=message_data["session_id"],
            role=message_data["role"],
            content=message_data["content"],
            extra_metadata=message_data.get("metadata", {}),
            created_at=message_data.get("timestamp", datetime.utcnow()),
        )
        self.session.add(message)

        # Update session message count
        await self.session.execute(
            update(Session)
            .where(Session.session_id == message_data["session_id"])
            .values(
                message_count=Session.message_count + 1,
                last_activity_at=datetime.utcnow(),
            )
        )

        await self.session.commit()

    async def get_messages(
        self,
        session_id: str,
        limit: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """Get messages from PostgreSQL."""
        query = (
            select(Message)
            .where(Message.session_id == session_id)
            .order_by(Message.created_at)
        )

        if limit:
            query = query.limit(limit)

        result = await self.session.execute(query)
        messages = result.scalars().all()

        return [self._message_to_dict(msg) for msg in messages]

    async def delete_session(self, session_id: str) -> bool:
        """Delete session and messages from PostgreSQL."""
        # Delete messages first
        await self.session.execute(
            delete(Message).where(Message.session_id == session_id)
        )

        # Delete session
        result = await self.session.execute(
            delete(Session).where(Session.session_id == session_id)
        )
        await self.session.commit()

        return result.rowcount > 0

    async def list_sessions(
        self,
        user_id: Optional[str] = None,
        status: Optional[str] = None,
        limit: int = 20,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        """List sessions from PostgreSQL."""
        query = select(Session)

        if user_id:
            query = query.where(Session.user_id == user_id)
        if status:
            query = query.where(Session.status == status)

        query = (
            query
            .order_by(Session.last_activity_at.desc())
            .offset(offset)
            .limit(limit)
        )

        result = await self.session.execute(query)
        sessions = result.scalars().all()

        return [self._session_to_dict(s) for s in sessions]

    async def count_sessions(self, user_id: Optional[str] = None) -> int:
        """Count sessions."""
        from sqlalchemy import func

        query = select(func.count(Session.session_id))
        if user_id:
            query = query.where(Session.user_id == user_id)

        result = await self.session.execute(query)
        return result.scalar()

    def _session_to_dict(self, session: Session) -> Dict[str, Any]:
        """Convert session to dictionary."""
        return {
            "session_id": session.session_id,
            "user_id": session.user_id,
            "title": session.title,
            "status": session.status,
            "message_count": session.message_count,
            "metadata": session.extra_metadata,
            "created_at": session.created_at,
            "last_activity_at": session.last_activity_at,
        }

    def _message_to_dict(self, message: Message) -> Dict[str, Any]:
        """Convert message to dictionary."""
        return {
            "message_id": message.message_id,
            "session_id": message.session_id,
            "role": message.role,
            "content": message.content,
            "timestamp": message.created_at,
            "metadata": message.extra_metadata,
        }
