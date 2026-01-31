"""Session Manager service main application."""

from contextlib import asynccontextmanager
from datetime import datetime
from typing import Optional
import time
import asyncio
from fastapi import FastAPI, HTTPException, status, Depends, Query, Request
from fastapi.middleware.cors import CORSMiddleware
import redis.asyncio as aioredis
import structlog
from prometheus_client import make_asgi_app

from shared.config.postgres import PostgresConfig
from shared.middleware.request_id import RequestIDMiddleware
from shared.middleware.error_handler import ErrorHandlerMiddleware
from shared.middleware.logging import LoggingMiddleware
from shared.utils.logging import setup_logging
from shared.utils.id_generator import generate_session_id
from shared.utils.metrics import create_metrics_collector

from config import config
from models import (
    SessionCreate,
    SessionUpdate,
    SessionResponse,
    MessageCreate,
    MessageResponse,
    MessagesResponse,
    TitleUpdateRequest,
    SessionListResponse,
    HealthCheckResponse,
)
from storage.redis_store import RedisSessionStore
from storage.postgres_store import PostgresSessionStore

# Setup logging
setup_logging(config.service_name, config.log_level, config.json_logs)
logger = structlog.get_logger()

# Global instances
db: PostgresConfig = None
redis_client: aioredis.Redis = None
redis_store: RedisSessionStore = None
metrics = None
cleanup_task: asyncio.Task = None


async def cleanup_expired_sessions():
    """Background task to cleanup expired sessions from Redis."""
    logger.info("starting_cleanup_task")

    while True:
        try:
            await asyncio.sleep(300)  # Run every 5 minutes

            logger.debug("running_session_cleanup")

            # Get all sessions from Redis and check expiration
            # This uses a pattern scan to find all session keys
            cursor = 0
            expired_count = 0

            while True:
                cursor, keys = await redis_client.scan(
                    cursor=cursor,
                    match="session:*:metadata",
                    count=100
                )

                for key in keys:
                    try:
                        # Extract session_id from key (format: session:{id}:metadata)
                        session_id = key.split(":")[1]

                        # Get session metadata
                        session_data = await redis_client.hgetall(key)

                        if session_data and "expires_at" in session_data:
                            expires_at = datetime.fromisoformat(session_data["expires_at"])

                            # Check if expired
                            if expires_at < datetime.utcnow():
                                # Delete session from Redis
                                await redis_client.delete(f"session:{session_id}:metadata")
                                await redis_client.delete(f"session:{session_id}:messages")
                                expired_count += 1

                                logger.debug(
                                    "session_expired_and_deleted",
                                    session_id=session_id,
                                    expires_at=expires_at.isoformat()
                                )
                    except Exception as e:
                        logger.error("session_cleanup_error", key=key, error=str(e))

                if cursor == 0:
                    break

            if expired_count > 0:
                logger.info("cleanup_completed", expired_sessions=expired_count)

        except asyncio.CancelledError:
            logger.info("cleanup_task_cancelled")
            break
        except Exception as e:
            logger.error("cleanup_task_error", error=str(e))


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    global db, redis_client, redis_store, metrics, cleanup_task

    logger.info("starting_session_manager", port=config.service_port)

    # Initialize metrics
    metrics = create_metrics_collector(config.service_name)

    # Initialize database
    db = PostgresConfig(config.postgres_url)
    await db.connect()

    # Initialize Redis
    redis_client = await aioredis.from_url(
        config.redis_url,
        encoding="utf-8",
        decode_responses=True,
    )

    # Initialize Redis store
    redis_store = RedisSessionStore(redis_client)

    # Start background cleanup task
    cleanup_task = asyncio.create_task(cleanup_expired_sessions())
    logger.info("cleanup_task_started")

    yield

    # Cleanup
    logger.info("shutting_down_session_manager")

    # Cancel cleanup task
    if cleanup_task:
        cleanup_task.cancel()
        try:
            await cleanup_task
        except asyncio.CancelledError:
            pass

    await redis_client.close()
    await db.disconnect()


app = FastAPI(
    title="ChatbotAI Session Manager",
    description="Session lifecycle management with Redis and PostgreSQL",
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
# SESSION ENDPOINTS
# ===========================================


@app.post("/sessions", response_model=SessionResponse)
async def create_session(
    session_data: SessionCreate,
    db_session=Depends(get_db_session),
):
    """Create a new session."""
    session_id = session_data.session_id or generate_session_id()

    # Check if already exists
    existing = await redis_store.get_session(session_id)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Session already exists",
        )

    # Validate user_id - must be valid UUID format or None
    user_id = session_data.user_id
    if user_id:
        try:
            import uuid
            # Try to parse as UUID
            uuid.UUID(user_id)
        except (ValueError, AttributeError):
            # Invalid UUID format, set to None since it's optional
            logger.warning(
                "invalid_user_id_format",
                provided_value=user_id,
                session_id=session_id,
            )
            user_id = None

    # Create in Redis (hot storage)
    session = await redis_store.create_session(
        session_id=session_id,
        user_id=user_id,
        title=session_data.title,
        metadata=session_data.metadata,
    )

    # Persist to PostgreSQL (cold storage)
    postgres_store = PostgresSessionStore(db_session)
    await postgres_store.save_session(session)

    return SessionResponse(**session)


