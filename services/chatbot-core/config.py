"""Chatbot Core service configuration."""

from pydantic_settings import BaseSettings
from typing import Optional
from functools import lru_cache


class ChatbotCoreConfig(BaseSettings):
    """Chatbot Core service configuration."""

    # Service info
    service_name: str = "chatbot-core"
    service_host: str = "0.0.0.0"
    service_port: int = 8001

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

    # Strict Control Flags
    require_rag_match: bool = False
    require_mcp_usage: bool = False
    strict_mode: bool = False
    rag_relevance_threshold: float = 0.5  # Minimum score for RAG documents to be considered relevant
    max_rag_results: int = 5  # Maximum number of RAG results to use for context

    # Tool and Conversation Settings
    enable_tool_calling: bool = True
    use_native_function_calling: bool = False
    max_tool_iterations: int = 5
    max_conversation_history: int = 10

    # Backend services
    session_manager_url: str = "http://localhost:8005"
    prompt_builder_url: str = "http://localhost:8003"
    mcp_server_url: str = "http://localhost:8002"
    knowledge_base_url: str = "http://localhost:8004"
    model_config_url: str = "http://localhost:8006"
    prompt_classifier_url: str = "http://localhost:8007"

    # Classification settings
    enable_classification_default: bool = False  # Default value for enable_classification in requests

    # Model Config service settings
    model_config_internal_token: str = "change-me-in-production"
    default_model_config_name: str = "default"  # Name of the model config to use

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
        "protected_namespaces": ("settings_",),  # Allow model_ prefix for our fields
    }


@lru_cache
def get_config() -> ChatbotCoreConfig:
    """Get cached configuration."""
    return ChatbotCoreConfig()


config = get_config()
