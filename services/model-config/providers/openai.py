"""OpenAI provider tester."""

import httpx
import time
from typing import Dict, Any
import structlog

from .base import BaseProviderTester, TestResult

logger = structlog.get_logger()


class OpenAIProviderTester(BaseProviderTester):
    """Test OpenAI and OpenAI-compatible API connections."""

    async def test_connection(
        self,
        config: Dict[str, Any],
        test_prompt: str
    ) -> TestResult:
        """Test OpenAI connection."""
        api_key = config.get("api_key")
        base_url = config.get("base_url", "https://api.openai.com/v1").rstrip("/")
        model = config["model_name"]

        if not api_key:
            return TestResult(success=False, error="api_key is required for OpenAI")

        async with httpx.AsyncClient(timeout=30.0) as client:
            start = time.time()
            try:
                response = await client.post(
                    f"{base_url}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {api_key}",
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
                    content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
                    logger.info(
                        "openai_test_success",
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
                        error="Invalid API key. Please check your OpenAI API key.",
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
                    error=f"Cannot connect to {base_url}. Connection error: {str(e)}"
                )
            except httpx.TimeoutException:
                return TestResult(
                    success=False,
                    error="Request timed out. The server may be slow or unreachable."
                )
            except Exception as e:
                logger.error("openai_test_error", error=str(e))
                return TestResult(success=False, error=str(e))
