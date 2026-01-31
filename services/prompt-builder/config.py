"""Prompt Builder service configuration."""

from pydantic_settings import BaseSettings
from functools import lru_cache


class PromptBuilderConfig(BaseSettings):
    """Prompt Builder service configuration."""

    # Service info
    service_name: str = "prompt-builder"
    service_host: str = "0.0.0.0"
    service_port: int = 8003

    # Logging
    log_level: str = "INFO"
    json_logs: bool = True

    # Database
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_user: str = "postgres"
    postgres_password: str = "postgres"
    postgres_db: str = "chatbot_platform"

    # Redis
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_db: int = 0

    # Cache settings
    cache_ttl_seconds: int = 3600
    cache_prefix: str = "prompt_cache"

    @property
    def postgres_url(self) -> str:
        return f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"

    @property
    def redis_url(self) -> str:
        return f"redis://{self.redis_host}:{self.redis_port}/{self.redis_db}"

    model_config = {
        "env_file": ".env",
        "case_sensitive": False,
        "extra": "ignore",
    }


@lru_cache
def get_config() -> PromptBuilderConfig:
    """Get cached configuration."""
    return PromptBuilderConfig()


config = get_config()
