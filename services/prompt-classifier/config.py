"""Prompt Classifier service configuration."""

from pydantic_settings import BaseSettings
from functools import lru_cache


class PromptClassifierConfig(BaseSettings):
    """Prompt Classifier service configuration."""

    # Service info
    service_name: str = "prompt-classifier"
    service_host: str = "0.0.0.0"
    service_port: int = 8007

    # Logging
    log_level: str = "INFO"
    json_logs: bool = True

    # Model Config service
    model_config_url: str = "http://localhost:8006"
    model_config_internal_token: str = "change-me-in-production"
    default_classifier_model: str = "default"

    # Classification settings
    default_temperature: float = 0.3
    default_max_tokens: int = 256
    classification_timeout: int = 30

    model_config = {
        "env_file": ".env",
        "case_sensitive": False,
        "extra": "ignore",
        "protected_namespaces": ("settings_",),
    }


@lru_cache
def get_config() -> PromptClassifierConfig:
    """Get cached configuration."""
    return PromptClassifierConfig()


config = get_config()
