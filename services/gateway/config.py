"""Gateway service configuration."""

from pydantic import Field
from pydantic_settings import BaseSettings
from functools import lru_cache
from typing import List


class GatewayConfig(BaseSettings):
    """Gateway service configuration."""

    # Service info
    service_name: str = "gateway"
    service_host: str = "0.0.0.0"
    service_port: int = 8000

    # Logging
    log_level: str = "INFO"
    json_logs: bool = True
    log_format: str = Field(default="json", description="Log format (json or text)")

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
    redis_password: str = Field(default="", description="Redis password")

    # JWT settings
    jwt_secret_key: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 30
    jwt_refresh_token_expire_days: int = 7

    # Rate limiting - Per User
    rate_limit_enabled: bool = Field(default=True, description="Enable rate limiting")
    rate_limit_per_user_requests: int = Field(
        default=100,
        description="Max requests per user per window"
    )
    rate_limit_per_user_window_seconds: int = Field(default=60)

    # Rate limiting - Global
    rate_limit_global_requests: int = Field(
        default=1000,
        description="Max global requests per window"
    )
    rate_limit_global_window_seconds: int = Field(default=60)

    # CORS Configuration
    cors_enabled: bool = Field(default=True, description="Enable CORS")
    cors_allow_origins: List[str] = Field(
        default=["http://localhost:3000", "http://localhost:8000"],
        description="Allowed CORS origins"
    )
    cors_allow_credentials: bool = Field(default=True)
    cors_allow_methods: List[str] = Field(default=["*"])
    cors_allow_headers: List[str] = Field(default=["*"])

    # Backend services
    chatbot_core_url: str = "http://localhost:8001"
    mcp_server_url: str = "http://localhost:8002"
    prompt_builder_url: str = "http://localhost:8003"
    knowledge_base_url: str = "http://localhost:8004"
    session_manager_url: str = "http://localhost:8005"

    # Timeouts
    upstream_timeout_seconds: int = Field(
        default=30,
        description="Timeout for upstream service requests in seconds"
    )

    # Auth Configuration
    enable_authentication: bool = Field(
        default=True,
        description="Enable JWT authentication"
    )
    public_endpoints: List[str] = Field(
        default=[
            "/health",
            "/metrics",
            "/auth/login",
            "/auth/register",
            "/docs",
            "/openapi.json"
        ],
        description="Endpoints that don't require authentication"
    )

    # Metrics
    metrics_enabled: bool = Field(default=True, description="Enable Prometheus metrics")
    metrics_port: int = Field(default=9090, description="Port for Prometheus metrics")

    @property
    def postgres_url(self) -> str:
        return f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"

    @property
    def redis_url(self) -> str:
        password_part = f":{self.redis_password}@" if self.redis_password else ""
        return f"redis://{password_part}{self.redis_host}:{self.redis_port}/{self.redis_db}"

    model_config = {
        "env_file": ".env",
        "case_sensitive": False,
        "extra": "ignore",
    }


@lru_cache
def get_config() -> GatewayConfig:
    """Get cached configuration."""
    return GatewayConfig()


config = get_config()
