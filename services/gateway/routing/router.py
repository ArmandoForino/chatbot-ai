"""Service router for proxying requests to backend services."""

import httpx
from typing import Dict, Optional, Any, Tuple
from fastapi import Request, Response
from fastapi.responses import StreamingResponse
from datetime import datetime
import structlog

from config import config

logger = structlog.get_logger()


class ServiceRouter:
    """Routes requests to appropriate backend services."""

    def __init__(self):
        # Timeout configurabile da config
        self.timeout = config.upstream_timeout_seconds

        # Service URL mapping
        self.service_urls = {
            "chatbot-core": config.chatbot_core_url,
            "mcp-server": config.mcp_server_url,
            "prompt-builder": config.prompt_builder_url,
            "knowledge-base": config.knowledge_base_url,
            "session-manager": config.session_manager_url,
        }

        # Path prefix to service mapping (ROBUSTO - non fragile come keyword matching)
        self.route_mapping = {
            "/api/chat": "chatbot-core",
            "/api/conversations": "chatbot-core",
            "/api/tools": "mcp-server",
            "/api/execute": "mcp-server",
            "/api/circuit-breakers": "mcp-server",
            "/api/prompts": "prompt-builder",
            "/api/templates": "prompt-builder",
            "/api/compile": "prompt-builder",
            "/api/count-tokens": "prompt-builder",
            "/api/documents": "knowledge-base",
            "/api/search": "knowledge-base",
            "/api/knowledge": "knowledge-base",
            "/api/sessions": "session-manager",
        }

        self._client: Optional[httpx.AsyncClient] = None

    async def connect(self):
        """Initialize HTTP client."""
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(self.timeout),
            follow_redirects=True,
        )
        logger.info("service_router_initialized", timeout=self.timeout)

    async def close(self):
        """Close HTTP client."""
        if self._client:
            await self._client.aclose()
            logger.info("service_router_closed")

    def get_service_for_path(self, path: str) -> Optional[str]:
        """
        Determine which service should handle the request using prefix matching.

        Args:
            path: Request path (e.g., "/api/chat")

        Returns:
            Service name or None if no match
        """
        for prefix, service in self.route_mapping.items():
            if path.startswith(prefix):
                return service
        return None

    def get_service_url(self, path: str) -> Optional[str]:
        """Get the backend service URL for a given path (deprecated - use get_service_for_path)."""
        service = self.get_service_for_path(path)
        if service:
            return self.service_urls.get(service)
        return None

    def rewrite_path(self, path: str) -> str:
        """Rewrite path for backend service."""
        # Remove /api prefix if present
        if path.startswith("/api/"):
            path = path[4:]  # Remove /api
        return path

    async def proxy_request(
        self,
        request: Request,
        path: str,
        user_info: Optional[Dict[str, Any]] = None,
    ) -> Response:
        """Proxy a request to the appropriate backend service."""
        start_time = datetime.utcnow()

        # Determine target service using prefix matching
        service = self.get_service_for_path(path)

        if not service:
            logger.warning("service_not_found", path=path)
            return Response(
                content='{"detail": "Service not found"}',
                status_code=404,
                media_type="application/json",
            )

        service_url = self.service_urls.get(service)
        if not service_url:
            logger.error("invalid_service", service=service)
            return Response(
                content='{"detail": "Internal server error"}',
                status_code=500,
                media_type="application/json",
            )

        # Build target URL
        rewritten_path = self.rewrite_path(path)
        target_url = f"{service_url}{rewritten_path}"

        # Copy headers, add user info
        headers = dict(request.headers)
        # Remove headers that httpx should recalculate
        headers_to_remove = ["host", "content-length", "connection"]
        for header in headers_to_remove:
            headers.pop(header, None)
            headers.pop(header.title(), None)

        if user_info:
            headers["X-User-ID"] = user_info.get("sub", "")
            headers["X-Username"] = user_info.get("username", "")
            headers["X-User-Role"] = user_info.get("role", "")

        # Get request body
        body = await request.body()

        logger.info(
            "proxying_request",
            method=request.method,
            path=path,
            service=service,
            target=target_url,
        )

        try:
            # Check if this is a streaming request
            if "stream" in path.lower() or request.headers.get("Accept") == "text/event-stream":
                return await self._proxy_streaming(
                    request.method,
                    target_url,
                    headers,
                    body,
                    request.query_params,
                )

            # Regular request
            response = await self._client.request(
                method=request.method,
                url=target_url,
                headers=headers,
                content=body,
                params=dict(request.query_params),
            )

            # Calculate duration
            duration = (datetime.utcnow() - start_time).total_seconds() * 1000

            logger.info(
                "request_proxied",
                method=request.method,
                path=path,
                service=service,
                status_code=response.status_code,
                duration_ms=round(duration, 2),
            )

            return Response(
                content=response.content,
                status_code=response.status_code,
                headers=dict(response.headers),
                media_type=response.headers.get("content-type"),
            )

        except httpx.TimeoutException as e:
            duration = (datetime.utcnow() - start_time).total_seconds() * 1000
            logger.error(
                "service_timeout",
                target=target_url,
                error=str(e),
                duration_ms=round(duration, 2),
            )
            return Response(
                content='{"detail": "Service timeout"}',
                status_code=504,
                media_type="application/json",
            )
        except httpx.ConnectError as e:
            duration = (datetime.utcnow() - start_time).total_seconds() * 1000
            logger.error(
                "service_connection_error",
                target=target_url,
                error=str(e),
                duration_ms=round(duration, 2),
            )
            return Response(
                content='{"detail": "Service unavailable"}',
                status_code=503,
                media_type="application/json",
            )
        except Exception as e:
            duration = (datetime.utcnow() - start_time).total_seconds() * 1000
            logger.error(
                "proxy_error",
                target=target_url,
                error=str(e),
                duration_ms=round(duration, 2),
            )
            return Response(
                content='{"detail": "Internal server error"}',
                status_code=500,
                media_type="application/json",
            )

    async def _proxy_streaming(
        self,
        method: str,
        url: str,
        headers: Dict[str, str],
        body: bytes,
        params: Dict[str, str],
    ) -> StreamingResponse:
        """Proxy a streaming request."""

        async def stream_generator():
            async with self._client.stream(
                method=method,
                url=url,
                headers=headers,
                content=body,
                params=params,
            ) as response:
                async for chunk in response.aiter_bytes():
                    yield chunk

        return StreamingResponse(
            stream_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
            },
        )

    async def health_check_services(self) -> Dict[str, Any]:
        """Check health of all backend services with response time tracking."""
        results = {}

        for service_name, url in self.service_urls.items():
            start_time = datetime.utcnow()
            try:
                response = await self._client.get(f"{url}/health", timeout=5.0)
                duration = (datetime.utcnow() - start_time).total_seconds() * 1000

                results[service_name] = {
                    "status": "healthy" if response.status_code == 200 else "unhealthy",
                    "status_code": response.status_code,
                    "response_time_ms": round(duration, 2),
                }
            except httpx.TimeoutException as e:
                duration = (datetime.utcnow() - start_time).total_seconds() * 1000
                results[service_name] = {
                    "status": "unhealthy",
                    "error": "timeout",
                    "error_detail": str(e),
                    "response_time_ms": round(duration, 2),
                }
            except httpx.ConnectError as e:
                duration = (datetime.utcnow() - start_time).total_seconds() * 1000
                results[service_name] = {
                    "status": "unhealthy",
                    "error": "connection_error",
                    "error_detail": str(e),
                    "response_time_ms": round(duration, 2),
                }
            except Exception as e:
                duration = (datetime.utcnow() - start_time).total_seconds() * 1000
                results[service_name] = {
                    "status": "unhealthy",
                    "error": "unknown",
                    "error_detail": str(e),
                    "response_time_ms": round(duration, 2),
                }

        return results
