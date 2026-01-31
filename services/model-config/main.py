"""Model Config service main application."""

from contextlib import asynccontextmanager
from datetime import datetime
import time
from fastapi import FastAPI, HTTPException, status, Depends, Query, Header
from fastapi.middleware.cors import CORSMiddleware
import redis.asyncio as aioredis
import structlog
from prometheus_client import make_asgi_app
from typing import Optional

from shared.config.postgres import PostgresConfig
from shared.middleware.request_id import RequestIDMiddleware
from shared.middleware.error_handler import ErrorHandlerMiddleware
from shared.middleware.logging import LoggingMiddleware
from shared.utils.logging import setup_logging
from shared.utils.metrics import create_metrics_collector

from config import config
from models import (
    ModelConfigCreate,
    ModelConfigUpdate,
    ModelConfigResponse,
    ModelConfigListResponse,
    ConnectionTestRequest,
    ConnectionTestResponse,
    HealthCheckResponse,
    ProviderType,
)
from storage.postgres_store import PostgresModelConfigStore
from storage.redis_store import RedisModelConfigCache
from providers import (
    OllamaProviderTester,
    OpenAIProviderTester,
    AnthropicProviderTester,
    TestResult,
)

# Setup logging
setup_logging(config.service_name, config.log_level, config.json_logs)
logger = structlog.get_logger()

# Global instances
db: PostgresConfig = None
redis_client: aioredis.Redis = None
redis_cache: RedisModelConfigCache = None
metrics = None

# Provider testers
PROVIDER_TESTERS = {
    ProviderType.OLLAMA: OllamaProviderTester(),
    ProviderType.OPENAI: OpenAIProviderTester(),
    ProviderType.ANTHROPIC: AnthropicProviderTester(),
    ProviderType.CUSTOM: OpenAIProviderTester(),  # Custom uses OpenAI-compatible API
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    global db, redis_client, redis_cache, metrics

    logger.info("starting_model_config_service", port=config.service_port)

    # Initialize metrics
    metrics = create_metrics_collector(config.service_name)

    # Initialize database
    db = PostgresConfig(config.postgres_url)
    await db.connect()

    # Create tables if they don't exist
    from storage.postgres_store import ModelConfig
    from shared.config.postgres import Base
    async with db.engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("database_tables_initialized")

    # Initialize Redis
    redis_client = await aioredis.from_url(
        config.redis_url,
        encoding="utf-8",
        decode_responses=True,
    )

    # Initialize Redis cache
    redis_cache = RedisModelConfigCache(redis_client)

    yield

    # Cleanup
    logger.info("shutting_down_model_config_service")
    await redis_client.close()
    await db.disconnect()


app = FastAPI(
    title="ChatbotAI Model Config",
    description="Model configuration management service for LLM providers",
    version="1.0.0",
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
async def metrics_middleware(request, call_next):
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


def verify_internal_token(x_internal_token: str = Header(...)) -> bool:
    """Verify internal service token for sensitive endpoints."""
    if x_internal_token != config.internal_service_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid internal service token",
        )
    return True


# ===========================================
# MODEL CONFIG CRUD ENDPOINTS
# ===========================================


@app.post("/configs", response_model=ModelConfigResponse, status_code=status.HTTP_201_CREATED)
async def create_config(
    config_data: ModelConfigCreate,
    db_session=Depends(get_db_session),
):
    """Create a new model configuration."""
    store = PostgresModelConfigStore(db_session)

    # Check if already exists
    if await store.exists(config_data.name):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Configuration '{config_data.name}' already exists",
        )

    # Create config
    config_dict = config_data.model_dump()
    config_dict["provider_type"] = config_data.provider_type.value
    result = await store.create(config_dict)

    # Cache in Redis
    await redis_cache.set_config(result["name"], result)

    logger.info("model_config_created", name=result["name"], provider=result["provider_type"])

    return ModelConfigResponse(**result)


@app.get("/configs", response_model=ModelConfigListResponse)
async def list_configs(
    active_only: bool = Query(default=False, description="Return only active configurations"),
    db_session=Depends(get_db_session),
):
    """List all model configurations."""
    store = PostgresModelConfigStore(db_session)
    configs = await store.list_all(active_only=active_only)
    total = await store.count(active_only=active_only)

    return ModelConfigListResponse(
        configs=[ModelConfigResponse(**c) for c in configs],
        total=total,
    )


