"""Session Manager models."""

from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum


class SessionStatus(str, Enum):
    ACTIVE = "active"
    ARCHIVED = "archived"
    DELETED = "deleted"


class SessionCreate(BaseModel):
    """Create session request."""
    session_id: Optional[str] = None
    user_id: Optional[str] = None
    title: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)

    # Extended fields for compatibility with OLD format
    context: Optional[Dict[str, Any]] = Field(None, description="Initial session context (mapped to metadata)")
    user_preferences: Optional[Dict[str, Any]] = Field(None, description="User preferences (mapped to metadata)")
    ttl_seconds: Optional[int] = Field(None, description="Time-to-live in seconds")

    @classmethod
    def model_validate(cls, obj):
        """Override to map OLD format fields to LANGCHAIN format."""
        if isinstance(obj, dict):
            # If context or user_preferences provided, merge into metadata
            if "context" in obj and obj["context"]:
                if "metadata" not in obj:
                    obj["metadata"] = {}
                obj["metadata"]["context"] = obj["context"]

            if "user_preferences" in obj and obj["user_preferences"]:
                if "metadata" not in obj:
                    obj["metadata"] = {}
                obj["metadata"]["user_preferences"] = obj["user_preferences"]

            if "ttl_seconds" in obj and obj["ttl_seconds"]:
                if "metadata" not in obj:
                    obj["metadata"] = {}
                obj["metadata"]["ttl_seconds"] = obj["ttl_seconds"]

        return super().model_validate(obj)


class SessionUpdate(BaseModel):
    """Update session request."""
    title: Optional[str] = None
    status: Optional[SessionStatus] = None
    metadata: Optional[Dict[str, Any]] = None

    # Extended fields for compatibility with OLD format
    context: Optional[Dict[str, Any]] = Field(None, description="Update context (mapped to metadata)")
    user_preferences: Optional[Dict[str, Any]] = Field(None, description="Update user preferences (mapped to metadata)")

    @classmethod
    def model_validate(cls, obj):
        """Override to map OLD format fields to LANGCHAIN format."""
        if isinstance(obj, dict):
            # If context or user_preferences provided, merge into metadata
            if "context" in obj and obj["context"]:
                if "metadata" not in obj or obj["metadata"] is None:
                    obj["metadata"] = {}
                obj["metadata"]["context"] = obj["context"]

            if "user_preferences" in obj and obj["user_preferences"]:
                if "metadata" not in obj or obj["metadata"] is None:
                    obj["metadata"] = {}
                obj["metadata"]["user_preferences"] = obj["user_preferences"]

        return super().model_validate(obj)


class SessionResponse(BaseModel):
    """Session response."""
    session_id: str
    user_id: Optional[str] = None
    title: Optional[str] = None
    status: SessionStatus
    message_count: int = 0
    total_tokens_used: int = Field(default=0, description="Total LLM tokens used in this session")
    metadata: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    last_activity_at: datetime

    # Extended fields for compatibility with OLD format
    expires_at: Optional[datetime] = Field(None, description="Session expiration timestamp")

    def model_dump(self, **kwargs):
        """Override to compute expires_at if ttl_seconds in metadata."""
        data = super().model_dump(**kwargs)
        # If ttl_seconds in metadata and expires_at not set, compute it
        if not data.get("expires_at") and data.get("metadata", {}).get("ttl_seconds"):
            from datetime import timedelta
            ttl = data["metadata"]["ttl_seconds"]
            data["expires_at"] = data["created_at"] + timedelta(seconds=ttl)
        return data


class MessageCreate(BaseModel):
    """Create message request."""
    role: str = Field(..., pattern="^(user|assistant|system|tool)$")
    content: str
    metadata: Dict[str, Any] = {}


class MessageResponse(BaseModel):
    """Message response."""
    message_id: str
    session_id: str
    role: str
    content: str
    timestamp: datetime
    metadata: Dict[str, Any] = {}


class MessagesResponse(BaseModel):
    """Messages list response."""
    session_id: str
    messages: List[MessageResponse]
    total: int


class TitleUpdateRequest(BaseModel):
    """Title update request."""
    title: str = Field(..., min_length=1, max_length=500)


class SessionListResponse(BaseModel):
    """Session list response."""
    sessions: List[SessionResponse]
    total: int
    limit: int
    offset: int


class HealthCheckResponse(BaseModel):
    """Health check response."""
    status: str
    service: str
    timestamp: datetime
    dependencies: Optional[Dict[str, Any]] = None
