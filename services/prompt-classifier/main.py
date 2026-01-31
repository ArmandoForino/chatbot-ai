"""Prompt Classifier service main application."""

from contextlib import asynccontextmanager
from datetime import datetime
import time
import sys

from fastapi import FastAPI, HTTPException, status, Request
from fastapi.middleware.cors import CORSMiddleware
import structlog
from prometheus_client import make_asgi_app

from shared.middleware.request_id import RequestIDMiddleware
from shared.middleware.error_handler import ErrorHandlerMiddleware
from shared.middleware.logging import LoggingMiddleware
from shared.utils.logging import setup_logging
from shared.utils.metrics import create_metrics_collector

from config import config
from models import (
    ClassifyRequest,
    ClassifyResponse,
    BatchClassifyRequest,
    BatchClassifyResponse,
    HealthCheckResponse,
    ServiceConfigResponse,
    ServiceConfigUpdate,
)
from classifier.prompt_classifier import PromptClassifier


class RuntimeConfig:
    """Runtime configuration that can be changed via API."""

    def __init__(self):
        self.default_model: str = config.default_classifier_model
        self.temperature: float = config.default_temperature
        self.max_tokens: int = config.default_max_tokens

    def update(self, default_model: str = None, temperature: float = None, max_tokens: int = None):
        if default_model is not None:
            self.default_model = default_model
        if temperature is not None:
            self.temperature = temperature
        if max_tokens is not None:
            self.max_tokens = max_tokens


# Runtime config instance
runtime_config = RuntimeConfig()

# Import LLMFactory and ModelConfigClient from chatbot-core
sys.path.insert(0, str(__file__).replace("prompt-classifier/main.py", "chatbot-core"))
from llm.factory import LLMFactory
from clients.model_config_client import ModelConfigClient

# Setup logging
setup_logging(config.service_name, config.log_level, config.json_logs)
logger = structlog.get_logger()

# Global instances
classifier: PromptClassifier = None
model_config_client: ModelConfigClient = None
metrics = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    global classifier, model_config_client, metrics

    logger.info("starting_prompt_classifier", port=config.service_port)

    # Initialize metrics
    metrics = create_metrics_collector(config.service_name)

    # Initialize model config client
    model_config_client = ModelConfigClient(
        config.model_config_url,
        config.model_config_internal_token
    )
    await model_config_client.connect()

    # Initialize classifier
    classifier = PromptClassifier(
        model_config_client=model_config_client,
        llm_factory=LLMFactory
    )
    await classifier.initialize(runtime_config.default_model)

    yield

    # Cleanup
    logger.info("shutting_down_prompt_classifier")
    await model_config_client.close()


