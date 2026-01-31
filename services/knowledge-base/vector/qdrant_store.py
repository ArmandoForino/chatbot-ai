"""Qdrant Vector Store with LangChain."""

from typing import List, Dict, Any, Optional
from langchain_qdrant import QdrantVectorStore
from langchain_core.documents import Document
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, OptimizersConfigDiff
import structlog

from config import config
from embeddings.generator import get_embeddings

logger = structlog.get_logger()


class VectorStoreManager:
    """Manages QdrantVectorStore with LangChain."""

    def __init__(self):
        self._client: QdrantClient | None = None
        self._store: QdrantVectorStore | None = None

    async def connect(self):
        """Initialize connection to Qdrant."""
        logger.info("connecting_to_qdrant", url=config.qdrant_url)

        self._client = QdrantClient(url=config.qdrant_url)

        # Ensure collection exists
        collections = self._client.get_collections().collections
        collection_names = [c.name for c in collections]

        if config.qdrant_collection not in collection_names:
            logger.info("creating_collection", collection=config.qdrant_collection)
            self._client.create_collection(
                collection_name=config.qdrant_collection,
                vectors_config=VectorParams(
                    size=config.embedding_dimension,
                    distance=Distance.COSINE,
                ),
                # Enable immediate indexing to prevent search issues
                optimizers_config=OptimizersConfigDiff(
                    indexing_threshold=0,  # Index immediately
                ),
            )

        self._store = QdrantVectorStore(
            client=self._client,
            collection_name=config.qdrant_collection,
            embedding=get_embeddings(),
        )

        logger.info("qdrant_connected", collection=config.qdrant_collection)

    async def close(self):
        """Close connection."""
        if self._client:
            self._client.close()
            logger.info("qdrant_disconnected")

    async def add_documents(self, documents: List[Document]) -> List[str]:
        """Add documents to vector store."""
        if not documents:
            return []

        logger.info("adding_documents", count=len(documents))

        ids = await self._store.aadd_documents(documents)

        logger.info("documents_added", count=len(ids))
        return ids

    async def search(
        self,
        query: str,
        k: int = 5,
        score_threshold: float = 0.7,
        filter_metadata: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """Semantic search."""
        logger.info("searching", query=query[:50], k=k, score_threshold=score_threshold)

        # Note: score_threshold parameter in asimilarity_search_with_relevance_scores
        # is not reliably supported in all LangChain-Qdrant versions, so we filter manually
        results = await self._store.asimilarity_search_with_relevance_scores(
            query,
            k=k,
        )

        # Manual filtering by score threshold (ensures it works regardless of LangChain version)
        filtered_results = [(doc, score) for doc, score in results if score >= score_threshold]

        logger.info(
            "search_results",
            total_found=len(results),
            after_threshold_filter=len(filtered_results),
            score_threshold=score_threshold,
            scores=[round(score, 3) for _, score in results]
        )

        return [
            {
                "chunk_id": doc.metadata.get("chunk_id", ""),
                "document_id": doc.metadata.get("document_id", ""),
                "document_title": doc.metadata.get("document_title", ""),
                "content": doc.page_content,
                "score": score,
                "chunk_index": doc.metadata.get("chunk_index", 0),
                "metadata": doc.metadata,
                "tags": doc.metadata.get("tags", []),
            }
            for doc, score in filtered_results
        ]

    async def delete(self, document_ids: List[str]):
        """Delete documents by ID."""
        if not document_ids:
            return

        await self._store.adelete(ids=document_ids)
        logger.info("documents_deleted", count=len(document_ids))

    async def delete_by_metadata(self, document_id: str):
        """Delete all vectors for a document."""
        from qdrant_client.models import Filter, FieldCondition, MatchValue

        self._client.delete(
            collection_name=config.qdrant_collection,
            points_selector=Filter(
                must=[
                    FieldCondition(
                        key="metadata.document_id",
                        match=MatchValue(value=document_id),
                    )
                ]
            ),
        )
        logger.info("vectors_deleted_for_document", document_id=document_id)

    def get_stats(self) -> Dict[str, Any]:
        """Get collection statistics."""
        info = self._client.get_collection(config.qdrant_collection)
        return {
            "collection": config.qdrant_collection,
            "vectors_count": info.vectors_count,
            "points_count": info.points_count,
            "indexed_vectors_count": info.indexed_vectors_count,
            "optimizer_status": str(info.optimizer_status),
            "status": info.status,
        }