@app.get("/configs/{name}", response_model=ModelConfigResponse)
async def get_config(
    name: str,
    db_session=Depends(get_db_session),
):
    """Get a model configuration by name."""
    # Try cache first
    cached = await redis_cache.get_config(name)
    if cached:
        return ModelConfigResponse(**cached)

    # Fall back to database
    store = PostgresModelConfigStore(db_session)
    result = await store.get(name)

    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Configuration '{name}' not found",
        )

    # Cache result
    await redis_cache.set_config(name, result)

    return ModelConfigResponse(**result)


@app.patch("/configs/{name}", response_model=ModelConfigResponse)
async def update_config(
    name: str,
    update_data: ModelConfigUpdate,
    db_session=Depends(get_db_session),
):
    """Update a model configuration."""
    store = PostgresModelConfigStore(db_session)

    # Check exists
    if not await store.exists(name):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Configuration '{name}' not found",
        )

    # Update
    update_dict = update_data.model_dump(exclude_unset=True)
    result = await store.update(name, update_dict)

    # Update cache
    await redis_cache.set_config(name, result)

    logger.info("model_config_updated", name=name)

    return ModelConfigResponse(**result)


@app.delete("/configs/{name}")
async def delete_config(
    name: str,
    db_session=Depends(get_db_session),
):
    """Delete a model configuration."""
    store = PostgresModelConfigStore(db_session)

    if not await store.delete(name):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Configuration '{name}' not found",
        )

    # Remove from cache
    await redis_cache.delete_config(name)

    logger.info("model_config_deleted", name=name)

    return {"status": "ok", "message": f"Configuration '{name}' deleted"}


# ===========================================
# CONNECTION TEST ENDPOINT
# ===========================================


@app.post("/configs/{name}/test", response_model=ConnectionTestResponse)
async def test_connection(
    name: str,
    test_request: Optional[ConnectionTestRequest] = None,
    db_session=Depends(get_db_session),
):
    """Test connection to a configured model."""
    store = PostgresModelConfigStore(db_session)

    # Get config with API key
    config_data = await store.get_with_api_key(name)
    if not config_data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Configuration '{name}' not found",
        )

    # Get test prompt
    test_prompt = test_request.test_prompt if test_request else "Say 'Connection successful' in exactly two words."

    # Get provider type
    provider_type = ProviderType(config_data["provider_type"])
    tester = PROVIDER_TESTERS.get(provider_type)

    if not tester:
        return ConnectionTestResponse(
            name=name,
            provider_type=provider_type,
            success=False,
            error=f"No tester available for provider '{provider_type.value}'",
            tested_at=datetime.utcnow(),
        )

    # Run test
    logger.info("testing_model_connection", name=name, provider=provider_type.value)
    result: TestResult = await tester.test_connection(config_data, test_prompt)

    return ConnectionTestResponse(
        name=name,
        provider_type=provider_type,
        success=result.success,
        response_text=result.response_text,
        latency_ms=result.latency_ms,
        error=result.error,
        tested_at=datetime.utcnow(),
    )


# ===========================================
# INTERNAL ENDPOINTS (for chatbot-core)
# ===========================================


@app.get("/configs/{name}/full", include_in_schema=False)
async def get_config_with_credentials(
    name: str,
    db_session=Depends(get_db_session),
    _: bool = Depends(verify_internal_token),
):
    """Internal endpoint: Get config with decrypted API key.

    This endpoint is for internal service-to-service communication only.
    Requires X-Internal-Token header.
    """
    store = PostgresModelConfigStore(db_session)
    result = await store.get_with_api_key(name)

    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Configuration '{name}' not found",
        )

    # Check if active
    if not result.get("is_active", True):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Configuration '{name}' is not active",
        )

    return result


# ===========================================
# HEALTH CHECK
# ===========================================


@app.get("/health", response_model=HealthCheckResponse)
async def health_check():
    """Health check endpoint."""
    dependencies = {}

    # Check Redis
    try:
        await redis_client.ping()
        dependencies["redis"] = {"status": "healthy"}
    except Exception as e:
        dependencies["redis"] = {"status": "unhealthy", "error": str(e)}

    # Check PostgreSQL
    try:
        async for session in db.get_session():
            from sqlalchemy import text
            await session.execute(text("SELECT 1"))
            dependencies["postgres"] = {"status": "healthy"}
            break
    except Exception as e:
        dependencies["postgres"] = {"status": "unhealthy", "error": str(e)}

    overall_status = "healthy"
    for dep in dependencies.values():
        if dep.get("status") != "healthy":
            overall_status = "unhealthy"
            break

    return HealthCheckResponse(
        status=overall_status,
        service=config.service_name,
        timestamp=datetime.utcnow(),
        dependencies=dependencies,
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host=config.service_host,
        port=config.service_port,
        reload=True,
    )
