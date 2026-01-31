"""Base provider tester."""

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
from dataclasses import dataclass


@dataclass
class TestResult:
    """Connection test result."""
    success: bool
    response_text: Optional[str] = None
    latency_ms: Optional[float] = None
    error: Optional[str] = None


class BaseProviderTester(ABC):
    """Abstract base class for provider connection testers."""

    @abstractmethod
    async def test_connection(
        self,
        config: Dict[str, Any],
        test_prompt: str
    ) -> TestResult:
        """Test connection to the provider.

        Args:
            config: Model configuration dictionary containing:
                - base_url: Base URL for the API
                - api_key: API key (if required)
                - model_name: Model to test
                - temperature: Temperature setting
                - max_tokens: Max tokens setting
                - extra_config: Additional provider-specific config
            test_prompt: Prompt to use for testing

        Returns:
            TestResult with success status, response text, latency, and any errors
        """
        pass

    def _truncate_response(self, response: str, max_length: int = 200) -> str:
        """Truncate response text to a reasonable length."""
        if len(response) <= max_length:
            return response
        return response[:max_length] + "..."
