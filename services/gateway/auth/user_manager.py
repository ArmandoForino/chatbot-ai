"""User management."""

from datetime import datetime
from typing import Optional, Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import String, Boolean, DateTime
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
import uuid
import structlog

from shared.config.postgres import Base
from .jwt_handler import jwt_handler

logger = structlog.get_logger()


class User(Base):
    """User database model."""

    __tablename__ = "users"

    user_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    username: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    email: Mapped[Optional[str]] = mapped_column(String(255), unique=True, nullable=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(50), default="user")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.utcnow())
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.utcnow(), onupdate=lambda: datetime.utcnow())


class RefreshToken(Base):
    """Refresh token database model."""

    __tablename__ = "refresh_tokens"

    token_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.utcnow())


class UserManager:
    """User management operations."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def create_user(
        self,
        username: str,
        password: str,
        email: Optional[str] = None,
        role: str = "user",
    ) -> Optional[Dict[str, Any]]:
        """Create a new user."""
        # Check if username exists
        existing = await self.session.execute(
            select(User).where(User.username == username)
        )
        if existing.scalar_one_or_none():
            logger.warning("username_already_exists", username=username)
            return None

        # Check if email exists
        if email:
            existing_email = await self.session.execute(
                select(User).where(User.email == email)
            )
            if existing_email.scalar_one_or_none():
                logger.warning("email_already_exists", email=email)
                return None

        # Create user
        password_hash = jwt_handler.hash_password(password)
        user = User(
            username=username,
            email=email,
            password_hash=password_hash,
            role=role,
        )

        self.session.add(user)
        await self.session.commit()
        await self.session.refresh(user)

        logger.info("user_created", user_id=user.user_id, username=username)

        return {
            "user_id": user.user_id,
            "username": user.username,
            "email": user.email,
            "role": user.role,
            "is_active": user.is_active,
            "created_at": user.created_at,
        }

    async def authenticate_user(
        self,
        username: str,
        password: str,
    ) -> Optional[Dict[str, Any]]:
        """Authenticate a user."""
        result = await self.session.execute(
            select(User).where(User.username == username)
        )
        user = result.scalar_one_or_none()

        if not user:
            logger.warning("user_not_found", username=username)
            return None

        if not user.is_active:
            logger.warning("user_inactive", username=username)
            return None

        if not jwt_handler.verify_password(password, user.password_hash):
            logger.warning("invalid_password", username=username)
            return None

        logger.info("user_authenticated", user_id=user.user_id, username=username)

        return {
            "user_id": user.user_id,
            "username": user.username,
            "email": user.email,
            "role": user.role,
            "is_active": user.is_active,
            "created_at": user.created_at,
        }

    async def get_user_by_id(self, user_id: str) -> Optional[Dict[str, Any]]:
        """Get user by ID."""
        result = await self.session.execute(
            select(User).where(User.user_id == user_id)
        )
        user = result.scalar_one_or_none()

        if not user:
            return None

        return {
            "user_id": user.user_id,
            "username": user.username,
            "email": user.email,
            "role": user.role,
            "is_active": user.is_active,
            "created_at": user.created_at,
        }

    async def store_refresh_token(
        self,
        user_id: uuid.UUID,
        token_hash: str,
        expires_at: datetime,
    ):
        """Store a refresh token."""
        token = RefreshToken(
            user_id=user_id,
            token_hash=token_hash,
            expires_at=expires_at,
        )
        self.session.add(token)
        await self.session.commit()

    async def verify_refresh_token(self, user_id: str, token_hash: str) -> bool:
        """Verify a refresh token exists and is valid."""
        result = await self.session.execute(
            select(RefreshToken).where(
                RefreshToken.user_id == user_id,
                RefreshToken.token_hash == token_hash,
                RefreshToken.expires_at > datetime.utcnow(),
            )
        )
        return result.scalar_one_or_none() is not None

    async def revoke_refresh_tokens(self, user_id: str):
        """Revoke all refresh tokens for a user."""
        await self.session.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id)
            .values(expires_at=datetime.utcnow())
        )
        await self.session.commit()
