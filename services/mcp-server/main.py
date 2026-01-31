"""MCP Server service main application."""

from contextlib import asynccontextmanager
from datetime import datetime
from typing import List
import time
from fastapi import FastAPI, HTTPException, status, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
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
    ToolRegistration,
    ToolInfo,
    ToolExecutionRequest,
    ToolExecutionResponse,
    CircuitBreakerStatus,
    LangChainToolDefinition,
    HealthCheckResponse,
)
from registry.tool_registry import ToolRegistry
from tools.executor import ToolExecutor
from tools.circuit_breaker import CircuitBreakerManager

# Setup logging
setup_logging(config.service_name, config.log_level, config.json_logs)
logger = structlog.get_logger()

# Global instances
db: PostgresConfig = None
tool_executor: ToolExecutor = None
metrics = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    global db, tool_executor, metrics

    logger.info("starting_mcp_server", port=config.service_port)

    # Initialize metrics
    metrics = create_metrics_collector(config.service_name)

    # Initialize database
    db = PostgresConfig(config.postgres_url)
    await db.connect()

    # Initialize tool executor (includes circuit breaker manager)
    tool_executor = ToolExecutor()

    # Auto-register tools from handlers
    await _auto_register_tools()

    yield

    # Cleanup
    logger.info("shutting_down_mcp_server")
    await tool_executor.close()
    await db.disconnect()


async def _auto_register_tools():
    """Auto-register tools from handlers into database."""
    async for session in db.get_session():
        registry = ToolRegistry(session)

        for tool_def in tool_executor.get_all_tool_definitions():
            await registry.register_tool(
                name=tool_def["name"],
                description=tool_def["description"],
                handler=tool_def["handler"],
                parameters=tool_def["parameters"],
            )

        logger.info("tools_auto_registered")
        break


app = FastAPI(
    title="ChatbotAI MCP Server",
    description="Tool registry and execution service with circuit breaker",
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
# TOOL ENDPOINTS
# ===========================================


@app.post("/tools", response_model=ToolInfo)
async def register_tool(
    tool_data: ToolRegistration,
    session=Depends(get_db_session),
):
    """Register a new tool."""
    registry = ToolRegistry(session)
    tool = await registry.register_tool(
        name=tool_data.name,
        description=tool_data.description,
        handler=tool_data.handler,
        parameters=tool_data.parameters,
    )
    return ToolInfo(**tool)


@app.get("/tools", response_model=List[ToolInfo])
async def list_tools(
    active_only: bool = True,
    session=Depends(get_db_session),
):
    """List all registered tools."""
    registry = ToolRegistry(session)
    tools = await registry.list_tools(active_only=active_only)
    return [ToolInfo(**tool) for tool in tools]


@app.get("/tools/{tool_id}", response_model=ToolInfo)
async def get_tool(
    tool_id: str,
    session=Depends(get_db_session),
):
    """Get a tool by ID."""
    registry = ToolRegistry(session)
    tool = await registry.get_tool_by_id(tool_id)

    if not tool:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Tool not found",
        )

    return ToolInfo(**tool)


@app.post("/execute", response_model=ToolExecutionResponse)
async def execute_tool(
    request: ToolExecutionRequest,
    session=Depends(get_db_session),
):
    """Execute a tool."""
    # Verify tool exists
    registry = ToolRegistry(session)
    tool = await registry.get_tool(request.tool_name)

    if not tool:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Tool not found: {request.tool_name}",
        )

    if not tool.get("is_active"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Tool is not active: {request.tool_name}",
        )

    # Execute
    result = await tool_executor.execute(
        tool_name=request.tool_name,
        parameters=request.parameters,
        timeout_seconds=request.timeout_seconds,
    )

    # Record execution
    await registry.record_execution(request.tool_name)

    return ToolExecutionResponse(**result)


@app.get("/tools/langchain", response_model=List[LangChainToolDefinition])
async def get_langchain_tools(
    session=Depends(get_db_session),
):
    """Get tools in LangChain format."""
    registry = ToolRegistry(session)
    tools = await registry.list_tools(active_only=True)

    return [
        LangChainToolDefinition(
            name=tool["name"],
            description=tool["description"],
            parameters=tool["parameters"],
        )
        for tool in tools
    ]


# ===========================================
# CIRCUIT BREAKER ENDPOINTS
# ===========================================


@app.get("/circuit-breakers", response_model=List[CircuitBreakerStatus])
async def get_circuit_breakers():
    """Get status of all circuit breakers."""
    if not tool_executor or not tool_executor.circuit_breaker_manager:
        return []

    breaker_statuses = tool_executor.circuit_breaker_manager.get_all_statuses()

    return [
        CircuitBreakerStatus(
            tool_name=status["tool_name"],
            state=status["state"],
            failure_count=status["failure_count"],
            last_failure=status.get("last_failure_time"),
            next_retry_time=status.get("next_retry_time"),
            success_count_in_half_open=status.get("success_count_in_half_open", 0),
        )
        for status in breaker_statuses
    ]


# ===========================================
# CIRCUIT BREAKER RESET
# ===========================================


@app.post("/circuit-breakers/{tool_name}/reset")
async def reset_circuit_breaker(tool_name: str):
    """Manually reset a circuit breaker."""
    if not tool_executor or not tool_executor.circuit_breaker_manager:
        raise HTTPException(status_code=503, detail="Circuit breaker manager not initialized")

    success = tool_executor.circuit_breaker_manager.reset_breaker(tool_name)

    if not success:
        raise HTTPException(status_code=404, detail=f"Circuit breaker not found for tool: {tool_name}")

    return {"message": f"Circuit breaker reset for {tool_name}", "tool_name": tool_name}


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

    # Check circuit breakers
    if tool_executor and tool_executor.circuit_breaker_manager:
        breaker_statuses = tool_executor.circuit_breaker_manager.get_all_statuses()
        open_breakers = [
            b["tool_name"] for b in breaker_statuses
            if b["state"] == "open"
        ]
        dependencies["circuit_breakers"] = {
            "total": len(breaker_statuses),
            "open": len(open_breakers),
            "open_names": open_breakers,
        }
    else:
        dependencies["circuit_breakers"] = {"status": "not_initialized"}

    overall_status = "healthy"
    if dependencies["postgres"].get("status") != "healthy":
        overall_status = "unhealthy"
    elif dependencies.get("circuit_breakers", {}).get("open", 0) > 0:
        overall_status = "degraded"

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
