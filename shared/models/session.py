"""Session models."""

from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum

from .base import BaseRequest, BaseResponse


class SessionStatus(str, Enum):
    ACTIVE = "active"
    ARCHIVED = "archived"
    DELETED = "deleted"


class SessionMessage(BaseModel):
    """Message in a session."""
    message_id: Optional[str] = None
    role: str
    content: str
    timestamp: datetime = None
    metadata: Dict[str, Any] = {}

    def __init__(self, **data):
        if "timestamp" not in data or data["timestamp"] is None:
            data["timestamp"] = datetime.utcnow()
        super().__init__(**data)


class Session(BaseResponse):
    """Session information."""
    session_id: str
    user_id: Optional[str] = None
    title: Optional[str] = None
    status: SessionStatus = SessionStatus.ACTIVE
    message_count: int = 0
    metadata: Dict[str, Any] = {}
    created_at: datetime = None
    last_activity_at: datetime = None

    def __init__(self, **data):
        now = datetime.utcnow()
        if "created_at" not in data or data["created_at"] is None:
            data["created_at"] = now
        if "last_activity_at" not in data or data["last_activity_at"] is None:
            data["last_activity_at"] = now
        super().__init__(**data)


class SessionCreate(BaseRequest):
    """Create session request."""
    session_id: Optional[str] = None
    user_id: Optional[str] = None
    title: Optional[str] = None
    metadata: Dict[str, Any] = {}


class SessionUpdate(BaseRequest):
    """Update session request."""
    title: Optional[str] = None
    status: Optional[SessionStatus] = None
    metadata: Optional[Dict[str, Any]] = None


class AddMessageRequest(BaseRequest):
    """Add message to session request."""
    role: str = Field(..., pattern="^(user|assistant|system|tool)$")
    content: str
    metadata: Dict[str, Any] = {}


class MessagesResponse(BaseResponse):
    """Messages list response."""
    session_id: str
    messages: List[SessionMessage]
    total: int
