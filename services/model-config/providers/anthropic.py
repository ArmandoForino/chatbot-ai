"""Anthropic provider tester."""

import httpx
import time
from typing import Dict, Any
import structlog

from .base import BaseProviderTester, TestResult

logger = structlog.get_logger()


class AnthropicProviderTester(BaseProviderTester):
    """Test Anthropic API connections."""

    ANTHROPIC_API_URL = "https://api.anthropic.com/v1"
    ANTHROPIC_VERSION = "2023-06-01"

    async def test_connection(
        self,
        config: Dict[str, Any],
        test_prompt: str
    ) -> TestResult:
        """Test Anthropic connection."""
        api_key = config.get("api_key")
        model = config["model_name"]

        if not api_key:
            return TestResult(success=False, error="api_key is required for Anthropic")

        async with httpx.AsyncClient(timeout=30.0) as client:
            start = time.time()
            try:
                response = await client.post(
                    f"{self.ANTHROPIC_API_URL}/messages",
                    headers={
                        "x-api-key": api_key,
                        "anthropic-version": self.ANTHROPIC_VERSION,
                        "Content-Type": "application/json"
                    },
                    json={
                        "model": model,
                        "messages": [{"role": "user", "content": test_prompt}],
                        "max_tokens": 50,
                        "temperature": config.get("temperature", 0.7)
                    }
                )

                latency = (time.time() - start) * 1000

                if response.status_code == 200:
                    data = response.json()
                    content_blocks = data.get("content", [])
                    content = content_blocks[0].get("text", "") if content_blocks else ""
                    logger.info(
                        "anthropic_test_success",
                        model=model,
                        latency_ms=latency
                    )
                    return TestResult(
                        success=True,
                        response_text=self._truncate_response(content),
                        latency_ms=round(latency, 2)
                    )

                elif response.status_code == 401:
                    return TestResult(
                        success=False,
                        error="Invalid API key. Please check your Anthropic API key.",
                        latency_ms=round(latency, 2)
                    )

                elif response.status_code == 404:
                    return TestResult(
                        success=False,
                        error=f"Model '{model}' not found. Check if the model name is correct.",
                        latency_ms=round(latency, 2)
                    )

                elif response.status_code == 429:
                    return TestResult(
                        success=False,
                        error="Rate limit exceeded. Please try again later.",
                        latency_ms=round(latency, 2)
                    )

                else:
                    try:
                        error_data = response.json()
                        error_msg = error_data.get("error", {}).get("message", response.text[:200])
                    except Exception:
                        error_msg = response.text[:200] if response.text else f"HTTP {response.status_code}"

                    return TestResult(
                        success=False,
                        error=error_msg,
                        latency_ms=round(latency, 2)
                    )

            except httpx.ConnectError as e:
                return TestResult(
                    success=False,
                    error=f"Cannot connect to Anthropic API. Connection error: {str(e)}"
                )
            except httpx.TimeoutException:
                return TestResult(
                    success=False,
                    error="Request timed out. The server may be slow or unreachable."
                )
            except Exception as e:
                logger.error("anthropic_test_error", error=str(e))
                return TestResult(success=False, error=str(e))
