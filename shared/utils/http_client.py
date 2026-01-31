"""HTTP client utility."""

import httpx
from typing import Optional, Dict, Any
import structlog

logger = structlog.get_logger()


class ServiceClient:
    """HTTP client for inter-service communication."""

    def __init__(self, base_url: str, timeout: int = 30):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._client: httpx.AsyncClient | None = None

    async def connect(self):
        """Initialize HTTP client."""
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(self.timeout),
            follow_redirects=True,
        )

    async def close(self):
        """Close HTTP client."""
        if self._client:
            await self._client.aclose()
            self._client = None

    async def get(
        self,
        path: str,
        params: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """HTTP GET request."""
        url = f"{self.base_url}{path}"
        try:
            response = await self._client.get(url, params=params, headers=headers)
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as e:
            logger.error("http_get_error", url=url, status=e.response.status_code)
            raise
        except Exception as e:
            logger.error("http_get_error", url=url, error=str(e))
            raise

    async def post(
        self,
        path: str,
        data: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """HTTP POST request."""
        url = f"{self.base_url}{path}"
        try:
            response = await self._client.post(url, json=data, headers=headers)
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as e:
            logger.error("http_post_error", url=url, status=e.response.status_code)
            raise
        except Exception as e:
            logger.error("http_post_error", url=url, error=str(e))
            raise

    async def patch(
        self,
        path: str,
        data: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """HTTP PATCH request."""
        url = f"{self.base_url}{path}"
        try:
            response = await self._client.patch(url, json=data, headers=headers)
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as e:
            logger.error("http_patch_error", url=url, status=e.response.status_code)
            raise
        except Exception as e:
            logger.error("http_patch_error", url=url, error=str(e))
            raise

    async def delete(
        self,
        path: str,
        headers: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """HTTP DELETE request."""
        url = f"{self.base_url}{path}"
        try:
            response = await self._client.delete(url, headers=headers)
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as e:
            logger.error("http_delete_error", url=url, status=e.response.status_code)
            raise
        except Exception as e:
            logger.error("http_delete_error", url=url, error=str(e))
            raise

    async def health_check(self) -> bool:
        """Check if the service is healthy."""
        try:
            response = await self._client.get(f"{self.base_url}/health")
            return response.status_code == 200
        except Exception:
            return False
