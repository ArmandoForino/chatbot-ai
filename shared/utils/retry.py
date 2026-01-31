"""
Retry logic e Circuit Breaker pattern
"""
import asyncio
import time
from typing import Any, Callable, Optional, Type, TypeVar
from functools import wraps
from datetime import datetime, timedelta
from enum import Enum
import structlog

logger = structlog.get_logger()

T = TypeVar("T")


class CircuitBreakerState(str, Enum):
    """Stati del circuit breaker"""
    CLOSED = "closed"  # Traffico normale
    OPEN = "open"  # Blocca tutte le richieste
    HALF_OPEN = "half_open"  # Prova gradualmente a recuperare


class CircuitBreakerError(Exception):
    """Eccezione sollevata quando il circuit breaker è aperto"""
    pass


class CircuitBreaker:
    """
    Implementazione del Circuit Breaker pattern

    Previene chiamate ripetute a servizi che stanno fallendo,
    dando loro tempo di recuperare.
    """

    def __init__(
        self,
        name: str,
        failure_threshold: int = 5,
        recovery_timeout: int = 60,
        expected_exception: Type[Exception] = Exception
    ):
        """
        Args:
            name: Nome del circuit breaker (per logging)
            failure_threshold: Numero di fallimenti prima di aprire il circuito
            recovery_timeout: Secondi prima di tentare recovery (half-open)
            expected_exception: Tipo di eccezione che conta come fallimento
        """
        self.name = name
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.expected_exception = expected_exception

        self.failure_count = 0
        self.last_failure_time: Optional[datetime] = None
        self.state = CircuitBreakerState.CLOSED

    def call(self, func: Callable[..., T], *args: Any, **kwargs: Any) -> T:
        """
        Esegue una funzione attraverso il circuit breaker

        Args:
            func: Funzione da eseguire
            *args: Argomenti posizionali
            **kwargs: Argomenti keyword

        Returns:
            Risultato della funzione

        Raises:
            CircuitBreakerError: Se il circuito è aperto
        """
        if self.state == CircuitBreakerState.OPEN:
            if self._should_attempt_reset():
                self.state = CircuitBreakerState.HALF_OPEN
                logger.info(
                    "circuit_breaker_half_open",
                    name=self.name,
                    state=self.state
                )
            else:
                logger.warning(
                    "circuit_breaker_blocked",
                    name=self.name,
                    failure_count=self.failure_count
                )
                raise CircuitBreakerError(
                    f"Circuit breaker '{self.name}' is OPEN. "
                    f"Service unavailable."
                )

        try:
            result = func(*args, **kwargs)
            self._on_success()
            return result
        except self.expected_exception as e:
            self._on_failure()
            raise e

    async def call_async(
        self,
        func: Callable[..., Any],
        *args: Any,
        **kwargs: Any
    ) -> Any:
        """Versione async di call()"""
        if self.state == CircuitBreakerState.OPEN:
            if self._should_attempt_reset():
                self.state = CircuitBreakerState.HALF_OPEN
                logger.info(
                    "circuit_breaker_half_open",
                    name=self.name,
                    state=self.state
                )
            else:
                logger.warning(
                    "circuit_breaker_blocked",
                    name=self.name,
                    failure_count=self.failure_count
                )
                raise CircuitBreakerError(
                    f"Circuit breaker '{self.name}' is OPEN. "
                    f"Service unavailable."
                )

        try:
            result = await func(*args, **kwargs)
            self._on_success()
            return result
        except self.expected_exception as e:
            self._on_failure()
            raise e

    def _should_attempt_reset(self) -> bool:
        """Verifica se è il momento di tentare il reset"""
        if self.last_failure_time is None:
            return True
        return datetime.utcnow() >= self.last_failure_time + timedelta(
            seconds=self.recovery_timeout
        )

    def _on_success(self) -> None:
        """Callback su chiamata riuscita"""
        if self.state == CircuitBreakerState.HALF_OPEN:
            logger.info(
                "circuit_breaker_closed",
                name=self.name,
                previous_failures=self.failure_count
            )
        self.failure_count = 0
        self.state = CircuitBreakerState.CLOSED

    def _on_failure(self) -> None:
        """Callback su chiamata fallita"""
        self.failure_count += 1
        self.last_failure_time = datetime.utcnow()

        if self.failure_count >= self.failure_threshold:
            self.state = CircuitBreakerState.OPEN
            logger.error(
                "circuit_breaker_opened",
                name=self.name,
                failure_count=self.failure_count,
                recovery_timeout=self.recovery_timeout
            )

    def reset(self) -> None:
        """Reset manuale del circuit breaker"""
        self.failure_count = 0
        self.last_failure_time = None
        self.state = CircuitBreakerState.CLOSED
        logger.info("circuit_breaker_reset", name=self.name)


def retry_with_backoff(
    max_retries: int = 3,
    initial_delay: float = 1.0,
    max_delay: float = 60.0,
    exponential_base: float = 2.0,
    exceptions: tuple = (Exception,)
):
    """
    Decorator per retry con exponential backoff

    Args:
        max_retries: Numero massimo di tentativi
        initial_delay: Delay iniziale in secondi
        max_delay: Delay massimo in secondi
        exponential_base: Base per calcolo esponenziale
        exceptions: Tuple di eccezioni da catturare

    Example:
        @retry_with_backoff(max_retries=3, initial_delay=1.0)
        async def unreliable_function():
            # codice che può fallire
            pass
    """

    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
            delay = initial_delay
            last_exception = None

            for attempt in range(max_retries + 1):
                try:
                    return await func(*args, **kwargs)
                except exceptions as e:
                    last_exception = e
                    if attempt == max_retries:
                        logger.error(
                            "retry_exhausted",
                            function=func.__name__,
                            attempts=attempt + 1,
                            error=str(e)
                        )
                        raise

                    logger.warning(
                        "retry_attempt",
                        function=func.__name__,
                        attempt=attempt + 1,
                        max_retries=max_retries,
                        delay=delay,
                        error=str(e)
                    )

                    await asyncio.sleep(delay)
                    delay = min(delay * exponential_base, max_delay)

            raise last_exception

        @wraps(func)
        def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
            delay = initial_delay
            last_exception = None

            for attempt in range(max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as e:
                    last_exception = e
                    if attempt == max_retries:
                        logger.error(
                            "retry_exhausted",
                            function=func.__name__,
                            attempts=attempt + 1,
                            error=str(e)
                        )
                        raise

                    logger.warning(
                        "retry_attempt",
                        function=func.__name__,
                        attempt=attempt + 1,
                        max_retries=max_retries,
                        delay=delay,
                        error=str(e)
                    )

                    time.sleep(delay)
                    delay = min(delay * exponential_base, max_delay)

            raise last_exception

        # Ritorna wrapper appropriato in base al tipo di funzione
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        return sync_wrapper

    return decorator
