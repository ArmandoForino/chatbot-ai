"""Chat models."""

from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum

from .base import BaseRequest, BaseResponse


class MessageRole(str, Enum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"
    TOOL = "tool"


class ChatMessage(BaseModel):
    """Single chat message."""
    role: MessageRole
    content: str
    timestamp: Optional[datetime] = None
    metadata: Optional[Dict[str, Any]] = None


class ChatRequest(BaseRequest):
    """Chat request model."""
    message: str = Field(..., min_length=1, max_length=10000)
    session_id: Optional[str] = None
    user_id: Optional[str] = None
    enable_rag: bool = True
    enable_tools: bool = True
    temperature: Optional[float] = None
    max_tokens: Optional[int] = None


class ChatResponse(BaseResponse):
    """Chat response model."""
    response: str
    session_id: str
    tools_used: List[str] = []
    sources: List[Dict[str, Any]] = []
    context_used: bool = False
    processing_time_ms: Optional[float] = None


class StreamEvent(BaseModel):
    """Server-Sent Event for streaming."""
    type: str  # token, tool_start, tool_end, done, error
    content: Optional[str] = None
    tool: Optional[str] = None
    session_id: Optional[str] = None
    tools_used: Optional[List[str]] = None
    context_used: Optional[bool] = None
    error: Optional[str] = None
