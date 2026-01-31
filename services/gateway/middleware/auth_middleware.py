# ==============================================
# Gateway Service - Authentication Middleware
# ==============================================

from fastapi import Request, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from typing import Optional
import structlog

from config import config
from auth.jwt_handler import jwt_handler
from models import TokenData

logger = structlog.get_logger()

security = HTTPBearer(auto_error=False)


class AuthMiddleware:
    """Authentication middleware for JWT validation."""

    def __init__(self):
        self.enabled = config.enable_authentication
        self.public_endpoints = set(config.public_endpoints)

    def is_public_endpoint(self, path: str) -> bool:
        """Check if endpoint is public (doesn't require auth)."""
        # Exact match
        if path in self.public_endpoints:
            return True

        # Prefix match (for docs endpoints)
        for public_path in self.public_endpoints:
            if path.startswith(public_path):
                return True

        return False

    async def authenticate_request(
        self, request: Request
    ) -> Optional[TokenData]:
        """
        Authenticate request and return token data.

        Returns None if authentication is disabled or endpoint is public.
        Raises HTTPException if authentication fails.
        """
        path = request.url.path

        # Skip authentication for public endpoints
        if self.is_public_endpoint(path):
            return None

        # Skip if authentication is disabled
        if not self.enabled:
            return None

        # Extract authorization header
        auth_header = request.headers.get("Authorization")
        if not auth_header:
            logger.warning("missing_authorization_header", path=path)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing authorization header",
                headers={"WWW-Authenticate": "Bearer"},
            )

        # Parse bearer token
        if not auth_header.startswith("Bearer "):
            logger.warning("invalid_authorization_format", path=path)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authorization format. Expected: Bearer <token>",
                headers={"WWW-Authenticate": "Bearer"},
            )

        token = auth_header[7:]  # Remove "Bearer " prefix

        # Verify token
        token_data = jwt_handler.verify_token(token)
        if token_data is None:
            logger.warning("invalid_token", path=path)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired token",
                headers={"WWW-Authenticate": "Bearer"},
            )

        logger.debug(
            "request_authenticated",
            path=path,
            user_id=token_data.sub,
        )

        return token_data


# Global auth middleware instance
auth_middleware = AuthMiddleware()
