"""Prompt Classifier service client."""

from typing import Optional, Dict, Any, List
from shared.utils.http_client import ServiceClient
import structlog

logger = structlog.get_logger()


class PromptClassifierClient(ServiceClient):
    """Client for Prompt Classifier service."""

    async def classify(
        self,
        prompt: str,
        model_name: Optional[str] = None,
        include_classification: bool = True,
        language: str = "it",
        context: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Classify and reformulate a prompt.

        Args:
            prompt: Original user prompt
            model_name: Optional model config name
            include_classification: Include query type classification
            language: Prompt language
            context: Additional context

        Returns:
            Dict with reformulated_prompt, keywords, query_type, etc.
        """
        data = {
            "prompt": prompt,
            "include_classification": include_classification,
            "language": language,
        }
        if model_name:
            data["model_name"] = model_name
        if context:
            data["context"] = context

        try:
            result = await self.post("/classify", data)
            return result
        except Exception as e:
            logger.error(
                "prompt_classification_failed",
                prompt_preview=prompt[:50],
                error=str(e)
            )
            # Fallback: return original prompt
            return {
                "original_prompt": prompt,
                "reformulated_prompt": prompt,
                "keywords": [],
                "query_type": "unknown",
                "error": str(e)
            }

    async def classify_batch(
        self,
        prompts: List[str],
        model_name: Optional[str] = None,
        include_classification: bool = True,
    ) -> Dict[str, Any]:
        """Classify multiple prompts in batch."""
        data = {
            "prompts": prompts,
            "include_classification": include_classification,
        }
        if model_name:
            data["model_name"] = model_name

        try:
            return await self.post("/classify/batch", data)
        except Exception as e:
            logger.error("batch_classification_failed", error=str(e))
            return {
                "results": [],
                "total": len(prompts),
                "successful": 0,
                "failed": len(prompts),
                "error": str(e)
            }
