"""Prompt compiler with LangChain ChatPromptTemplate."""

from typing import Dict, Any, Optional
import re
import tiktoken
import structlog

from templates.manager import TemplateManager
from templates.cache import PromptCache

logger = structlog.get_logger()


class PromptCompiler:
    """Compiles prompt templates using LangChain patterns."""

    def __init__(self, template_manager: TemplateManager, cache: PromptCache):
        self.template_manager = template_manager
        self.cache = cache
        try:
            self._tokenizer = tiktoken.get_encoding("cl100k_base")
        except Exception:
            self._tokenizer = None
            logger.warning("tiktoken_not_available")

    async def compile(
        self,
        template_id: str,
        context: Optional[Dict[str, Any]] = None,
        use_cache: bool = True,
    ) -> Dict[str, Any]:
        """
        Compile a template into final prompt.

        Args:
            template_id: Template identifier
            context: Variables for template rendering
            use_cache: Whether to use/update cache

        Returns:
            Dict with compiled prompt and metadata
        """
        context = context or {}

        # Check cache
        if use_cache:
            cache_key = self.cache.make_key(template_id, context)
            cached = await self.cache.get(cache_key)
            if cached:
                return {
                    "compiled": cached,
                    "template_id": template_id,
                    "token_count": self.count_tokens(cached),
                    "cached": True,
                }

        # Load template
        template = await self.template_manager.get_template(template_id)
        if not template:
            raise ValueError(f"Template not found: {template_id}")

        # Compile sections
        compiled_parts = []

        for section in sorted(template["sections"], key=lambda s: s["priority"], reverse=True):
            content = section["content"]

            # Process conditionals (simple {{#if var}}...{{/if}})
            content = self._process_conditionals(content, context)

            # Replace variables ({{var}})
            content = self._replace_variables(content, context)

            # Skip empty sections
            if content.strip():
                compiled_parts.append(content)

        # Join all parts
        compiled = "\n\n".join(compiled_parts)

        # Cache result
        if use_cache:
            await self.cache.set(cache_key, compiled)

        token_count = self.count_tokens(compiled)

        logger.info(
            "prompt_compiled",
            template_id=template_id,
            token_count=token_count,
            sections=len(template["sections"]),
        )

        return {
            "compiled": compiled,
            "template_id": template_id,
            "token_count": token_count,
            "cached": False,
        }

    def _process_conditionals(self, content: str, context: Dict[str, Any]) -> str:
        """Process simple conditionals in content."""
        # Pattern for {{#if var}}...{{/if}}
        pattern = r'\{\{#if\s+(\w+)\}\}(.*?)\{\{/if\}\}'

        def replace_conditional(match):
            var_name = match.group(1)
            inner_content = match.group(2)

            # Check if variable is truthy
            if context.get(var_name):
                return inner_content
            return ""

        return re.sub(pattern, replace_conditional, content, flags=re.DOTALL)

    def _replace_variables(self, content: str, context: Dict[str, Any]) -> str:
        """Replace {{var}} placeholders with values."""
        # Pattern for {{var}}
        pattern = r'\{\{(\w+)\}\}'

        def replace_var(match):
            var_name = match.group(1)
            value = context.get(var_name, "")
            return str(value) if value else ""

        return re.sub(pattern, replace_var, content)

    def count_tokens(self, text: str) -> int:
        """Count tokens in text using tiktoken."""
        if self._tokenizer:
            return len(self._tokenizer.encode(text))
        # Fallback: rough estimate (1 token ~ 4 chars)
        return len(text) // 4

    async def preview(
        self,
        template_id: str,
        context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Preview a compiled template without caching."""
        return await self.compile(template_id, context, use_cache=False)
