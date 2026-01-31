"""MCP Server models."""

from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, List
from datetime import datetime
from enum import Enum


class CircuitState(str, Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class ToolStatus(str, Enum):
    """Tool status enum."""
    ACTIVE = "active"
    INACTIVE = "inactive"
    DEPRECATED = "deprecated"
    PENDING_APPROVAL = "pending_approval"


class ToolExecutionStatus(str, Enum):
    """Tool execution status."""
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    TIMEOUT = "timeout"
    CIRCUIT_OPEN = "circuit_open"


class ParameterType(str, Enum):
    """Parameter types for JSON Schema."""
    STRING = "string"
    NUMBER = "number"
    INTEGER = "integer"
    BOOLEAN = "boolean"
    ARRAY = "array"
    OBJECT = "object"


class ToolParameterSchema(BaseModel):
    """JSON Schema for tool parameter."""
    name: str = Field(..., description="Parameter name")
    type: ParameterType = Field(..., description="Parameter type")
    description: Optional[str] = Field(None, description="Parameter description")
    required: bool = Field(default=False, description="Is parameter required")
    default: Optional[Any] = Field(None, description="Default value")
    enum: Optional[List[Any]] = Field(None, description="Allowed values")
    min_value: Optional[float] = Field(None, description="Minimum value (for numbers)")
    max_value: Optional[float] = Field(None, description="Maximum value (for numbers)")
    min_length: Optional[int] = Field(None, description="Min length (for strings/arrays)")
    max_length: Optional[int] = Field(None, description="Max length (for strings/arrays)")
    pattern: Optional[str] = Field(None, description="Regex pattern (for strings)")
    items: Optional[Dict[str, Any]] = Field(None, description="Array item schema")
    properties: Optional[Dict[str, Any]] = Field(None, description="Object properties")


class ToolRegistration(BaseModel):
    """Tool registration request (simple format for backward compatibility)."""
    name: str = Field(..., min_length=1, max_length=100)
    description: str
    handler: str
    parameters: Dict[str, Any]


class ToolCreate(BaseModel):
    """Model for creating a new tool (comprehensive format)."""
    name: str = Field(..., min_length=1, max_length=100, description="Unique tool name")
    description: str = Field(..., min_length=1, description="Tool description")
    category: Optional[str] = Field(None, description="Tool category (weather, search, etc)")
    endpoint: str = Field(..., description="Tool endpoint URL or function path")
    method: str = Field(default="POST", description="HTTP method (POST, GET, etc)")
    parameters: List[ToolParameterSchema] = Field(
        default_factory=list, description="Tool parameters"
    )
    returns_schema: Optional[Dict[str, Any]] = Field(
        None, description="Expected return schema"
    )
    timeout_seconds: Optional[int] = Field(None, description="Custom timeout")
    rate_limit_per_minute: Optional[int] = Field(
        None, description="Rate limit for this tool"
    )
    requires_auth: bool = Field(default=False, description="Requires authentication")
    auth_header: Optional[str] = Field(None, description="Auth header name")
    metadata: Optional[Dict[str, Any]] = Field(
        default_factory=dict, description="Additional metadata"
    )
    enabled: bool = Field(default=True, description="Tool enabled")


class ToolUpdate(BaseModel):
    """Model for updating a tool."""
    description: Optional[str] = None
    category: Optional[str] = None
    endpoint: Optional[str] = None
    method: Optional[str] = None
    parameters: Optional[List[ToolParameterSchema]] = None
    returns_schema: Optional[Dict[str, Any]] = None
    timeout_seconds: Optional[int] = None
    rate_limit_per_minute: Optional[int] = None
    requires_auth: Optional[bool] = None
    auth_header: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None
    enabled: Optional[bool] = None
    status: Optional[ToolStatus] = None


class ToolInfo(BaseModel):
    """Tool information response (simple format for backward compatibility)."""
    tool_id: str
    name: str
    description: str
    handler: str
    parameters: Dict[str, Any]
    is_active: bool
    execution_count: int = 0
    last_execution: Optional[datetime] = None
    created_at: datetime


class ToolResponse(BaseModel):
    """Response model for a tool (comprehensive format)."""
    tool_id: str = Field(..., description="Unique tool ID")
    name: str = Field(..., description="Tool name")
    description: str = Field(..., description="Tool description")
    category: Optional[str] = Field(None, description="Tool category")
    endpoint: str = Field(..., description="Tool endpoint")
    method: str = Field(..., description="HTTP method")
    parameters: List[ToolParameterSchema] = Field(..., description="Tool parameters")
    returns_schema: Optional[Dict[str, Any]] = Field(None, description="Return schema")
    timeout_seconds: int = Field(..., description="Timeout")
    rate_limit_per_minute: int = Field(..., description="Rate limit")
    requires_auth: bool = Field(..., description="Requires auth")
    status: ToolStatus = Field(..., description="Tool status")
    enabled: bool = Field(..., description="Tool enabled")
    metadata: Dict[str, Any] = Field(default_factory=dict)
    execution_count: int = Field(default=0, description="Total executions")
    success_count: int = Field(default=0, description="Successful executions")
    failure_count: int = Field(default=0, description="Failed executions")
    avg_duration_ms: Optional[float] = Field(None, description="Average duration")
    created_at: datetime = Field(..., description="Creation timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")

    class Config:
        from_attributes = True


class ToolExecutionRequest(BaseModel):
    """Request to execute a tool."""
    tool_name: str = Field(..., description="Tool name to execute")
    parameters: Dict[str, Any] = Field(
        default_factory=dict, description="Execution parameters"
    )
    timeout_seconds: int = Field(default=30, description="Timeout in seconds")
    context: Optional[Dict[str, Any]] = Field(
        None, description="Execution context (user_id, session_id, etc)"
    )
    timeout_override: Optional[int] = Field(
        None, description="Override default timeout"
    )
    skip_validation: bool = Field(
        default=False, description="Skip parameter validation"
    )


class ToolExecutionResponse(BaseModel):
    """Response from tool execution - compatible with both old and new formats."""
    # Primary fields
    success: bool = Field(..., description="Whether execution succeeded")
    result: Optional[Any] = Field(None, description="Execution result (dict or formatted string)")
    error: Optional[str] = Field(None, description="Error message if failed")

    # Timing - both names supported for compatibility
    # OLD uses duration_ms, NEW uses execution_time_ms
    duration_ms: float = Field(default=0.0, description="Execution duration in milliseconds (primary)")
    execution_time_ms: Optional[float] = Field(None, description="Execution duration (alias for duration_ms)")

    # Extended fields for full compatibility with OLD
    execution_id: Optional[str] = Field(None, description="Unique execution ID")
    tool_id: Optional[str] = Field(None, description="Tool ID")
    tool_name: Optional[str] = Field(None, description="Tool name")
    status: Optional[ToolExecutionStatus] = Field(None, description="Execution status")
    error_type: Optional[str] = Field(None, description="Error type")
    started_at: Optional[datetime] = Field(None, description="Start timestamp")
    completed_at: Optional[datetime] = Field(None, description="Completion timestamp")
    retry_count: int = Field(default=0, description="Number of retries")

    def model_post_init(self, __context) -> None:
        """Sync fields for compatibility."""
        # Sync timing fields
        if self.execution_time_ms is None:
            object.__setattr__(self, 'execution_time_ms', self.duration_ms)
        elif self.duration_ms == 0.0 and self.execution_time_ms is not None:
            object.__setattr__(self, 'duration_ms', self.execution_time_ms)

        # Auto-populate status from success if not set
        if self.status is None:
            status_value = ToolExecutionStatus.SUCCESS if self.success else ToolExecutionStatus.FAILED
            object.__setattr__(self, 'status', status_value)

    def model_dump(self, **kwargs):
        """Override to ensure both timing fields are present."""
        data = super().model_dump(**kwargs)
        # Ensure both timing fields are synced
        if data.get("duration_ms") is not None:
            data["execution_time_ms"] = data["duration_ms"]
        elif data.get("execution_time_ms") is not None:
            data["duration_ms"] = data["execution_time_ms"]
        return data


class ToolListResponse(BaseModel):
    """Response for listing tools."""
    tools: List[ToolResponse] = Field(..., description="List of tools")
    total: int = Field(..., description="Total number of tools")
    page: int = Field(default=1, description="Current page")
    page_size: int = Field(default=50, description="Page size")
    categories: List[str] = Field(default_factory=list, description="Available categories")


class ToolExecutionLogResponse(BaseModel):
    """Response for execution log."""
    execution_id: str
    tool_name: str
    status: ToolExecutionStatus
    parameters: Dict[str, Any]
    result: Optional[Dict[str, Any]]
    error: Optional[str]
    duration_ms: float
    started_at: datetime
    completed_at: Optional[datetime]
    context: Optional[Dict[str, Any]]


class ToolStatsResponse(BaseModel):
    """Response for tool statistics."""
    tool_name: str
    total_executions: int
    success_count: int
    failure_count: int
    timeout_count: int
    avg_duration_ms: float
    min_duration_ms: float
    max_duration_ms: float
    success_rate: float
    last_executed_at: Optional[datetime]
    circuit_status: str


class CircuitBreakerStatus(BaseModel):
    """Circuit breaker status for a tool."""
    tool_name: str
    state: CircuitState = Field(..., description="Circuit state (CLOSED, OPEN, HALF_OPEN)")
    failure_count: int
    success_count: int = Field(default=0, description="Total success count")
    last_failure: Optional[datetime] = Field(None, description="Last failure timestamp")
    next_retry_time: Optional[datetime] = Field(None, description="Next retry time when OPEN")
    success_count_in_half_open: int = Field(default=0, description="Success count in HALF_OPEN state")


class LangChainToolDefinition(BaseModel):
    """Tool definition in LangChain format."""
    name: str
    description: str
    parameters: Dict[str, Any]


class HealthCheckResponse(BaseModel):
    """Health check response."""
    status: str
    service: str = Field(..., description="Service name (alias: service_name)")
    timestamp: datetime
    dependencies: Optional[Dict[str, Any]] = Field(None, description="Dependency statuses")

    # Extended fields for compatibility with OLD
    service_name: Optional[str] = Field(None, description="Service name")
    version: Optional[str] = Field(None, description="Service version")
    registered_tools: Optional[int] = Field(None, description="Number of registered tools")
    active_tools: Optional[int] = Field(None, description="Number of active tools")

    class Config:
        populate_by_name = True

    def model_dump(self, **kwargs):
        """Override to ensure service and service_name are synced."""
        data = super().model_dump(**kwargs)
        # Sync service and service_name
        if "service" in data and data["service"]:
            data["service_name"] = data["service"]
        elif "service_name" in data and data["service_name"]:
            data["service"] = data["service_name"]
        return data
