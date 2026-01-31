"""
Utility per metriche e monitoring con Prometheus
"""
import time
from typing import Any, Callable, Dict, Optional
from functools import wraps
from contextlib import contextmanager
import asyncio
import structlog

try:
    from prometheus_client import Counter, Histogram, Gauge, CollectorRegistry
    PROMETHEUS_AVAILABLE = True
except ImportError:
    PROMETHEUS_AVAILABLE = False

logger = structlog.get_logger()


class DummyMetricsCollector:
    """
    Collector dummy che non fa nulla - usato quando Prometheus non è disponibile
    """

    def __init__(self, service_name: str, registry: Optional[Any] = None):
        self.service_name = service_name
        logger.info("metrics_disabled", reason="Prometheus not available or disabled")

    def record_request(self, *args, **kwargs) -> None:
        pass

    def record_error(self, *args, **kwargs) -> None:
        pass

    def record_llm_call(self, *args, **kwargs) -> None:
        pass

    def record_tool_call(self, *args, **kwargs) -> None:
        pass

    def increment_active_sessions(self) -> None:
        pass

    def decrement_active_sessions(self) -> None:
        pass

    def record_cache_hit(self, *args, **kwargs) -> None:
        pass

    def record_cache_miss(self, *args, **kwargs) -> None:
        pass

    def record_cache_access(self, cache_type: str, hit: bool) -> None:
        pass

    @contextmanager
    def track_operation(self, *args, **kwargs):
        yield


class MetricsCollector:
    """
    Collector centralizzato per metriche Prometheus
    """

    def __init__(self, service_name: str, registry: Optional['CollectorRegistry'] = None):
        """
        Args:
            service_name: Nome del servizio (usato come label)
            registry: Registry Prometheus (None = default registry)
        """
        self.service_name = service_name
        self.registry = registry

        # Normalize service name for Prometheus (replace - with _)
        metric_prefix = service_name.replace("-", "_")

        # Request metrics (RED pattern: Rate, Errors, Duration)
        self.request_count = Counter(
            f"{metric_prefix}_requests_total",
            "Total number of requests",
            ["method", "endpoint", "status"],
            registry=registry
        )

        self.request_duration = Histogram(
            f"{metric_prefix}_request_duration_seconds",
            "Request duration in seconds",
            ["method", "endpoint"],
            registry=registry
        )

        self.request_errors = Counter(
            f"{metric_prefix}_request_errors_total",
            "Total number of request errors",
            ["method", "endpoint", "error_type"],
            registry=registry
        )

        # LLM specific metrics
        self.llm_requests = Counter(
            f"{metric_prefix}_llm_requests_total",
            "Total LLM requests",
            ["model"],
            registry=registry
        )

        self.llm_tokens = Counter(
            f"{metric_prefix}_llm_tokens_total",
            "Total tokens used",
            ["model", "token_type"],  # token_type: prompt, completion
            registry=registry
        )

        self.llm_latency = Histogram(
            f"{metric_prefix}_llm_latency_seconds",
            "LLM response latency",
            ["model"],
            registry=registry
        )

        # Tool call metrics
        self.tool_calls = Counter(
            f"{metric_prefix}_tool_calls_total",
            "Total tool calls",
            ["tool_name", "status"],
            registry=registry
        )

        self.tool_latency = Histogram(
            f"{metric_prefix}_tool_latency_seconds",
            "Tool execution latency",
            ["tool_name"],
            registry=registry
        )

        # Session metrics
        self.active_sessions = Gauge(
            f"{metric_prefix}_active_sessions",
            "Number of active sessions",
            registry=registry
        )

        # Cache metrics
        self.cache_hits = Counter(
            f"{metric_prefix}_cache_hits_total",
            "Total cache hits",
            ["cache_type"],
            registry=registry
        )

        self.cache_misses = Counter(
            f"{metric_prefix}_cache_misses_total",
            "Total cache misses",
            ["cache_type"],
            registry=registry
        )

    def record_request(
        self,
        method: str,
        endpoint: str,
        status: int,
        duration: float
    ) -> None:
        """Registra una richiesta HTTP"""
        self.request_count.labels(
            method=method,
            endpoint=endpoint,
            status=status
        ).inc()

        self.request_duration.labels(
            method=method,
            endpoint=endpoint
        ).observe(duration)

    def record_error(
        self,
        method: str,
        endpoint: str,
        error_type: str
    ) -> None:
        """Registra un errore"""
        self.request_errors.labels(
            method=method,
            endpoint=endpoint,
            error_type=error_type
        ).inc()

    def record_llm_call(
        self,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
        latency: float
    ) -> None:
        """Registra una chiamata LLM"""
        self.llm_requests.labels(model=model).inc()

        self.llm_tokens.labels(
            model=model,
            token_type="prompt"
        ).inc(prompt_tokens)

        self.llm_tokens.labels(
            model=model,
            token_type="completion"
        ).inc(completion_tokens)

        self.llm_latency.labels(model=model).observe(latency)

    def record_tool_call(
        self,
        tool_name: str,
        status: str,
        latency: float
    ) -> None:
        """Registra una chiamata tool"""
        self.tool_calls.labels(
            tool_name=tool_name,
            status=status
        ).inc()

        self.tool_latency.labels(tool_name=tool_name).observe(latency)

    def increment_active_sessions(self) -> None:
        """Incrementa il gauge delle sessioni attive"""
        self.active_sessions.inc()

    def decrement_active_sessions(self) -> None:
        """Decrementa il gauge delle sessioni attive"""
        self.active_sessions.dec()

    def record_cache_access(self, cache_type: str, hit: bool) -> None:
        """Registra un accesso alla cache"""
        if hit:
            self.cache_hits.labels(cache_type=cache_type).inc()
        else:
            self.cache_misses.labels(cache_type=cache_type).inc()

    @contextmanager
    def track_operation(self, operation_name: str, labels: Optional[Dict[str, str]] = None):
        """
        Context manager per tracciare durata di un'operazione

        Example:
            with metrics.track_operation("database_query", {"table": "users"}):
                # esegui query
                pass
        """
        start_time = time.time()
        try:
            yield
        finally:
            duration = time.time() - start_time
            logger.info(
                f"{operation_name}_completed",
                duration_seconds=duration,
                **(labels or {})
            )


