"""Knowledge Base service main application."""

from contextlib import asynccontextmanager
from datetime import datetime
from typing import List
import time
from fastapi import FastAPI, HTTPException, status, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
import structlog
from prometheus_client import make_asgi_app

from shared.config.postgres import PostgresConfig
from shared.middleware.request_id import RequestIDMiddleware
from shared.middleware.error_handler import ErrorHandlerMiddleware
from shared.middleware.logging import LoggingMiddleware
from shared.utils.logging import setup_logging
from shared.utils.metrics import create_metrics_collector

from config import config
from models import (
    DocumentCreate,
    DocumentResponse,
    DocumentSummary,
    SearchRequest,
    SearchResponse,
    SearchResult,
    BulkIngestRequest,
    BulkIngestResponse,
    CollectionStats,
    HealthCheckResponse,
)
from storage.document_store import DocumentStore
from vector.qdrant_store import VectorStoreManager
from processing.chunker import DocumentChunker
from embeddings.generator import get_embedding_generator

# Setup logging
setup_logging(config.service_name, config.log_level, config.json_logs)
logger = structlog.get_logger()

# Global instances
db: PostgresConfig = None
vector_store: VectorStoreManager = None
chunker: DocumentChunker = None
metrics = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    global db, vector_store, chunker, metrics

    logger.info("starting_knowledge_base", port=config.service_port)

    # Initialize metrics
    metrics = create_metrics_collector(config.service_name)

    # Initialize database
    db = PostgresConfig(config.postgres_url)
    await db.connect()

    # Initialize embeddings (this may take a while first time)
    logger.info("initializing_embeddings")
    get_embedding_generator()

    # Initialize vector store
    vector_store = VectorStoreManager()
    await vector_store.connect()

    # Initialize chunker
    chunker = DocumentChunker()

    yield

    # Cleanup
    logger.info("shutting_down_knowledge_base")
    await vector_store.close()
    await db.disconnect()


app = FastAPI(
    title="ChatbotAI Knowledge Base",
    description="Document storage and semantic search service",
    version="2.0.0",
    lifespan=lifespan,
)

# Add middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(LoggingMiddleware)
app.add_middleware(ErrorHandlerMiddleware)
app.add_middleware(RequestIDMiddleware)

# Mount metrics endpoint
metrics_app = make_asgi_app()
app.mount("/metrics", metrics_app)


# Metrics middleware
@app.middleware("http")
async def metrics_middleware(request: Request, call_next):
    """Track request metrics."""
    start_time = time.time()
    response = await call_next(request)
    duration = time.time() - start_time

    if metrics and not request.url.path.startswith("/metrics"):
        metrics.record_request(
            method=request.method,
            endpoint=request.url.path,
            status=response.status_code,
            duration=duration,
        )

    return response


async def get_db_session():
    """Dependency for database session."""
    async for session in db.get_session():
        yield session


# ===========================================
# DOCUMENT ENDPOINTS
# ===========================================


@app.post("/api/documents", response_model=DocumentResponse)
async def create_document(
    document: DocumentCreate,
    session=Depends(get_db_session),
):
    """Index a new document."""
    store = DocumentStore(session)

    # Create document record
    doc = await store.create_document(
        title=document.title,
        content=document.content,
        source=document.source,
        document_type=document.document_type,
        tags=document.tags,
        metadata=document.metadata,
    )

    # Chunk and index
    try:
        chunks = chunker.chunk_document(
            content=document.content,
            metadata={
                "document_id": doc["document_id"],
                "title": document.title,
                "source": document.source,
                **document.metadata,
            },
        )

        await vector_store.add_documents(chunks)

        # Update status
        await store.update_document_status(
            doc["document_id"],
            status="indexed",
            chunk_count=len(chunks),
        )

        doc["status"] = "indexed"
        doc["chunk_count"] = len(chunks)

    except Exception as e:
        logger.error("indexing_failed", document_id=doc["document_id"], error=str(e))
        await store.update_document_status(doc["document_id"], status="failed")
        doc["status"] = "failed"

    return DocumentResponse(**doc)


@app.get("/api/documents", response_model=List[DocumentSummary])
async def list_documents(
    status: str = None,
    document_type: str = None,
    limit: int = 50,
    offset: int = 0,
    session=Depends(get_db_session),
):
    """List all documents."""
    store = DocumentStore(session)
    docs = await store.list_documents(
        status=status,
        document_type=document_type,
        limit=limit,
        offset=offset,
    )

    return [DocumentSummary(**doc) for doc in docs]


