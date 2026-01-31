"""Knowledge Base service client."""

from typing import Optional, Dict, Any, List
from shared.utils.http_client import ServiceClient
import structlog

logger = structlog.get_logger()


class KnowledgeClient(ServiceClient):
    """Client for Knowledge Base service."""

    async def search(
        self,
        query: str,
        k: int = 5,
        score_threshold: float = 0.7,
        filter_metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Search for relevant documents.

        Returns:
            Dict with 'results', 'query', and 'search_failed' flag
        """
        data = {
            "query": query,
            "k": k,
            "score_threshold": score_threshold,
        }
        if filter_metadata:
            data["filter_metadata"] = filter_metadata

        try:
            result = await self.post("/api/search", data)
            result["search_failed"] = False
            return result
        except Exception as e:
            logger.error(
                "knowledge_base_search_failed",
                query=query[:50],
                error=str(e),
                error_type=type(e).__name__
            )
            # Return with search_failed=True so orchestrator knows RAG is down
            return {
                "results": [],
                "query": query,
                "search_failed": True,
                "error": str(e)
            }

    async def get_document(self, document_id: str) -> Optional[Dict[str, Any]]:
        """Get a document by ID."""
        try:
            return await self.get(f"/api/documents/{document_id}")
        except Exception as e:
            logger.warning("get_document_failed", document_id=document_id, error=str(e))
            return None

    async def add_document(
        self,
        title: str,
        content: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Add a document to the knowledge base."""
        data = {
            "title": title,
            "content": content,
            "metadata": metadata or {},
        }
        try:
            return await self.post("/api/documents", data)
        except Exception as e:
            logger.error("add_document_failed", title=title, error=str(e))
            return {}

    async def get_stats(self) -> Dict[str, Any]:
        """Get knowledge base statistics."""
        try:
            return await self.get("/api/stats")
        except Exception as e:
            logger.warning("get_stats_failed", error=str(e))
            return {}
