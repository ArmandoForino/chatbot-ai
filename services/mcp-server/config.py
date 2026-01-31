"""MCP Server service configuration."""

from pydantic_settings import BaseSettings
from functools import lru_cache


class MCPServerConfig(BaseSettings):
    """MCP Server service configuration."""

    # Service info
    service_name: str = "mcp-server"
    service_host: str = "0.0.0.0"
    service_port: int = 8002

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

    # Circuit breaker settings
    circuit_breaker_failure_threshold: int = 5
    circuit_breaker_recovery_timeout: int = 60
    circuit_breaker_success_threshold: int = 2

    # Tool execution settings
    tool_execution_timeout: int = 30
    max_concurrent_executions: int = 10
    enable_execution_logs: bool = True

    # HTTP Client Configuration
    http_timeout: int = 30
    http_max_redirects: int = 5
    http_verify_ssl: bool = True

    # Retry Configuration
    enable_retry: bool = True
    max_retry_attempts: int = 3
    retry_base_delay: float = 1.0
    retry_max_delay: float = 10.0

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
def get_config() -> MCPServerConfig:
    """Get cached configuration."""
    return MCPServerConfig()


config = get_config()