def track_latency(metric_name: str, labels: Optional[Dict[str, str]] = None):
    """
    Decorator per tracciare latenza di una funzione

    Args:
        metric_name: Nome della metrica per logging
        labels: Label aggiuntive per la metrica

    Example:
        @track_latency("process_message")
        async def process_message(msg: str):
            # processing logic
            pass
    """

    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
            start_time = time.time()
            try:
                result = await func(*args, **kwargs)
                duration = time.time() - start_time
                logger.info(
                    f"{metric_name}_latency",
                    duration_seconds=duration,
                    **(labels or {})
                )
                return result
            except Exception as e:
                duration = time.time() - start_time
                logger.error(
                    f"{metric_name}_error",
                    duration_seconds=duration,
                    error=str(e),
                    **(labels or {})
                )
                raise

        @wraps(func)
        def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
            start_time = time.time()
            try:
                result = func(*args, **kwargs)
                duration = time.time() - start_time
                logger.info(
                    f"{metric_name}_latency",
                    duration_seconds=duration,
                    **(labels or {})
                )
                return result
            except Exception as e:
                duration = time.time() - start_time
                logger.error(
                    f"{metric_name}_error",
                    duration_seconds=duration,
                    error=str(e),
                    **(labels or {})
                )
                raise

        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        return sync_wrapper

    return decorator


def create_metrics_collector(service_name: str, registry: Optional[Any] = None, enabled: bool = True):
    """
    Factory function per creare un MetricsCollector con fallback graceful

    Args:
        service_name: Nome del servizio
        registry: Registry Prometheus (opzionale)
        enabled: Se False, ritorna sempre DummyMetricsCollector

    Returns:
        MetricsCollector o DummyMetricsCollector
    """
    if not enabled or not PROMETHEUS_AVAILABLE:
        return DummyMetricsCollector(service_name, registry)

    try:
        return MetricsCollector(service_name, registry)
    except Exception as e:
        logger.warning("metrics_collector_creation_failed", error=str(e),
                      fallback="using_dummy_collector")
        return DummyMetricsCollector(service_name, registry)


# BACKWARD COMPATIBILITY - Keep existing functions from langchain version
def track_time(operation_name: str):
    """Decorator to track execution time of async functions (backward compatibility)."""
    return track_latency(operation_name)


class Timer:
    """Context manager for timing operations (backward compatibility)."""

    def __init__(self, operation_name: str):
        self.operation_name = operation_name
        self.start_time = None
        self.duration_ms = None

    def __enter__(self):
        self.start_time = time.time()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.duration_ms = (time.time() - self.start_time) * 1000
        if exc_type is None:
            logger.info(
                "operation_completed",
                operation=self.operation_name,
                duration_ms=round(self.duration_ms, 2),
            )
        else:
            logger.error(
                "operation_failed",
                operation=self.operation_name,
                duration_ms=round(self.duration_ms, 2),
                error=str(exc_val),
            )
        return False
