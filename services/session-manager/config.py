"""Session Manager service configuration."""

from pydantic_settings import BaseSettings
from functools import lru_cache


class SessionManagerConfig(BaseSettings):
    """Session Manager service configuration."""

    # Service info
    service_name: str = "session-manager"
    service_host: str = "0.0.0.0"
    service_port: int = 8005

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

    # Session settings
    session_ttl: int = 3600  # 1 hour
    max_messages_per_session: int = 100
    archive_after_days: int = 30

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
def get_config() -> SessionManagerConfig:
    """Get cached configuration."""
    return SessionManagerConfig()


config = get_config()