@app.get("/api/documents/{document_id}", response_model=DocumentResponse)
async def get_document(
    document_id: str,
    session=Depends(get_db_session),
):
    """Get a document by ID."""
    store = DocumentStore(session)
    doc = await store.get_document(document_id)

    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )

    return DocumentResponse(**doc)


@app.delete("/api/documents/{document_id}")
async def delete_document(
    document_id: str,
    session=Depends(get_db_session),
):
    """Delete a document."""
    store = DocumentStore(session)

    # Delete from vector store
    await vector_store.delete_by_metadata(document_id)

    # Delete from database
    deleted = await store.delete_document(document_id)

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )

    return {"status": "ok", "message": f"Document {document_id} deleted"}


# ===========================================
# SEARCH ENDPOINTS
# ===========================================


@app.post("/api/search", response_model=SearchResponse)
async def search_documents(request: SearchRequest):
    """Semantic search in knowledge base."""
    results = await vector_store.search(
        query=request.query,
        k=request.k,
        score_threshold=request.score_threshold,
        filter_metadata=request.filter_metadata,
    )

    return SearchResponse(
        query=request.query,
        results=[SearchResult(**r) for r in results],
        total=len(results),
    )


# ===========================================
# BULK ENDPOINTS
# ===========================================


@app.post("/api/documents/bulk", response_model=BulkIngestResponse)
async def bulk_ingest(
    request: BulkIngestRequest,
    session=Depends(get_db_session),
):
    """Bulk document ingestion."""
    store = DocumentStore(session)
    document_ids = []
    successful = 0
    failed = 0

    for doc_data in request.documents:
        try:
            # Create document
            doc = await store.create_document(
                title=doc_data.title,
                content=doc_data.content,
                source=doc_data.source,
                document_type=doc_data.document_type,
                tags=doc_data.tags,
                metadata=doc_data.metadata,
            )

            # Chunk and index
            chunks = chunker.chunk_document(
                content=doc_data.content,
                metadata={
                    "document_id": doc["document_id"],
                    "title": doc_data.title,
                    "source": doc_data.source,
                    **doc_data.metadata,
                },
            )

            await vector_store.add_documents(chunks)

            await store.update_document_status(
                doc["document_id"],
                status="indexed",
                chunk_count=len(chunks),
            )

            document_ids.append(doc["document_id"])
            successful += 1

        except Exception as e:
            logger.error("bulk_item_failed", error=str(e))
            failed += 1

    return BulkIngestResponse(
        total=len(request.documents),
        successful=successful,
        failed=failed,
        document_ids=document_ids,
    )


# ===========================================
# STATS ENDPOINTS
# ===========================================


@app.get("/api/stats", response_model=CollectionStats)
async def get_stats(session=Depends(get_db_session)):
    """Get collection statistics."""
    store = DocumentStore(session)

    vector_stats = vector_store.get_stats()
    doc_count = await store.count_documents()

    return CollectionStats(
        collection=vector_stats["collection"],
        vectors_count=vector_stats["vectors_count"],
        documents_count=doc_count,
    )


# ===========================================
# HEALTH CHECK
# ===========================================


@app.get("/health", response_model=HealthCheckResponse)
async def health_check():
    """Health check endpoint."""
    dependencies = {}

    # Check database
    try:
        async for session in db.get_session():
            await session.execute("SELECT 1")
            dependencies["postgres"] = {"status": "healthy"}
            break
    except Exception as e:
        dependencies["postgres"] = {"status": "unhealthy", "error": str(e)}

    # Check Qdrant
    try:
        stats = vector_store.get_stats()
        dependencies["qdrant"] = {
            "status": "healthy",
            "vectors_count": stats["vectors_count"],
        }
    except Exception as e:
        dependencies["qdrant"] = {"status": "unhealthy", "error": str(e)}

    overall_status = "healthy"
    for dep in dependencies.values():
        if dep.get("status") != "healthy":
            overall_status = "unhealthy"
            break

    return HealthCheckResponse(
        status=overall_status,
        service=config.service_name,
        timestamp=datetime.utcnow(),
        dependencies=dependencies,
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host=config.service_host,
        port=config.service_port,
        reload=True,
    )
