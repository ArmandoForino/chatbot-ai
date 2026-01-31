"""Prompt Classifier models."""

from pydantic import BaseModel, Field, ConfigDict
from typing import Optional, List
from datetime import datetime
from enum import Enum


class QueryType(str, Enum):
    """Query type classification."""
    INFORMATIVE = "informative"
    PROCEDURAL = "procedural"
    COMPARATIVE = "comparative"
    DEFINITIONAL = "definitional"
    TROUBLESHOOTING = "troubleshooting"
    CONVERSATIONAL = "conversational"
    UNKNOWN = "unknown"


class ClassifyRequest(BaseModel):
    """Classify prompt request."""
    model_config = ConfigDict(protected_namespaces=())

    prompt: str = Field(
        ...,
        min_length=1,
        max_length=10000,
        description="Original user prompt"
    )
    model_name: Optional[str] = Field(
        None,
        description="Model config name to use (from model-config service)"
    )
    include_classification: bool = Field(
        default=True,
        description="Include query type classification"
    )
    language: str = Field(
        default="it",
        description="Prompt language (it, en, etc.)"
    )
    context: Optional[str] = Field(
        None,
        description="Additional context to improve reformulation"
    )


class ClassifyResponse(BaseModel):
    """Classify prompt response."""
    model_config = ConfigDict(protected_namespaces=())

    original_prompt: str = Field(..., description="Original prompt")
    reformulated_prompt: str = Field(
        ...,
        description="Reformulated prompt for semantic search"
    )
    keywords: List[str] = Field(
        default_factory=list,
        description="Extracted keywords"
    )
    query_type: Optional[QueryType] = Field(
        None,
        description="Classified query type"
    )
    confidence: Optional[float] = Field(
        None,
        ge=0.0,
        le=1.0,
        description="Classification confidence (0.0-1.0)"
    )
    model_name: Optional[str] = Field(
        None,
        description="Model config name used"
    )
    processing_time_ms: float = Field(
        ...,
        description="Processing time in milliseconds"
    )
    timestamp: datetime = Field(
        default_factory=datetime.utcnow,
        description="Response timestamp"
    )


class BatchClassifyRequest(BaseModel):
    """Batch classify request."""
    model_config = ConfigDict(protected_namespaces=())

    prompts: List[str] = Field(
        ...,
        min_length=1,
        max_length=100,
        description="List of prompts to classify"
    )
    model_name: Optional[str] = None
    include_classification: bool = True


class BatchClassifyResponse(BaseModel):
    """Batch classify response."""
    model_config = ConfigDict(protected_namespaces=())

    results: List[ClassifyResponse]
    total: int
    successful: int
    failed: int


class HealthCheckResponse(BaseModel):
    """Health check response."""
    model_config = ConfigDict(protected_namespaces=())

    status: str
    service: str
    timestamp: datetime
    dependencies: Optional[dict] = None


class ServiceConfigResponse(BaseModel):
    """Service configuration response."""
    model_config = ConfigDict(protected_namespaces=())

    default_model: Optional[str] = Field(
        None,
        description="Default model name for classification"
    )
    temperature: float = Field(
        default=0.3,
        description="Default temperature for classification"
    )
    max_tokens: int = Field(
        default=256,
        description="Default max tokens for classification"
    )
    available_models: List[str] = Field(
        default_factory=list,
        description="List of available model names from model-config"
    )


class ServiceConfigUpdate(BaseModel):
    """Service configuration update request."""
    model_config = ConfigDict(protected_namespaces=())

    default_model: Optional[str] = Field(
        None,
        description="Set default model name for classification"
    )
    temperature: Optional[float] = Field(
        None,
        ge=0.0,
        le=2.0,
        description="Set default temperature"
    )
    max_tokens: Optional[int] = Field(
        None,
        ge=1,
        le=4096,
        description="Set default max tokens"
    )
