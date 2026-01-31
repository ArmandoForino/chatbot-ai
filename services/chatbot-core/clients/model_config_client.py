"""Model Config service client."""

from typing import Optional, Dict, Any, List
from shared.utils.http_client import ServiceClient
import structlog

logger = structlog.get_logger()


class ModelConfigClient(ServiceClient):
    """Client for Model Config service."""

    def __init__(self, base_url: str, internal_token: str, timeout: int = 30):
        super().__init__(base_url, timeout)
        self.internal_token = internal_token
        self._config_cache: Dict[str, Dict[str, Any]] = {}

    async def get_model_config(self, name: str, use_cache: bool = True) -> Optional[Dict[str, Any]]:
        """Get model configuration with credentials.

        Args:
            name: Configuration name
            use_cache: Whether to use cached config (default: True)

        Returns:
            Configuration dict with API key, or None if not found
        """
        # Check cache first
        if use_cache and name in self._config_cache:
            logger.debug("model_config_cache_hit", name=name)
            return self._config_cache[name]

        try:
            config = await self.get(
                f"/configs/{name}/full",
                headers={"X-Internal-Token": self.internal_token}
            )
            # Cache the result
            self._config_cache[name] = config
            logger.info("model_config_loaded", name=name, provider=config.get("provider_type"))
            return config
        except Exception as e:
            logger.error("get_model_config_failed", name=name, error=str(e))
            return None

    async def list_active_configs(self) -> List[Dict[str, Any]]:
        """List all active model configurations.

        Returns:
            List of configuration dicts (without API keys)
        """
        try:
            result = await self.get("/configs", params={"active_only": "true"})
            return result.get("configs", [])
        except Exception as e:
            logger.error("list_configs_failed", error=str(e))
            return []

    async def test_config(self, name: str, test_prompt: Optional[str] = None) -> Dict[str, Any]:
        """Test a model configuration connection.

        Args:
            name: Configuration name
            test_prompt: Optional custom test prompt

        Returns:
            Test result dict
        """
        try:
            data = {"test_prompt": test_prompt} if test_prompt else None
            result = await self.post(f"/configs/{name}/test", data=data)
            return result
        except Exception as e:
            logger.error("test_config_failed", name=name, error=str(e))
            return {"success": False, "error": str(e)}

    def clear_cache(self, name: Optional[str] = None):
        """Clear cached configurations.

        Args:
            name: If provided, clear only this config. Otherwise clear all.
        """
        if name:
            self._config_cache.pop(name, None)
            logger.debug("model_config_cache_cleared", name=name)
        else:
            self._config_cache.clear()
            logger.debug("model_config_cache_cleared_all")

    def get_cached_config(self, name: str) -> Optional[Dict[str, Any]]:
        """Get a cached configuration without making an API call.

        Args:
            name: Configuration name

        Returns:
            Cached config or None
        """
        return self._config_cache.get(name)
