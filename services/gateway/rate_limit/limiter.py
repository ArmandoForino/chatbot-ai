"""Redis-based rate limiter."""

from datetime import datetime, timedelta
from typing import Optional, Tuple
import redis.asyncio as aioredis
import structlog

from config import config

logger = structlog.get_logger()


class RateLimiter:
    """Redis-based rate limiter using sliding window algorithm."""

    def __init__(self, redis_client: aioredis.Redis):
        self.redis = redis_client
        self.limit = config.rate_limit_per_user_requests
        self.window_seconds = config.rate_limit_per_user_window_seconds

    def _get_key(self, identifier: str) -> str:
        """Get Redis key for rate limit."""
        return f"rate_limit:{identifier}"

    async def check_rate_limit(self, identifier: str) -> Tuple[bool, int, datetime]:
        """
        Check if request is within rate limit.

        Returns:
            Tuple of (allowed, remaining, reset_at)
        """
        key = self._get_key(identifier)
        now = datetime.utcnow()
        window_start = now - timedelta(seconds=self.window_seconds)
        reset_at = now + timedelta(seconds=self.window_seconds)

        # Use Redis pipeline for atomic operations
        pipe = self.redis.pipeline()

        # Remove old entries outside the window
        pipe.zremrangebyscore(key, 0, window_start.timestamp())

        # Count current requests in window
        pipe.zcard(key)

        # Add current request
        pipe.zadd(key, {str(now.timestamp()): now.timestamp()})

        # Set expiry on the key
        pipe.expire(key, self.window_seconds)

        results = await pipe.execute()
        current_count = results[1]

        remaining = max(0, self.limit - current_count - 1)
        allowed = current_count < self.limit

        if not allowed:
            logger.warning(
                "rate_limit_exceeded",
                identifier=identifier,
                count=current_count,
                limit=self.limit,
            )

        return allowed, remaining, reset_at

    async def reset_rate_limit(self, identifier: str):
        """Reset rate limit for an identifier."""
        key = self._get_key(identifier)
        await self.redis.delete(key)
        logger.info("rate_limit_reset", identifier=identifier)

    async def get_rate_limit_info(self, identifier: str) -> Tuple[int, int, datetime]:
        """
        Get current rate limit info without incrementing.

        Returns:
            Tuple of (limit, remaining, reset_at)
        """
        key = self._get_key(identifier)
        now = datetime.utcnow()
        window_start = now - timedelta(seconds=self.window_seconds)
        reset_at = now + timedelta(seconds=self.window_seconds)

        # Remove old entries and count
        pipe = self.redis.pipeline()
        pipe.zremrangebyscore(key, 0, window_start.timestamp())
        pipe.zcard(key)
        results = await pipe.execute()

        current_count = results[1]
        remaining = max(0, self.limit - current_count)

        return self.limit, remaining, reset_at
