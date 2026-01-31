"""Utility modules."""

from .logging import setup_logging
from .id_generator import generate_session_id, generate_message_id, generate_document_id
from .http_client import ServiceClient
from .metrics import (
    MetricsCollector,
    DummyMetricsCollector,
    create_metrics_collector,
    track_latency,
    track_time,
    Timer,
)
from .retry import (
    CircuitBreaker,
    CircuitBreakerState,
    CircuitBreakerError,
    retry_with_backoff,
)
from .validation import (
    ValidationError,
    validate_env_vars,
    validate_config,
    validate_port,
    validate_url,
)

__all__ = [
    # Logging
    "setup_logging",
    # ID Generation
    "generate_session_id",
    "generate_message_id",
    "generate_document_id",
    # HTTP Client
    "ServiceClient",
    # Metrics
    "MetricsCollector",
    "DummyMetricsCollector",
    "create_metrics_collector",
    "track_latency",
    "track_time",
    "Timer",
    # Retry & Circuit Breaker
    "CircuitBreaker",
    "CircuitBreakerState",
    "CircuitBreakerError",
    "retry_with_backoff",
    # Validation
    "ValidationError",
    "validate_env_vars",
    "validate_config",
    "validate_port",
    "validate_url",
]
