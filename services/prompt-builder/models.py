"""Prompt Builder models."""

from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum


class SectionType(str, Enum):
    SYSTEM = "system"
    HUMAN = "human"
    HISTORY = "history"
    CONTEXT = "context"


class PromptSection(BaseModel):
    """Prompt template section."""
    section_id: Optional[str] = None
    name: str
    type: SectionType
    priority: int = 0
    content: str


class TemplateCreate(BaseModel):
    """Create template request."""
    template_id: str = Field(..., min_length=1, max_length=100)
    name: str
    description: Optional[str] = None
    is_system: bool = False
    sections: List[PromptSection] = []
    metadata: Dict[str, Any] = {}


class TemplateUpdate(BaseModel):
    """Update template request."""
    name: Optional[str] = None
    description: Optional[str] = None
    sections: Optional[List[PromptSection]] = None
    metadata: Optional[Dict[str, Any]] = None


class TemplateResponse(BaseModel):
    """Template response."""
    template_id: str
    name: str
    description: Optional[str] = None
    is_system: bool
    sections: List[PromptSection] = []
    metadata: Dict[str, Any] = {}
    created_at: datetime
    updated_at: datetime


class CompileRequest(BaseModel):
    """Compile prompt request."""
    template_id: str
    context: Dict[str, Any] = {}
    use_cache: bool = True


class CompileResponse(BaseModel):
    """Compiled prompt response."""
    compiled: str
    template_id: str
    token_count: Optional[int] = None
    cached: bool = False


class TokenCountRequest(BaseModel):
    """Token count request."""
    text: str


class TokenCountResponse(BaseModel):
    """Token count response."""
    token_count: int
    text_length: int


class CacheStatsResponse(BaseModel):
    """Cache statistics response."""
    total_keys: int
    hit_rate: Optional[float] = None
    memory_used: Optional[str] = None


class HealthCheckResponse(BaseModel):
    """Health check response."""
    status: str
    service: str
    timestamp: datetime
    dependencies: Optional[Dict[str, Any]] = None
