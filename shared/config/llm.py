"""LLM configuration."""

from pydantic_settings import BaseSettings
from typing import Optional


class LLMConfig(BaseSettings):
    """LLM provider configuration."""

    # Provider selection
    llm_provider: str = "ollama"  # ollama, openai, anthropic

    # Ollama
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.1"

    # OpenAI
    openai_api_key: Optional[str] = None
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"

    # Anthropic
    anthropic_api_key: Optional[str] = None
    anthropic_model: str = "claude-3-5-sonnet-20241022"

    # Common settings
    llm_temperature: float = 0.7
    llm_max_tokens: int = 4096

    model_config = {
        "env_file": ".env",
        "case_sensitive": False,
        "extra": "ignore",
    }
