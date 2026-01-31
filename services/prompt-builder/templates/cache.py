"""Prompt cache with Redis."""

import json
import hashlib
from typing import Optional, Dict, Any
import redis.asyncio as aioredis
import structlog

from config import config

logger = structlog.get_logger()


class PromptCache:
    """Redis cache for compiled prompts."""

    def __init__(self, redis_client: aioredis.Redis):
        self.redis = redis_client
        self.prefix = config.cache_prefix
        self.ttl = config.cache_ttl_seconds
        self._hits = 0
        self._misses = 0

    def make_key(self, template_id: str, context: Dict[str, Any]) -> str:
        """Generate cache key from template ID and context."""
        context_str = json.dumps(context, sort_keys=True)
        context_hash = hashlib.md5(context_str.encode()).hexdigest()[:16]
        return f"{self.prefix}:{template_id}:{context_hash}"

    async def get(self, key: str) -> Optional[str]:
        """Get cached value."""
        value = await self.redis.get(key)
        if value:
            self._hits += 1
            logger.debug("cache_hit", key=key)
            return value
        self._misses += 1
        return None

    async def set(self, key: str, value: str, ttl: Optional[int] = None):
        """Set cached value."""
        await self.redis.setex(key, ttl or self.ttl, value)
        logger.debug("cache_set", key=key)

    async def delete(self, key: str):
        """Delete cached value."""
        await self.redis.delete(key)

    async def clear_template(self, template_id: str):
        """Clear all cache entries for a template."""
        pattern = f"{self.prefix}:{template_id}:*"
        cursor = 0
        deleted = 0

        while True:
            cursor, keys = await self.redis.scan(cursor, match=pattern, count=100)
            if keys:
                await self.redis.delete(*keys)
                deleted += len(keys)
            if cursor == 0:
                break

        logger.info("cache_cleared_for_template", template_id=template_id, deleted=deleted)

    async def clear_all(self):
        """Clear all prompt cache entries."""
        pattern = f"{self.prefix}:*"
        cursor = 0
        deleted = 0

        while True:
            cursor, keys = await self.redis.scan(cursor, match=pattern, count=100)
            if keys:
                await self.redis.delete(*keys)
                deleted += len(keys)
            if cursor == 0:
                break

        self._hits = 0
        self._misses = 0

        logger.info("cache_cleared", deleted=deleted)

    async def get_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        pattern = f"{self.prefix}:*"
        cursor = 0
        total_keys = 0

        while True:
            cursor, keys = await self.redis.scan(cursor, match=pattern, count=100)
            total_keys += len(keys)
            if cursor == 0:
                break

        total_requests = self._hits + self._misses
        hit_rate = (self._hits / total_requests * 100) if total_requests > 0 else 0

        return {
            "total_keys": total_keys,
            "hits": self._hits,
            "misses": self._misses,
            "hit_rate": round(hit_rate, 2),
        }
