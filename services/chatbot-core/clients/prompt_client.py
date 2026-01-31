"""Prompt Builder service client."""

from typing import Optional, Dict, Any
from shared.utils.http_client import ServiceClient
import structlog

logger = structlog.get_logger()


class PromptClient(ServiceClient):
    """Client for Prompt Builder service."""

    async def compile(
        self,
        template_id: str,
        context: Optional[Dict[str, Any]] = None,
        use_cache: bool = True,
    ) -> Dict[str, Any]:
        """Compile a prompt template."""
        data = {
            "template_id": template_id,
            "context": context or {},
            "use_cache": use_cache,
        }
        try:
            return await self.post("/compile", data)
        except Exception as e:
            logger.warning("compile_prompt_failed", template_id=template_id, error=str(e))
            return {"compiled": "", "template_id": template_id}

    async def get_template(self, template_id: str) -> Optional[Dict[str, Any]]:
        """Get a prompt template."""
        try:
            return await self.get(f"/templates/{template_id}")
        except Exception as e:
            logger.warning("get_template_failed", template_id=template_id, error=str(e))
            return None

    async def count_tokens(self, text: str) -> int:
        """Count tokens in text."""
        try:
            result = await self.post("/count-tokens", {"text": text})
            return result.get("token_count", 0)
        except Exception as e:
            logger.warning("count_tokens_failed", error=str(e))
            return 0
