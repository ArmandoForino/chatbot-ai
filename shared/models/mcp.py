"""MCP (Model Context Protocol) models."""

from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum

from .base import BaseRequest, BaseResponse


class ToolParameterType(str, Enum):
    STRING = "string"
    INTEGER = "integer"
    NUMBER = "number"
    BOOLEAN = "boolean"
    ARRAY = "array"
    OBJECT = "object"


class ToolParameter(BaseModel):
    """Tool parameter definition."""
    name: str
    type: ToolParameterType
    description: str
    required: bool = False
    default: Optional[Any] = None


class ToolDefinition(BaseModel):
    """Tool definition for registration."""
    name: str = Field(..., min_length=1, max_length=100)
    description: str
    handler: str
    parameters: Dict[str, Any]
    is_active: bool = True


class ToolRegistration(BaseRequest):
    """Request to register a tool."""
    name: str
    description: str
    handler: str
    parameters: Dict[str, Any]


class ToolInfo(BaseResponse):
    """Tool information response."""
    tool_id: str
    name: str
    description: str
    handler: str
    parameters: Dict[str, Any]
    is_active: bool
    execution_count: int = 0
    last_execution: Optional[datetime] = None
    created_at: datetime


class ToolExecutionRequest(BaseRequest):
    """Tool execution request."""
    tool_name: str
    parameters: Dict[str, Any] = {}
    timeout_seconds: int = 30


class ToolExecutionResponse(BaseResponse):
    """Tool execution response."""
    success: bool
    result: Optional[str] = None
    error: Optional[str] = None
    execution_time_ms: float


class CircuitBreakerState(str, Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreakerStatus(BaseResponse):
    """Circuit breaker status."""
    tool_name: str
    state: CircuitBreakerState
    failure_count: int
    success_count: int
    last_failure: Optional[datetime] = None
