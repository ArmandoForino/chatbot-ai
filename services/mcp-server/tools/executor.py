"""Tool executor with handler dispatch and robust error handling."""

from typing import Dict, Any, Optional
import time
import asyncio
import httpx
import structlog

from .base import BaseHandler, get_circuit_breaker
from .handlers.rickandmorty.handler import RickAndMortyHandler
from .circuit_breaker import CircuitBreakerManager
from config import config

logger = structlog.get_logger()


class ToolExecutor:
    """Executes tools by dispatching to appropriate handlers with robust error handling."""

    def __init__(self):
        self._handlers: Dict[str, BaseHandler] = {}
        self._initialize_handlers()
        
        # Initialize circuit breaker manager
        self.circuit_breaker_manager = CircuitBreakerManager(
            failure_threshold=config.circuit_breaker_failure_threshold,
            recovery_timeout=config.circuit_breaker_recovery_timeout,
            success_threshold=config.circuit_breaker_success_threshold,
        )
        
        # Create shared HTTP client with proper timeouts
        self.http_client = httpx.AsyncClient(
            timeout=config.http_timeout,
            follow_redirects=True,
            limits=httpx.Limits(max_connections=100, max_keepalive_connections=20),
        )
        
        # Execution tracking with semaphore for concurrency control
        self.active_executions = 0
        self.execution_semaphore = asyncio.Semaphore(config.max_concurrent_executions)

    def _initialize_handlers(self):
        """Initialize all tool handlers."""
        # Register Rick and Morty handler
        rick_handler = RickAndMortyHandler()
        for tool_def in rick_handler.get_tool_definitions():
            self._handlers[tool_def["name"]] = rick_handler

        logger.info("handlers_initialized", count=len(set(self._handlers.values())))

    async def close(self):
        """Close HTTP client and cleanup resources."""
        await self.http_client.aclose()
        logger.info("executor_closed")

    def get_handler(self, tool_name: str) -> Optional[BaseHandler]:
        """Get handler for a tool."""
        return self._handlers.get(tool_name)

    def get_all_tool_definitions(self) -> list:
        """Get all tool definitions from handlers."""
        definitions = []
        seen = set()

        for handler in self._handlers.values():
            for tool_def in handler.get_tool_definitions():
                if tool_def["name"] not in seen:
                    definitions.append(tool_def)
                    seen.add(tool_def["name"])

        return definitions

    async def execute(
        self,
        tool_name: str,
        parameters: Dict[str, Any],
        timeout_seconds: int = None,
    ) -> Dict[str, Any]:
        """
        Execute a tool with retry logic and circuit breaker.

        Args:
            tool_name: Name of the tool to execute
            parameters: Tool parameters
            timeout_seconds: Execution timeout

        Returns:
            Execution result with success status, result/error, and timing
        """
        timeout = timeout_seconds or config.tool_execution_timeout
        start_time = time.time()

        logger.info("executing_tool", tool=tool_name, parameters=parameters, timeout=timeout)

        # Check circuit breaker
        breaker = self.circuit_breaker_manager.get_breaker(tool_name)
        can_exec, reason = breaker.can_execute()

        if not can_exec:
            logger.warning("circuit_breaker_blocking", tool=tool_name, reason=reason)
            return {
                "success": False,
                "error": f"Circuit breaker open: {reason}",
                "execution_time_ms": 0,
            }

        # Get handler
        handler = self.get_handler(tool_name)
        if not handler:
            return {
                "success": False,
                "error": f"No handler found for tool: {tool_name}",
                "execution_time_ms": 0,
            }

        # Use semaphore to limit concurrent executions
        async with self.execution_semaphore:
            self.active_executions += 1
            try:
                result = await self._execute_with_retry(
                    handler, tool_name, parameters, timeout, breaker
                )
                execution_time_ms = (time.time() - start_time) * 1000

                logger.info(
                    "tool_executed",
                    tool=tool_name,
                    success=result.get("success"),
                    duration_ms=round(execution_time_ms, 2),
                )

                # Set both timing fields for compatibility
                result["execution_time_ms"] = execution_time_ms
                result["duration_ms"] = execution_time_ms
                return result

            finally:
                self.active_executions -= 1

    async def _execute_with_retry(
        self,
        handler: BaseHandler,
        tool_name: str,
        parameters: Dict[str, Any],
        timeout: int,
        breaker,
    ) -> Dict[str, Any]:
        """Execute tool with retry logic."""
        max_attempts = config.max_retry_attempts if config.enable_retry else 1
        
        for attempt in range(max_attempts):
            try:
                # Execute with timeout
                result = await asyncio.wait_for(
                    handler.execute_tool(tool_name, parameters),
                    timeout=timeout,
                )

                breaker.record_success()
                
                return {
                    "success": True,
                    "result": result,
                }

            except asyncio.TimeoutError:
                breaker.record_failure()
                error_msg = f"Tool execution timed out after {timeout}s"
                
                if attempt < max_attempts - 1:
                    delay = min(config.retry_base_delay * (2 ** attempt), config.retry_max_delay)
                    logger.warning(
                        "tool_timeout_retrying",
                        tool=tool_name,
                        attempt=attempt + 1,
                        max_attempts=max_attempts,
                        retry_delay=delay,
                    )
                    await asyncio.sleep(delay)
                    continue
                else:
                    logger.error("tool_timeout_final", tool=tool_name, timeout=timeout)
                    return {
                        "success": False,
                        "error": error_msg,
                    }

            except Exception as e:
                breaker.record_failure()
                error_msg = str(e)
                
                if attempt < max_attempts - 1 and config.enable_retry:
                    delay = min(config.retry_base_delay * (2 ** attempt), config.retry_max_delay)
                    logger.warning(
                        "tool_error_retrying",
                        tool=tool_name,
                        error=error_msg,
                        attempt=attempt + 1,
                        max_attempts=max_attempts,
                        retry_delay=delay,
                    )
                    await asyncio.sleep(delay)
                    continue
                else:
                    logger.error("tool_error_final", tool=tool_name, error=error_msg)
                    return {
                        "success": False,
                        "error": error_msg,
                    }
        
        return {
            "success": False,
            "error": "Max retry attempts exceeded",
        }
