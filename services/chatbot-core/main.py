"""Chatbot Core service main application."""

from contextlib import asynccontextmanager
from datetime import datetime
from typing import Optional
import time
from fastapi import FastAPI, HTTPException, status, Request
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
import structlog
import json
from prometheus_client import make_asgi_app

from shared.middleware.request_id import RequestIDMiddleware
from shared.middleware.error_handler import ErrorHandlerMiddleware
from shared.middleware.logging import LoggingMiddleware
from shared.utils.logging import setup_logging
from shared.utils.metrics import create_metrics_collector

from config import config
from models import ChatRequest, ChatResponse, ConversationHistory, HealthCheckResponse
from orchestration.orchestrator import ConversationOrchestrator

# Setup logging
setup_logging(config.service_name, config.log_level, config.json_logs)
logger = structlog.get_logger()

# Global orchestrator
orchestrator: ConversationOrchestrator = None
metrics = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    global orchestrator, metrics

    logger.info("starting_chatbot_core_service", port=config.service_port)

    # Initialize metrics
    metrics = create_metrics_collector(config.service_name)

    # Initialize orchestrator
    orchestrator = ConversationOrchestrator()
    await orchestrator.connect()

    yield

    # Cleanup
    logger.info("shutting_down_chatbot_core_service")
    await orchestrator.close()


app = FastAPI(
    title="ChatbotAI Core",
    description="LangGraph-based conversational AI service",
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


def get_user_info(request: Request) -> dict:
    """Extract user info from request headers (set by gateway)."""
    return {
        "user_id": request.headers.get("X-User-ID"),
        "username": request.headers.get("X-Username"),
        "role": request.headers.get("X-User-Role"),
    }


# ===========================================
# CHAT ENDPOINTS
# ===========================================


@app.post("/chat", response_model=ChatResponse)
async def chat(
    chat_request: ChatRequest,
    request: Request,
):
    """Process a chat message (non-streaming)."""
    user_info = get_user_info(request)

    try:
        result = await orchestrator.process_message(
            user_message=chat_request.message,
            session_id=chat_request.session_id,
            user_id=user_info.get("user_id") or chat_request.user_id,
            enable_rag=chat_request.enable_rag,
            enable_tools=chat_request.enable_tools,
            require_rag_match=chat_request.require_rag_match,
            require_mcp_usage=chat_request.require_mcp_usage,
            strict_mode=chat_request.strict_mode,
            rag_relevance_threshold=chat_request.rag_relevance_threshold,
            template_id=chat_request.template_id,
            context=chat_request.context,
            temperature=chat_request.temperature,
            max_tokens=chat_request.max_tokens,
            model_name=chat_request.model_name,
            enable_classification=chat_request.enable_classification,
        )
        return ChatResponse(**result)
    except HTTPException:
        # Re-raise HTTPException from strict mode checks
        raise
    except Exception as e:
        logger.error("chat_error", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Chat processing failed: {str(e)}",
        )


@app.post("/chat/stream")
async def chat_stream(
    chat_request: ChatRequest,
    request: Request,
):
    """Process a chat message with streaming response (SSE)."""
    user_info = get_user_info(request)

    async def event_generator():
        try:
            async for event in orchestrator.stream_message(
                user_message=chat_request.message,
                session_id=chat_request.session_id,
                user_id=user_info.get("user_id") or chat_request.user_id,
                enable_rag=chat_request.enable_rag,
                enable_tools=chat_request.enable_tools,
            ):
                yield f"data: {json.dumps(event)}\n\n"
        except Exception as e:
            logger.error("stream_error", error=str(e))
            yield f"data: {json.dumps({'type': 'error', 'error': str(e)})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/conversations/{session_id}", response_model=ConversationHistory)
async def get_conversation(session_id: str):
    """Get conversation history for a session."""
    try:
        result = await orchestrator.get_conversation_history(session_id)
        return ConversationHistory(**result)
    except Exception as e:
        logger.error("get_conversation_error", session_id=session_id, error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get conversation: {str(e)}",
        )


# ===========================================
# HEALTH CHECK
# ===========================================


@app.get("/health", response_model=HealthCheckResponse)
async def health_check():
    """Health check endpoint."""
    dependencies = {}

    # Check service connections
    try:
        await orchestrator.session_client.health_check()
        dependencies["session_manager"] = {"status": "healthy"}
    except Exception as e:
        dependencies["session_manager"] = {"status": "unhealthy", "error": str(e)}

    try:
        await orchestrator.prompt_client.health_check()
        dependencies["prompt_builder"] = {"status": "healthy"}
    except Exception as e:
        dependencies["prompt_builder"] = {"status": "unhealthy", "error": str(e)}

    try:
        await orchestrator.knowledge_client.health_check()
        dependencies["knowledge_base"] = {"status": "healthy"}
    except Exception as e:
        dependencies["knowledge_base"] = {"status": "unhealthy", "error": str(e)}

    try:
        await orchestrator.mcp_client.health_check()
        dependencies["mcp_server"] = {"status": "healthy"}
    except Exception as e:
        dependencies["mcp_server"] = {"status": "unhealthy", "error": str(e)}

    try:
        await orchestrator.model_config_client.health_check()
        dependencies["model_config"] = {"status": "healthy"}
    except Exception as e:
        dependencies["model_config"] = {"status": "unhealthy", "error": str(e)}

    try:
        await orchestrator.classifier_client.health_check()
        dependencies["prompt_classifier"] = {"status": "healthy"}
    except Exception as e:
        dependencies["prompt_classifier"] = {"status": "unhealthy", "error": str(e)}

    overall_status = "healthy"
    for dep in dependencies.values():
        if dep.get("status") != "healthy":
            overall_status = "degraded"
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
