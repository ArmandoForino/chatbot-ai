"""Circuit Breaker Manager for robust tool execution."""

from datetime import datetime, timedelta
from typing import Dict, Optional, Any
from enum import Enum
import structlog

logger = structlog.get_logger()


class CircuitState(str, Enum):
    """Circuit breaker states."""

    CLOSED = "closed"  # Normal operation
    OPEN = "open"  # Circuit is open, requests fail fast
    HALF_OPEN = "half_open"  # Testing if service recovered


class ToolCircuitBreaker:
    """Circuit breaker per-tool to prevent cascading failures."""

    def __init__(
        self,
        tool_name: str,
        failure_threshold: int = 5,
        recovery_timeout: int = 60,
        success_threshold: int = 2,
    ):
        """
        Initialize circuit breaker.

        Args:
            tool_name: Tool name
            failure_threshold: Failures before opening circuit
            recovery_timeout: Seconds before attempting recovery
            success_threshold: Successes needed in half-open to close
        """
        self.tool_name = tool_name
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.success_threshold = success_threshold

        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.success_count_in_half_open = 0
        self.last_failure_time: Optional[datetime] = None
        self.opened_at: Optional[datetime] = None

    def can_execute(self) -> tuple[bool, Optional[str]]:
        """
        Check if tool execution is allowed.

        Returns:
            Tuple of (can_execute, reason_if_not)
        """
        if self.state == CircuitState.CLOSED:
            return True, None

        if self.state == CircuitState.OPEN:
            # Check if recovery timeout elapsed
            if self.opened_at:
                elapsed = (datetime.utcnow() - self.opened_at).total_seconds()
                if elapsed >= self.recovery_timeout:
                    # Transition to half-open
                    self._transition_to_half_open()
                    return True, None

            return False, f"Circuit is OPEN (failures: {self.failure_count})"

        if self.state == CircuitState.HALF_OPEN:
            # Allow execution in half-open to test recovery
            return True, None

        return False, "Unknown circuit state"

    def record_success(self) -> None:
        """Record successful execution."""
        if self.state == CircuitState.CLOSED:
            # Reset failure count on success
            if self.failure_count > 0:
                logger.info(
                    "circuit_breaker_failures_reset",
                    tool_name=self.tool_name,
                    previous_failures=self.failure_count,
                )
                self.failure_count = 0
                self.last_failure_time = None

        elif self.state == CircuitState.HALF_OPEN:
            self.success_count_in_half_open += 1
            logger.info(
                "circuit_breaker_half_open_success",
                tool_name=self.tool_name,
                successes=self.success_count_in_half_open,
                threshold=self.success_threshold,
            )

            # Close circuit if enough successes
            if self.success_count_in_half_open >= self.success_threshold:
                self._close_circuit()

    def record_failure(self) -> None:
        """Record failed execution."""
        self.last_failure_time = datetime.utcnow()

        if self.state == CircuitState.CLOSED:
            self.failure_count += 1
            logger.warning(
                "circuit_breaker_failure",
                tool_name=self.tool_name,
                failure_count=self.failure_count,
                threshold=self.failure_threshold,
            )

            # Open circuit if threshold reached
            if self.failure_count >= self.failure_threshold:
                self._open_circuit()

        elif self.state == CircuitState.HALF_OPEN:
            # Failure in half-open reopens circuit
            logger.warning(
                "circuit_breaker_half_open_failure",
                tool_name=self.tool_name,
            )
            self._open_circuit()

    def _open_circuit(self) -> None:
        """Open the circuit."""
        self.state = CircuitState.OPEN
        self.opened_at = datetime.utcnow()
        self.success_count_in_half_open = 0

        logger.error(
            "circuit_breaker_opened",
            tool_name=self.tool_name,
            failure_count=self.failure_count,
            recovery_timeout=self.recovery_timeout,
        )

    def _transition_to_half_open(self) -> None:
        """Transition to half-open state."""
        self.state = CircuitState.HALF_OPEN
        self.success_count_in_half_open = 0

        logger.info(
            "circuit_breaker_half_open",
            tool_name=self.tool_name,
        )

    def _close_circuit(self) -> None:
        """Close the circuit."""
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.success_count_in_half_open = 0
        self.opened_at = None
        self.last_failure_time = None

        logger.info(
            "circuit_breaker_closed",
            tool_name=self.tool_name,
        )

    def get_status(self) -> Dict[str, Any]:
        """
        Get circuit breaker status.

        Returns:
            Status dictionary
        """
        next_retry_time = None
        if self.state == CircuitState.OPEN and self.opened_at:
            next_retry_time = self.opened_at + timedelta(seconds=self.recovery_timeout)

        return {
            "tool_name": self.tool_name,
            "state": self.state,
            "failure_count": self.failure_count,
            "last_failure_time": self.last_failure_time,
            "next_retry_time": next_retry_time,
            "success_count_in_half_open": self.success_count_in_half_open,
        }

    def reset(self) -> None:
        """Manually reset circuit breaker."""
        logger.info("circuit_breaker_manual_reset", tool_name=self.tool_name)
        self._close_circuit()


class CircuitBreakerManager:
    """Manages circuit breakers for all tools."""

    def __init__(
        self,
        failure_threshold: int = 5,
        recovery_timeout: int = 60,
        success_threshold: int = 2,
    ):
        """
        Initialize manager.

        Args:
            failure_threshold: Failures before opening circuit
            recovery_timeout: Seconds before attempting recovery
            success_threshold: Successes needed to close circuit
        """
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.success_threshold = success_threshold
        self._breakers: Dict[str, ToolCircuitBreaker] = {}

    def get_breaker(self, tool_name: str) -> ToolCircuitBreaker:
        """
        Get or create circuit breaker for tool.

        Args:
            tool_name: Tool name

        Returns:
            Circuit breaker instance
        """
        if tool_name not in self._breakers:
            self._breakers[tool_name] = ToolCircuitBreaker(
                tool_name=tool_name,
                failure_threshold=self.failure_threshold,
                recovery_timeout=self.recovery_timeout,
                success_threshold=self.success_threshold,
            )
            logger.debug("circuit_breaker_created", tool_name=tool_name)

        return self._breakers[tool_name]

    def get_all_statuses(self) -> list[Dict[str, Any]]:
        """
        Get status of all circuit breakers.

        Returns:
            List of circuit breaker statuses
        """
        return [breaker.get_status() for breaker in self._breakers.values()]

    def reset_breaker(self, tool_name: str) -> bool:
        """
        Manually reset a circuit breaker.

        Args:
            tool_name: Tool name

        Returns:
            True if breaker was reset, False if not found
        """
        if tool_name in self._breakers:
            self._breakers[tool_name].reset()
            return True
        return False

    def reset_all(self) -> None:
        """Reset all circuit breakers."""
        logger.info("resetting_all_circuit_breakers", count=len(self._breakers))
        for breaker in self._breakers.values():
            breaker.reset()
