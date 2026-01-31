"""PostgreSQL model config store."""

from datetime import datetime
from typing import Optional, Dict, Any, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, delete, func
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import String, DateTime, Float, Integer, Boolean, Text
from sqlalchemy.dialects.postgresql import JSONB
import base64
import structlog

from shared.config.postgres import Base

logger = structlog.get_logger()


class ModelConfig(Base):
    """Model configuration database model."""

    __tablename__ = "model_configs"

    name: Mapped[str] = mapped_column(String(100), primary_key=True)
    provider_type: Mapped[str] = mapped_column(String(50), nullable=False)
    base_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    api_key_encrypted: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    model_name: Mapped[str] = mapped_column(String(200), nullable=False)
    temperature: Mapped[float] = mapped_column(Float, nullable=False)
    max_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    extra_config: Mapped[Dict] = mapped_column(JSONB, nullable=False, default=lambda: {})
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.utcnow())
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.utcnow())


class PostgresModelConfigStore:
    """Repository for model configurations in PostgreSQL."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, config_data: Dict[str, Any]) -> Dict[str, Any]:
        """Create new model configuration."""
        config = ModelConfig(
            name=config_data["name"],
            provider_type=config_data["provider_type"],
            base_url=config_data.get("base_url"),
            api_key_encrypted=self._encrypt_api_key(config_data.get("api_key")),
            model_name=config_data["model_name"],
            temperature=config_data["temperature"],
            max_tokens=config_data["max_tokens"],
            is_active=config_data.get("is_active", True),
            extra_config=config_data.get("extra_config", {}),
        )
        self.session.add(config)
        await self.session.commit()
        await self.session.refresh(config)

        logger.info("model_config_created", name=config.name, provider=config.provider_type)
        return self._to_dict(config)

    async def get(self, name: str) -> Optional[Dict[str, Any]]:
        """Get configuration by name (without API key)."""
        result = await self.session.execute(
            select(ModelConfig).where(ModelConfig.name == name)
        )
        config = result.scalar_one_or_none()
        return self._to_dict(config) if config else None

    async def get_with_api_key(self, name: str) -> Optional[Dict[str, Any]]:
        """Get configuration with decrypted API key (for internal use only)."""
        result = await self.session.execute(
            select(ModelConfig).where(ModelConfig.name == name)
        )
        config = result.scalar_one_or_none()
        if not config:
            return None

        data = self._to_dict(config)
        data["api_key"] = self._decrypt_api_key(config.api_key_encrypted)
        return data

    async def list_all(self, active_only: bool = False) -> List[Dict[str, Any]]:
        """List all configurations."""
        query = select(ModelConfig)
        if active_only:
            query = query.where(ModelConfig.is_active == True)
        query = query.order_by(ModelConfig.name)

        result = await self.session.execute(query)
        configs = result.scalars().all()
        return [self._to_dict(c) for c in configs]

    async def count(self, active_only: bool = False) -> int:
        """Count configurations."""
        query = select(func.count(ModelConfig.name))
        if active_only:
            query = query.where(ModelConfig.is_active == True)

        result = await self.session.execute(query)
        return result.scalar()

    async def update(self, name: str, update_data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Update configuration."""
        values = {"updated_at": datetime.utcnow()}

        for key in ["base_url", "model_name", "temperature", "max_tokens", "is_active", "extra_config"]:
            if key in update_data and update_data[key] is not None:
                values[key] = update_data[key]

        if "api_key" in update_data and update_data["api_key"] is not None:
            values["api_key_encrypted"] = self._encrypt_api_key(update_data["api_key"])

        result = await self.session.execute(
            update(ModelConfig).where(ModelConfig.name == name).values(**values)
        )

        if result.rowcount == 0:
            return None

        await self.session.commit()

        logger.info("model_config_updated", name=name)
        return await self.get(name)

    async def delete(self, name: str) -> bool:
        """Delete configuration."""
        result = await self.session.execute(
            delete(ModelConfig).where(ModelConfig.name == name)
        )
        await self.session.commit()

        if result.rowcount > 0:
            logger.info("model_config_deleted", name=name)
            return True
        return False

    async def exists(self, name: str) -> bool:
        """Check if configuration exists."""
        result = await self.session.execute(
            select(func.count(ModelConfig.name)).where(ModelConfig.name == name)
        )
        return result.scalar() > 0

    def _encrypt_api_key(self, api_key: Optional[str]) -> Optional[str]:
        """Encrypt API key for storage.

        Note: This is a simple base64 encoding for now.
        In production, use proper encryption (e.g., Fernet with ENCRYPTION_KEY).
        """
        if not api_key:
            return None
        return base64.b64encode(api_key.encode()).decode()

    def _decrypt_api_key(self, encrypted: Optional[str]) -> Optional[str]:
        """Decrypt API key."""
        if not encrypted:
            return None
        return base64.b64decode(encrypted.encode()).decode()

    def _to_dict(self, config: ModelConfig) -> Dict[str, Any]:
        """Convert to dictionary (without exposing api_key)."""
        return {
            "name": config.name,
            "provider_type": config.provider_type,
            "base_url": config.base_url,
            "api_key_set": bool(config.api_key_encrypted),
            "model_name": config.model_name,
            "temperature": config.temperature,
            "max_tokens": config.max_tokens,
            "is_active": config.is_active,
            "extra_config": config.extra_config,
            "created_at": config.created_at,
            "updated_at": config.updated_at,
        }
