"""Prompt Builder service main application."""

from contextlib import asynccontextmanager
from datetime import datetime
from typing import List
import time
from fastapi import FastAPI, HTTPException, status, Depends, Request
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
    TemplateCreate,
    TemplateUpdate,
    TemplateResponse,
    CompileRequest,
    CompileResponse,
    TokenCountRequest,
    TokenCountResponse,
    CacheStatsResponse,
    HealthCheckResponse,
)
from templates.manager import TemplateManager
from templates.cache import PromptCache
from templates.system_templates import get_system_templates
from compiler.prompt_compiler import PromptCompiler

# Setup logging
setup_logging(config.service_name, config.log_level, config.json_logs)
logger = structlog.get_logger()

# Global instances
db: PostgresConfig = None
redis_client: aioredis.Redis = None
prompt_cache: PromptCache = None
metrics = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    global db, redis_client, prompt_cache, metrics

    logger.info("starting_prompt_builder", port=config.service_port)

    # Initialize metrics
    metrics = create_metrics_collector(config.service_name)

    # Initialize database
    db = PostgresConfig(config.postgres_url)
    await db.connect()

    # Initialize Redis
    redis_client = await aioredis.from_url(config.redis_url)

    # Initialize cache
    prompt_cache = PromptCache(redis_client)

    # Initialize system templates
    await _initialize_system_templates()

    yield

    # Cleanup
    logger.info("shutting_down_prompt_builder")
    await redis_client.close()
    await db.disconnect()


async def _initialize_system_templates():
    """Initialize system templates if they don't exist."""
    async for session in db.get_session():
        manager = TemplateManager(session)

        for template_data in get_system_templates():
            try:
                existing = await manager.get_template(template_data["template_id"])
                if not existing:
                    await manager.create_template(**template_data)
                    logger.info("system_template_created", template_id=template_data["template_id"])
            except Exception as e:
                logger.warning(
                    "system_template_init_failed",
                    template_id=template_data["template_id"],
                    error=str(e),
                )
        break


app = FastAPI(
    title="ChatbotAI Prompt Builder",
    description="Prompt template management and compilation service",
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


# ===========================================
# TEMPLATE ENDPOINTS
# ===========================================


@app.post("/templates", response_model=TemplateResponse)
async def create_template(
    template_data: TemplateCreate,
    session=Depends(get_db_session),
):
    """Create a new template."""
    manager = TemplateManager(session)

    try:
        template = await manager.create_template(
            template_id=template_data.template_id,
            name=template_data.name,
            description=template_data.description,
            is_system=template_data.is_system,
            sections=[s.model_dump() for s in template_data.sections],
            extra_metadata=template_data.metadata,
        )
        return TemplateResponse(**template)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@app.get("/templates", response_model=List[TemplateResponse])
async def list_templates(
    include_system: bool = True,
    session=Depends(get_db_session),
):
    """List all templates."""
    manager = TemplateManager(session)
    templates = await manager.list_templates(include_system=include_system)
    return [TemplateResponse(**t) for t in templates]


@app.get("/templates/{template_id}", response_model=TemplateResponse)
async def get_template(
    template_id: str,
    session=Depends(get_db_session),
):
    """Get a template by ID."""
    manager = TemplateManager(session)
    template = await manager.get_template(template_id)

    if not template:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Template not found",
        )

    return TemplateResponse(**template)


@app.patch("/templates/{template_id}", response_model=TemplateResponse)
async def update_template(
    template_id: str,
    template_data: TemplateUpdate,
    session=Depends(get_db_session),
):
    """Update a template."""
    manager = TemplateManager(session)

    sections = None
    if template_data.sections is not None:
        sections = [s.model_dump() for s in template_data.sections]

    template = await manager.update_template(
        template_id=template_id,
        name=template_data.name,
        description=template_data.description,
        sections=sections,
        extra_metadata=template_data.metadata,
    )

    if not template:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Template not found",
        )

    # Clear cache for this template
    await prompt_cache.clear_template(template_id)

    return TemplateResponse(**template)


@app.delete("/templates/{template_id}")
async def delete_template(
    template_id: str,
    session=Depends(get_db_session),
):
    """Delete a template."""
    manager = TemplateManager(session)
    deleted = await manager.delete_template(template_id)

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Template not found",
        )

    # Clear cache for this template
    await prompt_cache.clear_template(template_id)

    return {"status": "ok", "message": f"Template {template_id} deleted"}


# ===========================================
# COMPILE ENDPOINTS
# ===========================================


@app.post("/compile", response_model=CompileResponse)
async def compile_prompt(
    request: CompileRequest,
    session=Depends(get_db_session),
):
    """Compile a prompt template."""
    manager = TemplateManager(session)
    compiler = PromptCompiler(manager, prompt_cache)

    try:
        result = await compiler.compile(
            template_id=request.template_id,
            context=request.context,
            use_cache=request.use_cache,
        )
        return CompileResponse(**result)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        )


@app.post("/count-tokens", response_model=TokenCountResponse)
async def count_tokens(
    request: TokenCountRequest,
    session=Depends(get_db_session),
):
    """Count tokens in text."""
    manager = TemplateManager(session)
    compiler = PromptCompiler(manager, prompt_cache)

    token_count = compiler.count_tokens(request.text)

    return TokenCountResponse(
        token_count=token_count,
        text_length=len(request.text),
    )


# ===========================================
# CACHE ENDPOINTS
# ===========================================


@app.get("/cache/stats", response_model=CacheStatsResponse)
async def get_cache_stats():
    """Get cache statistics."""
    stats = await prompt_cache.get_stats()
    return CacheStatsResponse(**stats)


@app.delete("/cache")
async def clear_cache():
    """Clear all prompt cache."""
    await prompt_cache.clear_all()
    return {"status": "ok", "message": "Cache cleared"}


# ===========================================
# HEALTH CHECK
# ===========================================


@app.get("/health", response_model=HealthCheckResponse)
async def health_check():
    """Health check endpoint."""
    dependencies = {}

    # Check database
    try:
        async for session in db.get_session():
            await session.execute("SELECT 1")
            dependencies["postgres"] = {"status": "healthy"}
            break
    except Exception as e:
        dependencies["postgres"] = {"status": "unhealthy", "error": str(e)}

    # Check Redis
    try:
        await redis_client.ping()
        dependencies["redis"] = {"status": "healthy"}
    except Exception as e:
        dependencies["redis"] = {"status": "unhealthy", "error": str(e)}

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
