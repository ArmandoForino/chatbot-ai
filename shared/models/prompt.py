"""Prompt models."""

from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum

from .base import BaseRequest, BaseResponse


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


class PromptTemplate(BaseModel):
    """Prompt template definition."""
    template_id: str
    name: str
    description: Optional[str] = None
    is_system: bool = False
    sections: List[PromptSection] = []
    metadata: Dict[str, Any] = {}
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class TemplateCreate(BaseRequest):
    """Create template request."""
    template_id: str = Field(..., min_length=1, max_length=100)
    name: str
    description: Optional[str] = None
    is_system: bool = False
    sections: List[PromptSection] = []
    metadata: Dict[str, Any] = {}


class TemplateUpdate(BaseRequest):
    """Update template request."""
    name: Optional[str] = None
    description: Optional[str] = None
    sections: Optional[List[PromptSection]] = None
    metadata: Optional[Dict[str, Any]] = None


class CompileRequest(BaseRequest):
    """Compile prompt request."""
    template_id: str
    context: Dict[str, Any] = {}
    use_cache: bool = True


class CompileResponse(BaseResponse):
    """Compiled prompt response."""
    compiled: str
    template_id: str
    token_count: Optional[int] = None
    cached: bool = False


class TokenCountRequest(BaseRequest):
    """Token count request."""
    text: str


class TokenCountResponse(BaseResponse):
    """Token count response."""
    token_count: int
    text_length: int
