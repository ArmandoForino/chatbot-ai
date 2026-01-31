"""Base models."""

from pydantic import BaseModel, ConfigDict
from typing import Optional, Any
from datetime import datetime


class BaseRequest(BaseModel):
    """Base per request models."""
    model_config = ConfigDict(from_attributes=True)


class BaseResponse(BaseModel):
    """Base per response models."""
    model_config = ConfigDict(from_attributes=True)


class HealthCheckResponse(BaseResponse):
    """Health check response."""
    status: str
    service: str
    timestamp: datetime = None
    dependencies: Optional[dict[str, Any]] = None

    def __init__(self, **data):
        if "timestamp" not in data or data["timestamp"] is None:
            data["timestamp"] = datetime.utcnow()
        super().__init__(**data)


class ErrorResponse(BaseResponse):
    """Error response model."""
    detail: str
    error_code: Optional[str] = None
    timestamp: datetime = None

    def __init__(self, **data):
        if "timestamp" not in data or data["timestamp"] is None:
            data["timestamp"] = datetime.utcnow()
        super().__init__(**data)
