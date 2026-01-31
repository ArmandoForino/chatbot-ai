"""Knowledge Base models."""

from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum


class DocumentStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    INDEXED = "indexed"
    FAILED = "failed"


class DocumentType(str, Enum):
    """Document type enumeration."""
    TEXT = "text"
    PDF = "pdf"
    MARKDOWN = "markdown"
    HTML = "html"
    JSON = "json"


class DocumentCreate(BaseModel):
    """Create document request."""
    title: str = Field(..., min_length=1, max_length=500)
    content: str = Field(..., min_length=1)
    source: Optional[str] = None
    document_type: DocumentType = Field(default=DocumentType.TEXT, description="Document type")
    tags: List[str] = []
    metadata: Dict[str, Any] = {}


class DocumentUpdate(BaseModel):
    """Update document request (partial update)."""
    title: Optional[str] = Field(None, max_length=500)
    content: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None
    tags: Optional[List[str]] = None


class DocumentResponse(BaseModel):
    """Document response."""
    document_id: str
    title: str
    content: str
    source: Optional[str] = None
    document_type: DocumentType
    status: DocumentStatus
    chunk_count: int = 0
    tags: List[str] = []
    metadata: Dict[str, Any] = {}
    created_at: datetime
    updated_at: Optional[datetime] = None
    indexed_at: Optional[datetime] = None


class DocumentSummary(BaseModel):
    """Document summary for lists."""
    document_id: str
    title: str
    source: Optional[str] = None
    document_type: DocumentType
    status: DocumentStatus
    chunk_count: int
    created_at: datetime


class SearchRequest(BaseModel):
    """Search request."""
    query: str = Field(..., min_length=1)
    k: int = Field(default=5, ge=1, le=20, description="Number of results (alias: limit)")
    score_threshold: float = Field(default=0.7, ge=0.0, le=1.0, description="Minimum score (alias: min_score)")
    filter_metadata: Optional[Dict[str, Any]] = None
    filter_tags: Optional[List[str]] = Field(None, description="Filter by tags")
    filter_document_types: Optional[List[DocumentType]] = Field(None, description="Filter by document types")

    class Config:
        # Allow both 'k' and 'limit', 'score_threshold' and 'min_score'
        populate_by_name = True
        json_schema_extra = {
            "example": {
                "query": "example search",
                "k": 5,  # or "limit": 5
                "score_threshold": 0.7  # or "min_score": 0.7
            }
        }

    # Allow 'limit' as alias for 'k'
    @classmethod
    def model_validate(cls, obj):
        if isinstance(obj, dict):
            # Convert old format to new format
            if "limit" in obj and "k" not in obj:
                obj["k"] = obj.pop("limit")
            if "min_score" in obj and "score_threshold" not in obj:
                obj["score_threshold"] = obj.pop("min_score")
        return super().model_validate(obj)


class SearchResult(BaseModel):
    """Single search result."""
    chunk_id: str = Field(..., description="Chunk identifier")
    document_id: str = Field(..., description="Parent document identifier")
    document_title: str = Field(..., description="Document title")
    content: str
    score: float
    chunk_index: int = Field(..., description="Chunk index in document")
    metadata: Dict[str, Any] = {}
    tags: List[str] = Field(default_factory=list, description="Document tags")


class SearchResponse(BaseModel):
    """Search response."""
    query: str
    results: List[SearchResult]
    total: int = Field(..., description="Total results count (alias: total_results)")
    search_time_ms: float = Field(default=0.0, description="Search duration in milliseconds")

    class Config:
        populate_by_name = True

    def model_dump(self, **kwargs):
        """Override to ensure search_time_ms is always included."""
        data = super().model_dump(**kwargs)
        # Ensure search_time_ms is present
        if "search_time_ms" not in data or data["search_time_ms"] is None:
            data["search_time_ms"] = 0.0
        return data


class BulkIngestRequest(BaseModel):
    """Bulk document ingestion request."""
    documents: List[DocumentCreate]


class BulkIngestResponse(BaseModel):
    """Bulk ingestion response."""
    total: int
    successful: int
    failed: int
    document_ids: List[str]


class CollectionStats(BaseModel):
    """Collection statistics."""
    total_documents: int
    total_chunks: int
    indexed_documents: int
    pending_documents: int
    processing_documents: int
    failed_documents: int
    collection_size_mb: float
    embedding_dimension: int


class HealthCheckResponse(BaseModel):
    """Health check response."""
    status: str
    service: str
    timestamp: datetime
    dependencies: Optional[Dict[str, Any]] = None
