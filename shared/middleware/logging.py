"""Logging middleware."""

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
import structlog
import time

logger = structlog.get_logger()


class LoggingMiddleware(BaseHTTPMiddleware):
    """Middleware to log all HTTP requests."""

    async def dispatch(self, request: Request, call_next):
        start_time = time.time()

        response = await call_next(request)

        duration_ms = (time.time() - start_time) * 1000

        # Skip health check logging to reduce noise
        if request.url.path != "/health":
            logger.info(
                "http_request",
                method=request.method,
                path=request.url.path,
                status_code=response.status_code,
                duration_ms=round(duration_ms, 2),
                request_id=getattr(request.state, "request_id", None),
            )

        return response
