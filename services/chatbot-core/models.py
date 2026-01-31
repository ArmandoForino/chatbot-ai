"""Chatbot Core models."""

from pydantic import BaseModel, Field, ConfigDict
from typing import Optional, List, Dict, Any
from datetime import datetime


class ToolCall(BaseModel):
    """Detailed tool call information."""
    tool_name: str = Field(..., description="Tool name")
    parameters: Dict[str, Any] = Field(default_factory=dict, description="Tool parameters")
    result: Optional[Any] = Field(None, description="Tool result")
    error: Optional[str] = Field(None, description="Error if tool failed")
    duration_ms: Optional[float] = Field(None, description="Execution duration in milliseconds")


class ClassificationResult(BaseModel):
    """Prompt classification result from classifier service."""
    model_config = ConfigDict(protected_namespaces=())

    original_prompt: str = Field(..., description="Original user prompt")
    reformulated_prompt: str = Field(..., description="Reformulated prompt for RAG")
    keywords: List[str] = Field(default_factory=list, description="Extracted keywords")
    query_type: Optional[str] = Field(None, description="Query type classification")
    confidence: Optional[float] = Field(None, description="Classification confidence")


class ChatRequest(BaseModel):
    """Chat request model."""
    model_config = ConfigDict(protected_namespaces=())

    message: str = Field(..., min_length=1, max_length=10000)
    session_id: Optional[str] = None
    user_id: Optional[str] = None
    enable_rag: bool = True
    enable_tools: bool = True
    enable_classification: bool = Field(
        default=False,
        description="Enable prompt classification/reformulation before RAG search"
    )
    model_name: Optional[str] = Field(
        None,
        description="Name of the model configuration to use (from model-config service). If not specified, uses the default."
    )
    temperature: Optional[float] = Field(None, ge=0.0, le=2.0, description="LLM temperature (0.0-2.0)")
    max_tokens: Optional[int] = Field(None, ge=1, le=32000, description="Max tokens to generate")

    # Advanced control flags (all with default for backward compatibility)
    require_rag_match: bool = Field(
        default=False,
        description="Block LLM if no RAG documents match the query (whitelist topics)"
    )
    require_mcp_usage: bool = Field(
        default=False,
        description="Block LLM if MCP tools are not available or not used"
    )
    strict_mode: bool = Field(
        default=False,
        description="Enable both RAG match and MCP usage requirements"
    )
    rag_relevance_threshold: Optional[float] = Field(
        None,
        ge=0.0,
        le=1.0,
        description="Minimum relevance score for RAG documents (0.0-1.0). If not specified, uses config default (0.5)"
    )
    template_id: Optional[str] = Field(
        None,
        description="Custom prompt template ID"
    )
    streaming: bool = Field(
        default=False,
        description="Enable streaming response"
    )
    context: Optional[Dict[str, Any]] = Field(
        default_factory=dict,
        description="Additional context data"
    )


class ChatResponse(BaseModel):
    """Chat response model."""
    model_config = ConfigDict(protected_namespaces=())

    response: str
    session_id: str
    message_id: str = Field(..., description="Unique message identifier")
    model_name: Optional[str] = Field(
        None,
        description="Name of the model configuration used for this response"
    )
    tools_used: List[ToolCall] = Field(
        default_factory=list,
        description="Detailed tool call information"
    )
    rag_used: bool = Field(default=False, description="Whether RAG was used")
    rag_sources: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="RAG source documents"
    )
    classification_used: bool = Field(
        default=False,
        description="Whether prompt classification was used"
    )
    classification_result: Optional[ClassificationResult] = Field(
        None,
        description="Prompt classification result if enabled"
    )
    token_usage: Optional[Dict[str, int]] = Field(
        None,
        description="Token usage statistics (prompt_tokens, completion_tokens, total_tokens)"
    )
    context_used: bool = Field(
        default=False,
        description="Whether context was used (deprecated, use rag_used)"
    )
    # Timing - support both names for compatibility
    processing_time_ms: Optional[float] = Field(None, description="Processing time in milliseconds")
    duration_ms: Optional[float] = Field(None, description="Duration in milliseconds (alias for processing_time_ms)")
    timestamp: datetime = Field(
        default_factory=datetime.utcnow,
        description="Response timestamp"
    )

    # Backward compatibility alias
    @property
    def sources(self) -> List[Dict[str, Any]]:
        """Alias for rag_sources (backward compatibility)."""
        return self.rag_sources

    def model_post_init(self, __context) -> None:
        """Sync processing_time_ms and duration_ms for compatibility."""
        # Sync the timing fields
        if self.processing_time_ms is not None and self.duration_ms is None:
            object.__setattr__(self, 'duration_ms', self.processing_time_ms)
        elif self.duration_ms is not None and self.processing_time_ms is None:
            object.__setattr__(self, 'processing_time_ms', self.duration_ms)


class StreamEventType:
    """Stream event types."""
    TOKEN = "token"
    TOOL_START = "tool_start"
    TOOL_END = "tool_end"
    DONE = "done"
    ERROR = "error"


class ConversationHistory(BaseModel):
    """Conversation history response."""
    session_id: str
    messages: List[Dict[str, Any]]
    total: int

    # Backward compatibility alias
    @property
    def total_messages(self) -> int:
        """Alias for total (backward compatibility with old API)."""
        return self.total


class HealthCheckResponse(BaseModel):
    """Health check response."""
    status: str
    service: str
    timestamp: datetime
    dependencies: Optional[Dict[str, Any]] = None
