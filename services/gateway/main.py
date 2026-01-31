"""Gateway service main application."""

from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from typing import Optional
import time
from fastapi import FastAPI, Request, Response, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.middleware.cors import CORSMiddleware
import redis.asyncio as aioredis
import structlog
from prometheus_client import make_asgi_app

from shared.config.postgres import PostgresConfig
from shared.middleware.request_id import RequestIDMiddleware
from shared.middleware.error_handler import ErrorHandlerMiddleware
from shared.middleware.logging import LoggingMiddleware
from shared.utils.logging import setup_logging
from shared.utils.metrics import create_metrics_collector

from config import config
from models import (
    UserRegister,
    UserLogin,
    TokenResponse,
    RefreshTokenRequest,
    UserResponse,
    HealthCheckResponse,
)
from auth.jwt_handler import jwt_handler
from auth.user_manager import UserManager
from rate_limit.limiter import RateLimiter
from routing.router import ServiceRouter

# Setup logging
setup_logging(config.service_name, config.log_level, config.json_logs)
logger = structlog.get_logger()

# Security
security = HTTPBearer(auto_error=False)

# Global instances
db: PostgresConfig = None
redis_client: aioredis.Redis = None
rate_limiter: RateLimiter = None
service_router: ServiceRouter = None
metrics = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    global db, redis_client, rate_limiter, service_router, metrics

    logger.info("starting_gateway_service", port=config.service_port)

    # Initialize metrics
    metrics = create_metrics_collector(config.service_name)

    # Initialize database
    db = PostgresConfig(config.postgres_url)
    await db.connect()

    # Initialize Redis
    redis_client = await aioredis.from_url(config.redis_url)

    # Initialize rate limiter
    rate_limiter = RateLimiter(redis_client)

    # Initialize service router
    service_router = ServiceRouter()
    await service_router.connect()

    yield

    # Cleanup
    logger.info("shutting_down_gateway_service")
    await service_router.close()
    await redis_client.close()
    await db.disconnect()


app = FastAPI(
    title="ChatbotAI Gateway",
    description="API Gateway with JWT authentication and rate limiting",
    version="2.0.0",
    lifespan=lifespan,
)

# Add middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(LoggingMiddleware)
app.add_middleware(ErrorHandlerMiddleware)
app.add_middleware(RequestIDMiddleware)

# Mount metrics endpoint
metrics_app = make_asgi_app()
app.mount("/metrics", metrics_app)


# Metrics middleware
@app.middleware("http")
async def metrics_middleware(request: Request, call_next):
    """Track request metrics."""
    start_time = time.time()
    response = await call_next(request)
    duration = time.time() - start_time

    if metrics and not request.url.path.startswith("/metrics"):
        metrics.record_request(
            method=request.method,
            endpoint=request.url.path,
            status=response.status_code,
            duration=duration,
        )

    return response


async def get_db_session():
    """Dependency for database session."""
    async for session in db.get_session():
        yield session


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
):
    """Dependency to get current authenticated user."""
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = jwt_handler.verify_token(credentials.credentials)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return payload


async def get_optional_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
):
    """Dependency to optionally get current user."""
    if not credentials:
        return None

    return jwt_handler.verify_token(credentials.credentials)


async def check_rate_limit(request: Request):
    """Dependency to check rate limit."""
    # Use IP address or user ID as identifier
    identifier = request.client.host

    allowed, remaining, reset_at = await rate_limiter.check_rate_limit(identifier)

    # Add rate limit headers to response
    request.state.rate_limit_remaining = remaining
    request.state.rate_limit_reset = reset_at

    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded",
            headers={
                "X-RateLimit-Limit": str(config.rate_limit_requests),
                "X-RateLimit-Remaining": "0",
                "X-RateLimit-Reset": reset_at.isoformat(),
            },
        )


# ===========================================
# AUTH ENDPOINTS
# ===========================================


@app.post("/auth/register", response_model=UserResponse)
async def register(
    user_data: UserRegister,
    session=Depends(get_db_session),
):
    """Register a new user."""
    user_manager = UserManager(session)
    user = await user_manager.create_user(
        username=user_data.username,
        password=user_data.password,
        email=user_data.email,
    )

    if not user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username or email already exists",
        )

    return UserResponse(**user)


