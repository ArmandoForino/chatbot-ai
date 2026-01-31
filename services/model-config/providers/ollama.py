"""Ollama provider tester."""

import httpx
import time
from typing import Dict, Any
import structlog

from .base import BaseProviderTester, TestResult

logger = structlog.get_logger()


class OllamaProviderTester(BaseProviderTester):
    """Test Ollama connections."""

    async def test_connection(
        self,
        config: Dict[str, Any],
        test_prompt: str
    ) -> TestResult:
        """Test Ollama connection."""
        base_url = config.get("base_url", "").rstrip("/")
        model = config["model_name"]

        if not base_url:
            return TestResult(success=False, error="base_url is required for Ollama")

        async with httpx.AsyncClient(timeout=30.0) as client:
            start = time.time()
            try:
                # First check if Ollama is reachable and get available models
                try:
                    tags_response = await client.get(f"{base_url}/api/tags")
                    if tags_response.status_code != 200:
                        return TestResult(
                            success=False,
                            error=f"Cannot connect to Ollama at {base_url}: HTTP {tags_response.status_code}"
                        )
                except httpx.ConnectError:
                    return TestResult(
                        success=False,
                        error=f"Cannot connect to Ollama at {base_url}. Is Ollama running?"
                    )

                # Check if the model exists
                models_data = tags_response.json().get("models", [])
                available_models = [m.get("name", "") for m in models_data]

                # Ollama returns models with :latest suffix sometimes
                model_found = any(
                    m == model or m == f"{model}:latest" or m.startswith(f"{model}:")
                    for m in available_models
                )

                if not model_found:
                    model_list = ", ".join(available_models[:5])
                    suffix = "..." if len(available_models) > 5 else ""
                    return TestResult(
                        success=False,
                        error=f"Model '{model}' not found. Available: {model_list}{suffix}"
                    )

                # Test generation
                response = await client.post(
                    f"{base_url}/api/generate",
                    json={
                        "model": model,
                        "prompt": test_prompt,
                        "stream": False,
                        "options": {
                            "temperature": config.get("temperature", 0.7),
                            "num_predict": min(config.get("max_tokens", 50), 50)
                        }
                    },
                    timeout=60.0  # Generation can take longer
                )

                latency = (time.time() - start) * 1000

                if response.status_code == 200:
                    response_text = response.json().get("response", "")
                    logger.info(
                        "ollama_test_success",
                        model=model,
                        latency_ms=latency
                    )
                    return TestResult(
                        success=True,
                        response_text=self._truncate_response(response_text),
                        latency_ms=round(latency, 2)
                    )
                else:
                    error_text = response.text[:200] if response.text else f"HTTP {response.status_code}"
                    return TestResult(
                        success=False,
                        error=f"Generation failed: {error_text}",
                        latency_ms=round(latency, 2)
                    )

            except httpx.TimeoutException:
                return TestResult(
                    success=False,
                    error="Request timed out. The model may be loading or the server is slow."
                )
            except Exception as e:
                logger.error("ollama_test_error", error=str(e))
                return TestResult(success=False, error=str(e))