app = FastAPI(
    title="ChatbotAI Prompt Classifier",
    description="Prompt reformulation and classification service for RAG optimization",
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


# ===========================================
# CLASSIFICATION ENDPOINTS
# ===========================================


@app.post("/classify", response_model=ClassifyResponse)
async def classify_prompt(request: ClassifyRequest):
    """
    Classify and reformulate a prompt for RAG optimization.

    The prompt is processed by an LLM to:
    - Extract key concepts and keywords
    - Reformulate for better semantic search
    - Classify the query type (informative, procedural, etc.)
    """
    try:
        result = await classifier.classify(
            prompt=request.prompt,
            model_name=request.model_name or runtime_config.default_model,
            include_classification=request.include_classification,
            language=request.language,
            context=request.context,
            temperature=runtime_config.temperature,
            max_tokens=runtime_config.max_tokens,
        )

        return ClassifyResponse(
            original_prompt=result["original_prompt"],
            reformulated_prompt=result["reformulated_prompt"],
            keywords=result.get("keywords", []),
            query_type=result.get("query_type"),
            confidence=result.get("confidence"),
            model_name=result.get("model_name"),
            processing_time_ms=result["processing_time_ms"],
        )

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error("classify_error", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Classification failed: {str(e)}"
        )


@app.post("/classify/batch", response_model=BatchClassifyResponse)
async def classify_batch(request: BatchClassifyRequest):
    """Classify multiple prompts in batch."""
    results = []
    successful = 0
    failed = 0

    for prompt in request.prompts:
        try:
            result = await classifier.classify(
                prompt=prompt,
                model_name=request.model_name or runtime_config.default_model,
                include_classification=request.include_classification,
                temperature=runtime_config.temperature,
                max_tokens=runtime_config.max_tokens,
            )
            results.append(ClassifyResponse(
                original_prompt=result["original_prompt"],
                reformulated_prompt=result["reformulated_prompt"],
                keywords=result.get("keywords", []),
                query_type=result.get("query_type"),
                confidence=result.get("confidence"),
                model_name=result.get("model_name"),
                processing_time_ms=result["processing_time_ms"],
            ))
            successful += 1
        except Exception as e:
            logger.error("batch_classify_item_failed", prompt=prompt[:50], error=str(e))
            failed += 1

    return BatchClassifyResponse(
        results=results,
        total=len(request.prompts),
        successful=successful,
        failed=failed,
    )


# ===========================================
# CONFIGURATION ENDPOINTS
# ===========================================


@app.get("/config", response_model=ServiceConfigResponse)
async def get_config():
    """
    Get current service configuration.

    Returns the current default model, temperature, max_tokens,
    and list of available models from model-config service.
    """
    # Get available models from model-config
    available_models = []
    try:
        configs = await model_config_client.list_active_configs()
        available_models = [c.get("name") for c in configs if c.get("name")]
    except Exception as e:
        logger.warning("failed_to_list_models", error=str(e))

    return ServiceConfigResponse(
        default_model=runtime_config.default_model,
        temperature=runtime_config.temperature,
        max_tokens=runtime_config.max_tokens,
        available_models=available_models,
    )


@app.patch("/config", response_model=ServiceConfigResponse)
async def update_config(update: ServiceConfigUpdate):
    """
    Update service configuration.

    Allows changing the default model, temperature, and max_tokens at runtime.
    Changes take effect immediately for subsequent requests.
    """
    # Validate model exists if provided
    if update.default_model:
        model_config = await model_config_client.get_model_config(update.default_model)
        if not model_config:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Model '{update.default_model}' not found in model-config service"
            )
        # Update classifier's default model
        await classifier.initialize(update.default_model)

    # Update runtime config
    runtime_config.update(
        default_model=update.default_model,
        temperature=update.temperature,
        max_tokens=update.max_tokens,
    )

    logger.info(
        "config_updated",
        default_model=runtime_config.default_model,
        temperature=runtime_config.temperature,
        max_tokens=runtime_config.max_tokens,
    )

    # Return updated config
    available_models = []
    try:
        configs = await model_config_client.list_active_configs()
        available_models = [c.get("name") for c in configs if c.get("name")]
    except Exception:
        pass

    return ServiceConfigResponse(
        default_model=runtime_config.default_model,
        temperature=runtime_config.temperature,
        max_tokens=runtime_config.max_tokens,
        available_models=available_models,
    )


# ===========================================
# HEALTH CHECK
# ===========================================


@app.get("/health", response_model=HealthCheckResponse)
async def health_check():
    """Health check endpoint."""
    dependencies = {}

    # Check model-config service
    try:
        is_healthy = await model_config_client.health_check()
        if is_healthy:
            dependencies["model_config"] = {"status": "healthy"}
        else:
            dependencies["model_config"] = {"status": "unhealthy"}
    except Exception as e:
        dependencies["model_config"] = {"status": "unhealthy", "error": str(e)}

    # Check if classifier has model loaded
    if classifier._default_model_config:
        dependencies["classifier_model"] = {
            "status": "healthy",
            "model": classifier._default_model_config.get("name")
        }
    else:
        dependencies["classifier_model"] = {
            "status": "degraded",
            "message": "No default model loaded"
        }

    overall_status = "healthy"
    for dep in dependencies.values():
        if dep.get("status") == "unhealthy":
            overall_status = "unhealthy"
            break
        elif dep.get("status") == "degraded":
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
