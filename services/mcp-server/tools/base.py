"""Base for tools with circuit breaker."""

from abc import ABC, abstractmethod
from typing import Any, Dict, List
from datetime import datetime
from enum import Enum
from functools import wraps
import structlog

from config import config

logger = structlog.get_logger()


class CircuitState(str, Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreaker:
    """Circuit breaker for fault tolerance."""

    def __init__(
        self,
        failure_threshold: int = None,
        recovery_timeout: int = None,
        success_threshold: int = None,
    ):
        self.failure_threshold = failure_threshold or config.circuit_breaker_failure_threshold
        self.recovery_timeout = recovery_timeout or config.circuit_breaker_recovery_timeout
        self.success_threshold = success_threshold or config.circuit_breaker_success_threshold

        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.success_count = 0
        self.last_failure_time: datetime | None = None

    def can_execute(self) -> tuple[bool, str | None]:
        """Check if execution is allowed."""
        if self.state == CircuitState.CLOSED:
            return True, None

        if self.state == CircuitState.OPEN:
            if self.last_failure_time:
                elapsed = (datetime.utcnow() - self.last_failure_time).total_seconds()
                if elapsed >= self.recovery_timeout:
                    self.state = CircuitState.HALF_OPEN
                    logger.info("circuit_breaker_half_open")
                    return True, None
            return False, "Circuit is OPEN"

        # HALF_OPEN state
        return True, None

    def record_success(self):
        """Record a successful execution."""
        if self.state == CircuitState.HALF_OPEN:
            self.success_count += 1
            if self.success_count >= self.success_threshold:
                self.state = CircuitState.CLOSED
                self.failure_count = 0
                self.success_count = 0
                logger.info("circuit_breaker_closed")
        else:
            self.failure_count = 0

    def record_failure(self):
        """Record a failed execution."""
        self.last_failure_time = datetime.utcnow()
        self.failure_count += 1

        if self.failure_count >= self.failure_threshold:
            self.state = CircuitState.OPEN
            self.success_count = 0
            logger.warning("circuit_breaker_opened", failure_count=self.failure_count)

    def get_status(self) -> Dict[str, Any]:
        """Get circuit breaker status."""
        return {
            "state": self.state.value,
            "failure_count": self.failure_count,
            "success_count": self.success_count,
            "last_failure": self.last_failure_time.isoformat() if self.last_failure_time else None,
        }

    def reset(self):
        """Reset circuit breaker to initial state."""
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.success_count = 0
        self.last_failure_time = None
        logger.info("circuit_breaker_reset")


class BaseHandler(ABC):
    """Base class for tool handlers."""

    @abstractmethod
    def get_tool_definitions(self) -> List[Dict[str, Any]]:
        """Return tool definitions for auto-registration."""
        pass

    @abstractmethod
    async def execute_tool(self, tool_name: str, parameters: Dict[str, Any]) -> str:
        """Execute the tool."""
        pass


# Global circuit breakers
_circuit_breakers: Dict[str, CircuitBreaker] = {}


def get_circuit_breaker(tool_name: str) -> CircuitBreaker:
    """Get or create circuit breaker for a tool."""
    if tool_name not in _circuit_breakers:
        _circuit_breakers[tool_name] = CircuitBreaker()
    return _circuit_breakers[tool_name]


def get_all_circuit_breakers() -> Dict[str, CircuitBreaker]:
    """Get all circuit breakers."""
    return _circuit_breakers


def with_circuit_breaker(func):
    """Decorator to add circuit breaker to tool execution."""

    @wraps(func)
    async def wrapper(*args, **kwargs):
        tool_name = kwargs.get("tool_name") or func.__name__
        breaker = get_circuit_breaker(tool_name)

        can_exec, reason = breaker.can_execute()
        if not can_exec:
            logger.warning("circuit_breaker_blocked", tool=tool_name, reason=reason)
            return f"Tool temporarily unavailable: {reason}"

        try:
            result = await func(*args, **kwargs)
            breaker.record_success()
            return result
        except Exception as e:
            breaker.record_failure()
            logger.error("tool_execution_failed", tool=tool_name, error=str(e))
            raise

    return wrapper
