"""Model Config API models."""

from pydantic import BaseModel, Field, field_validator, model_validator
from typing import Optional, Dict, Any, List
from datetime import datetime
from enum import Enum


class ProviderType(str, Enum):
    """Supported LLM providers."""
    OLLAMA = "ollama"
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    CUSTOM = "custom"  # OpenAI-compatible APIs


class ModelConfigCreate(BaseModel):
    """Create model configuration request."""
    name: str = Field(..., min_length=1, max_length=100, description="Unique identifier for this configuration")
    provider_type: ProviderType = Field(..., description="LLM provider type")
    base_url: Optional[str] = Field(None, max_length=500, description="Base URL (required for ollama/custom)")
    api_key: Optional[str] = Field(None, description="API key (required for openai/anthropic)")
    model_name: str = Field(..., min_length=1, max_length=200, description="Model name (e.g., llama3.1, gpt-4o-mini)")
    temperature: float = Field(..., ge=0.0, le=2.0, description="LLM temperature")
    max_tokens: int = Field(..., ge=1, le=128000, description="Maximum tokens to generate")
    is_active: bool = Field(default=True, description="Whether this configuration is active")
    extra_config: Dict[str, Any] = Field(default_factory=dict, description="Provider-specific parameters")

    @model_validator(mode="after")
    def validate_provider_requirements(self):
        """Validate that required fields are provided based on provider type."""
        if self.provider_type in [ProviderType.OLLAMA, ProviderType.CUSTOM]:
            if not self.base_url:
                raise ValueError(f"base_url is required for {self.provider_type.value} provider")

        if self.provider_type in [ProviderType.OPENAI, ProviderType.ANTHROPIC]:
            if not self.api_key:
                raise ValueError(f"api_key is required for {self.provider_type.value} provider")

        return self


class ModelConfigUpdate(BaseModel):
    """Update model configuration request."""
    base_url: Optional[str] = Field(None, max_length=500)
    api_key: Optional[str] = None
    model_name: Optional[str] = Field(None, min_length=1, max_length=200)
    temperature: Optional[float] = Field(None, ge=0.0, le=2.0)
    max_tokens: Optional[int] = Field(None, ge=1, le=128000)
    is_active: Optional[bool] = None
    extra_config: Optional[Dict[str, Any]] = None


class ModelConfigResponse(BaseModel):
    """Model configuration response."""
    name: str
    provider_type: ProviderType
    base_url: Optional[str] = None
    api_key_set: bool = Field(..., description="True if api_key is configured (never exposes actual key)")
    model_name: str
    temperature: float
    max_tokens: int
    is_active: bool
    extra_config: Dict[str, Any]
    created_at: datetime
    updated_at: datetime


class ModelConfigListResponse(BaseModel):
    """List of model configurations."""
    configs: List[ModelConfigResponse]
    total: int


class ConnectionTestRequest(BaseModel):
    """Connection test request."""
    test_prompt: str = Field(
        default="Say 'Connection successful' in exactly two words.",
        max_length=500,
        description="Test prompt to send to the model"
    )


class ConnectionTestResponse(BaseModel):
    """Connection test response."""
    name: str
    provider_type: ProviderType
    success: bool
    response_text: Optional[str] = None
    latency_ms: Optional[float] = None
    error: Optional[str] = None
    tested_at: datetime


class HealthCheckResponse(BaseModel):
    """Health check response."""
    status: str
    service: str
    timestamp: datetime
    dependencies: Optional[Dict[str, Any]] = None
