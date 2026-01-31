"""Document store with PostgreSQL persistence."""

from datetime import datetime
from typing import Optional, Dict, Any, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, delete
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import String, DateTime, Integer, Text
from sqlalchemy.dialects.postgresql import JSONB, ARRAY, UUID as PG_UUID
import uuid
import structlog

from shared.config.postgres import Base

logger = structlog.get_logger()


class Document(Base):
    """Document database model."""

    __tablename__ = "documents"

    document_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    document_type: Mapped[str] = mapped_column(String(100), default="text")
    status: Mapped[str] = mapped_column(String(50), default="pending")
    chunk_count: Mapped[int] = mapped_column(Integer, default=0)
    tags: Mapped[List[str]] = mapped_column(ARRAY(String), default=lambda: [])
    extra_metadata: Mapped[Dict] = mapped_column("metadata", JSONB, nullable=False, default=lambda: {})
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.utcnow())
    indexed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class DocumentStore:
    """Manages document persistence."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def create_document(
        self,
        title: str,
        content: str,
        source: Optional[str] = None,
        document_type: str = "text",
        tags: Optional[List[str]] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Create a new document."""
        document = Document(
            title=title,
            content=content,
            source=source,
            document_type=document_type,
            tags=tags or [],
            extra_metadata=metadata or {},
        )
        self.session.add(document)
        await self.session.commit()
        await self.session.refresh(document)

        logger.info("document_created", document_id=document.document_id, title=title)

        return self._doc_to_dict(document)

    async def get_document(self, document_id: str) -> Optional[Dict[str, Any]]:
        """Get a document by ID."""
        result = await self.session.execute(
            select(Document).where(Document.document_id == document_id)
        )
        document = result.scalar_one_or_none()

        return self._doc_to_dict(document) if document else None

    async def list_documents(
        self,
        status: Optional[str] = None,
        document_type: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        """List documents."""
        query = select(Document)

        if status:
            query = query.where(Document.status == status)
        if document_type:
            query = query.where(Document.document_type == document_type)

        query = query.order_by(Document.created_at.desc()).offset(offset).limit(limit)

        result = await self.session.execute(query)
        documents = result.scalars().all()

        return [self._doc_to_dict(doc) for doc in documents]

    async def update_document_status(
        self,
        document_id: str,
        status: str,
        chunk_count: Optional[int] = None,
    ):
        """Update document status."""
        update_data = {"status": status}

        if chunk_count is not None:
            update_data["chunk_count"] = chunk_count

        if status == "indexed":
            update_data["indexed_at"] = datetime.utcnow()

        await self.session.execute(
            update(Document)
            .where(Document.document_id == document_id)
            .values(**update_data)
        )
        await self.session.commit()

        logger.info("document_status_updated", document_id=document_id, status=status)

    async def delete_document(self, document_id: str) -> bool:
        """Delete a document."""
        result = await self.session.execute(
            delete(Document).where(Document.document_id == document_id)
        )
        await self.session.commit()

        if result.rowcount > 0:
            logger.info("document_deleted", document_id=document_id)
            return True
        return False

    async def count_documents(self, status: Optional[str] = None) -> int:
        """Count documents."""
        from sqlalchemy import func

        query = select(func.count(Document.document_id))
        if status:
            query = query.where(Document.status == status)

        result = await self.session.execute(query)
        return result.scalar()

    def _doc_to_dict(self, document: Document) -> Dict[str, Any]:
        """Convert document to dictionary."""
        return {
            "document_id": str(document.document_id),  # Convert UUID to string
            "title": document.title,
            "content": document.content,
            "source": document.source,
            "document_type": document.document_type,
            "status": document.status,
            "chunk_count": document.chunk_count,
            "tags": document.tags,
            "metadata": document.extra_metadata,
            "created_at": document.created_at,
            "indexed_at": document.indexed_at,
        }
