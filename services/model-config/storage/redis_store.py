"""Redis model config cache (hot storage)."""

import json
from typing import Dict, Any, Optional, List
import redis.asyncio as aioredis
import structlog

from config import config

logger = structlog.get_logger()


class RedisModelConfigCache:
    """Cache for model configurations in Redis."""

    def __init__(self, redis_client: aioredis.Redis):
        self.redis = redis_client
        self.ttl = config.cache_ttl_seconds
        self.prefix = config.cache_prefix

    def _config_key(self, name: str) -> str:
        """Get Redis key for a config."""
        return f"{self.prefix}{name}"

    def _active_configs_key(self) -> str:
        """Get Redis key for active configs index."""
        return f"{self.prefix}active_configs"

    async def set_config(self, name: str, config_data: Dict[str, Any]) -> None:
        """Cache a model configuration."""
        # Serialize datetime objects
        serializable = {
            k: v.isoformat() if hasattr(v, "isoformat") else v
            for k, v in config_data.items()
        }

        await self.redis.setex(
            self._config_key(name),
            self.ttl,
            json.dumps(serializable)
        )

        # Add to active configs index if active
        if config_data.get("is_active", True):
            await self.redis.sadd(self._active_configs_key(), name)
        else:
            await self.redis.srem(self._active_configs_key(), name)

        logger.debug("config_cached", name=name)

    async def get_config(self, name: str) -> Optional[Dict[str, Any]]:
        """Get a cached model configuration."""
        data = await self.redis.get(self._config_key(name))
        if not data:
            return None

        try:
            config_data = json.loads(data)
            # Convert ISO strings back to datetime for response
            from datetime import datetime
            for key in ["created_at", "updated_at"]:
                if key in config_data and isinstance(config_data[key], str):
                    config_data[key] = datetime.fromisoformat(config_data[key])
            return config_data
        except json.JSONDecodeError:
            logger.error("config_cache_decode_error", name=name)
            return None

    async def delete_config(self, name: str) -> bool:
        """Delete a cached configuration."""
        deleted = await self.redis.delete(self._config_key(name))
        await self.redis.srem(self._active_configs_key(), name)

        if deleted > 0:
            logger.debug("config_cache_deleted", name=name)
            return True
        return False

    async def get_active_config_names(self) -> List[str]:
        """Get names of all active configurations from index."""
        names = await self.redis.smembers(self._active_configs_key())
        return [n if isinstance(n, str) else n.decode() for n in names]

    async def invalidate_all(self) -> int:
        """Invalidate all cached configurations."""
        pattern = f"{self.prefix}*"
        cursor = 0
        deleted_count = 0

        while True:
            cursor, keys = await self.redis.scan(cursor, match=pattern, count=100)
            if keys:
                deleted_count += await self.redis.delete(*keys)
            if cursor == 0:
                break

        logger.info("config_cache_invalidated", deleted_count=deleted_count)
        return deleted_count

    async def refresh_active_index(self, active_names: List[str]) -> None:
        """Refresh the active configs index."""
        key = self._active_configs_key()
        await self.redis.delete(key)
        if active_names:
            await self.redis.sadd(key, *active_names)
        logger.debug("active_index_refreshed", count=len(active_names))
