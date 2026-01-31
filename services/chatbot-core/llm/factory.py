"""LLM Factory with LangChain."""

from langchain_openai import ChatOpenAI
from langchain_community.chat_models import ChatOllama
from langchain_anthropic import ChatAnthropic
from langchain_core.language_models.chat_models import BaseChatModel
from typing import Optional, Dict, Any
import structlog

logger = structlog.get_logger()


class LLMFactory:
    """Factory for creating LangChain LLM instances from model-config service."""

    # Metadata keys in extra_config that should NOT be passed to LLM constructors
    METADATA_KEYS = {"api_type", "description", "notes", "tags", "version"}

    @staticmethod
    def _filter_extra_config(extra: Dict[str, Any]) -> Dict[str, Any]:
        """Filter out metadata keys from extra_config before passing to LLM."""
        return {k: v for k, v in extra.items() if k not in LLMFactory.METADATA_KEYS}

    @staticmethod
    def create_from_config(
        model_config: Dict[str, Any],
        streaming: bool = False,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        **kwargs
    ) -> BaseChatModel:
        """
        Create an LLM instance from a model-config service configuration.

        Args:
            model_config: Configuration dict from model-config service containing:
                - provider_type: LLM provider (ollama, openai, anthropic, custom)
                - model_name: Model name
                - base_url: Base URL (for ollama/custom)
                - api_key: API key (for openai/anthropic)
                - temperature: Default temperature
                - max_tokens: Default max tokens
                - extra_config: Additional provider-specific config
            streaming: Enable streaming
            temperature: Override temperature from config
            max_tokens: Override max_tokens from config
            **kwargs: Additional provider-specific arguments

        Returns:
            LangChain BaseChatModel instance
        """
        provider = model_config["provider_type"]
        model = model_config["model_name"]
        temp = temperature if temperature is not None else model_config.get("temperature", 0.7)
        tokens = max_tokens if max_tokens is not None else model_config.get("max_tokens", 4096)
        extra = LLMFactory._filter_extra_config(model_config.get("extra_config", {}))

        logger.info(
            "creating_llm_from_config",
            config_name=model_config.get("name"),
            provider=provider,
            model=model,
            temperature=temp,
            max_tokens=tokens,
            streaming=streaming
        )

        if provider == "ollama":
            return ChatOllama(
                model=model,
                base_url=model_config["base_url"],
                temperature=temp,
                num_predict=tokens,
                **extra,
                **kwargs
            )

        elif provider == "openai":
            base_url = model_config.get("base_url")
            # Only set base_url if it's not the default OpenAI URL
            use_base_url = base_url if base_url and "api.openai.com" not in base_url else None
            return ChatOpenAI(
                model=model,
                temperature=temp,
                max_tokens=tokens,
                api_key=model_config["api_key"],
                base_url=use_base_url,
                streaming=streaming,
                **extra,
                **kwargs
            )

        elif provider == "anthropic":
            return ChatAnthropic(
                model=model,
                temperature=temp,
                max_tokens=tokens,
                api_key=model_config["api_key"],
                **extra,
                **kwargs
            )

        elif provider == "custom":
            # Custom OpenAI-compatible endpoints
            return ChatOpenAI(
                model=model,
                temperature=temp,
                max_tokens=tokens,
                api_key=model_config.get("api_key") or "not-needed",
                base_url=model_config["base_url"],
                streaming=streaming,
                **extra,
                **kwargs
            )

        else:
            raise ValueError(f"Unknown LLM provider: {provider}")


def create_llm_from_config(
    model_config: Dict[str, Any],
    streaming: bool = False,
    temperature: Optional[float] = None,
    max_tokens: Optional[int] = None,
    **kwargs
) -> BaseChatModel:
    """
    Convenience function to create LLM instance from model-config service configuration.

    Args:
        model_config: Configuration dict from model-config service
        streaming: Enable streaming
        temperature: Override temperature from config
        max_tokens: Override max_tokens from config
        **kwargs: Additional provider-specific arguments

    Returns:
        LangChain BaseChatModel instance
    """
    return LLMFactory.create_from_config(
        model_config=model_config,
        streaming=streaming,
        temperature=temperature,
        max_tokens=max_tokens,
        **kwargs
    )