@app.get("/sessions/{session_id}", response_model=SessionResponse)
async def get_session(
    session_id: str,
    db_session=Depends(get_db_session),
):
    """Get a session by ID."""
    # Try Redis first
    session = await redis_store.get_session(session_id)

    if not session:
        # Fallback to PostgreSQL
        postgres_store = PostgresSessionStore(db_session)
        session = await postgres_store.get_session(session_id)

        if session:
            # Restore to Redis
            await redis_store.create_session(**session)

    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )

    return SessionResponse(**session)


@app.patch("/sessions/{session_id}", response_model=SessionResponse)
async def update_session(
    session_id: str,
    update_data: SessionUpdate,
    db_session=Depends(get_db_session),
):
    """Update a session."""
    # Update in Redis
    session = await redis_store.update_session(
        session_id=session_id,
        title=update_data.title,
        status=update_data.status.value if update_data.status else None,
        metadata=update_data.metadata,
    )

    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )

    # Persist to PostgreSQL
    postgres_store = PostgresSessionStore(db_session)
    await postgres_store.save_session(session)

    return SessionResponse(**session)


@app.patch("/sessions/{session_id}/title", response_model=SessionResponse)
async def update_session_title(
    session_id: str,
    title_data: TitleUpdateRequest,
    db_session=Depends(get_db_session),
):
    """Update session title."""
    session = await redis_store.update_session(
        session_id=session_id,
        title=title_data.title,
    )

    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )

    # Persist to PostgreSQL
    postgres_store = PostgresSessionStore(db_session)
    await postgres_store.save_session(session)

    return SessionResponse(**session)


@app.delete("/sessions/{session_id}")
async def delete_session(
    session_id: str,
    db_session=Depends(get_db_session),
):
    """Delete a session."""
    # Delete from Redis
    await redis_store.delete_session(session_id)

    # Delete from PostgreSQL
    postgres_store = PostgresSessionStore(db_session)
    await postgres_store.delete_session(session_id)

    return {"status": "ok", "message": f"Session {session_id} deleted"}


@app.get("/sessions", response_model=SessionListResponse)
async def list_sessions(
    user_id: Optional[str] = None,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db_session=Depends(get_db_session),
):
    """List sessions."""
    # Validate user_id - must be valid UUID format or None
    if user_id:
        try:
            import uuid
            uuid.UUID(user_id)
        except (ValueError, AttributeError):
            logger.warning("invalid_user_id_format_in_list", provided_value=user_id)
            user_id = None

    # Try Redis first
    sessions = await redis_store.list_sessions(
        user_id=user_id,
        limit=limit,
        offset=offset,
    )

    # If not enough in Redis, check PostgreSQL
    if len(sessions) < limit:
        postgres_store = PostgresSessionStore(db_session)
        pg_sessions = await postgres_store.list_sessions(
            user_id=user_id,
            limit=limit,
            offset=offset,
        )

        # Merge, avoiding duplicates
        session_ids = {s["session_id"] for s in sessions}
        for s in pg_sessions:
            if s["session_id"] not in session_ids:
                sessions.append(s)

    # Re-sort and limit
    sessions.sort(
        key=lambda s: s.get("last_activity_at", datetime.min),
        reverse=True
    )
    sessions = sessions[:limit]

    postgres_store = PostgresSessionStore(db_session)
    total = await postgres_store.count_sessions(user_id=user_id)

    return SessionListResponse(
        sessions=[SessionResponse(**s) for s in sessions],
        total=total,
        limit=limit,
        offset=offset,
    )


# ===========================================
# MESSAGE ENDPOINTS
# ===========================================


@app.post("/sessions/{session_id}/messages", response_model=MessageResponse)
async def add_message(
    session_id: str,
    message_data: MessageCreate,
    db_session=Depends(get_db_session),
):
    """Add a message to a session."""
    # Check session exists
    session = await redis_store.get_session(session_id)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )

    # Add to Redis
    message = await redis_store.add_message(
        session_id=session_id,
        role=message_data.role,
        content=message_data.content,
        metadata=message_data.metadata,
    )

    # Persist to PostgreSQL
    postgres_store = PostgresSessionStore(db_session)
    await postgres_store.save_message(message)

    # Update session in PostgreSQL
    updated_session = await redis_store.get_session(session_id)
    if updated_session:
        await postgres_store.save_session(updated_session)

    return MessageResponse(**message)


@app.get("/sessions/{session_id}/messages", response_model=MessagesResponse)
async def get_messages(
    session_id: str,
    limit: Optional[int] = Query(default=None, ge=1, le=100),
    db_session=Depends(get_db_session),
):
    """Get messages from a session."""
    # Try Redis first
    messages = await redis_store.get_messages(session_id, limit=limit)

    # If no messages in Redis, try PostgreSQL
    if not messages:
        postgres_store = PostgresSessionStore(db_session)
        messages = await postgres_store.get_messages(session_id, limit=limit)

    return MessagesResponse(
        session_id=session_id,
        messages=[MessageResponse(**m) for m in messages],
        total=len(messages),
    )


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
            await session.execute("SELECT 1")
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