@app.post("/auth/login", response_model=TokenResponse)
async def login(
    user_data: UserLogin,
    session=Depends(get_db_session),
):
    """Login and get JWT tokens."""
    user_manager = UserManager(session)
    user = await user_manager.authenticate_user(
        username=user_data.username,
        password=user_data.password,
    )

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
        )

    # Create tokens
    access_token = jwt_handler.create_access_token(
        user_id=str(user["user_id"]),  # Convert UUID to string for JWT
        username=user["username"],
        role=user["role"],
    )
    refresh_token = jwt_handler.create_refresh_token(
        user_id=str(user["user_id"]),  # Convert UUID to string for JWT
        username=user["username"],
        role=user["role"],
    )

    # Store refresh token hash
    from hashlib import sha256
    token_hash = sha256(refresh_token.encode()).hexdigest()
    expires_at = datetime.utcnow() + timedelta(days=config.jwt_refresh_token_expire_days)
    await user_manager.store_refresh_token(user["user_id"], token_hash, expires_at)  # Pass UUID directly

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=config.jwt_access_token_expire_minutes * 60,
    )


@app.post("/auth/refresh", response_model=TokenResponse)
async def refresh_token(
    refresh_data: RefreshTokenRequest,
    session=Depends(get_db_session),
):
    """Refresh access token."""
    # Verify refresh token
    payload = jwt_handler.verify_token(refresh_data.refresh_token, token_type="refresh")
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
        )

    # Verify token exists in database
    from hashlib import sha256
    token_hash = sha256(refresh_data.refresh_token.encode()).hexdigest()
    user_manager = UserManager(session)

    is_valid = await user_manager.verify_refresh_token(payload["sub"], token_hash)
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token revoked or expired",
        )

    # Create new tokens
    access_token = jwt_handler.create_access_token(
        user_id=payload["sub"],
        username=payload["username"],
        role=payload["role"],
    )
    new_refresh_token = jwt_handler.create_refresh_token(
        user_id=payload["sub"],
        username=payload["username"],
        role=payload["role"],
    )

    # Store new refresh token
    new_token_hash = sha256(new_refresh_token.encode()).hexdigest()
    expires_at = datetime.utcnow() + timedelta(days=config.jwt_refresh_token_expire_days)
    await user_manager.store_refresh_token(payload["sub"], new_token_hash, expires_at)

    return TokenResponse(
        access_token=access_token,
        refresh_token=new_refresh_token,
        expires_in=config.jwt_access_token_expire_minutes * 60,
    )


@app.get("/auth/me", response_model=UserResponse)
async def get_me(
    current_user=Depends(get_current_user),
    session=Depends(get_db_session),
):
    """Get current user information."""
    user_manager = UserManager(session)
    user = await user_manager.get_user_by_id(current_user["sub"])

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    return UserResponse(**user)


# ===========================================
# ADMIN ENDPOINTS
# ===========================================


@app.post("/admin/rate-limit/reset")
async def reset_rate_limit(
    identifier: str,
    current_user=Depends(get_current_user),
):
    """Reset rate limit for an identifier (admin only)."""
    if current_user.get("role") != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )

    await rate_limiter.reset_rate_limit(identifier)
    return {"status": "ok", "message": f"Rate limit reset for {identifier}"}


# ===========================================
# HEALTH CHECK
# ===========================================


@app.get("/health", response_model=HealthCheckResponse)
async def health_check():
    """Health check endpoint with service status."""
    # Check dependencies
    dependencies = {}

    # Check Redis
    try:
        await redis_client.ping()
        dependencies["redis"] = {"status": "healthy"}
    except Exception as e:
        dependencies["redis"] = {"status": "unhealthy", "error": str(e)}

    # Check backend services
    service_health = await service_router.health_check_services()
    dependencies["services"] = service_health

    overall_status = "healthy"
    if dependencies["redis"].get("status") != "healthy":
        overall_status = "degraded"

    return HealthCheckResponse(
        status=overall_status,
        service=config.service_name,
        timestamp=datetime.utcnow(),
        dependencies=dependencies,
    )


# ===========================================
# PROXY ROUTES
# ===========================================


@app.api_route(
    "/api/{path:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    dependencies=[Depends(check_rate_limit)],
)
async def proxy_to_backend(
    request: Request,
    path: str,
    current_user=Depends(get_optional_user),
):
    """Proxy requests to backend services."""
    full_path = f"/api/{path}"
    return await service_router.proxy_request(request, full_path, current_user)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host=config.service_host,
        port=config.service_port,
        reload=True,
    )
