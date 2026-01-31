"""Document chunking with LangChain."""

from typing import List, Dict, Any, Optional
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_core.documents import Document
import structlog

from config import config

logger = structlog.get_logger()


class DocumentChunker:
    """Chunks documents using LangChain text splitters."""

    def __init__(self):
        self._splitter = RecursiveCharacterTextSplitter(
            chunk_size=config.chunk_size,
            chunk_overlap=config.chunk_overlap,
            length_function=len,
            separators=["\n\n", "\n", ". ", " ", ""],
        )

    def chunk_document(
        self,
        content: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> List[Document]:
        """Split document into chunks."""
        texts = self._splitter.split_text(content)

        documents = []
        for i, text in enumerate(texts):
            chunk_metadata = (metadata or {}).copy()
            chunk_metadata["chunk_index"] = i
            chunk_metadata["total_chunks"] = len(texts)

            documents.append(Document(
                page_content=text,
                metadata=chunk_metadata,
            ))

        logger.info(
            "document_chunked",
            chunks=len(documents),
            original_length=len(content),
        )

        return documents

    def chunk_text(self, text: str) -> List[str]:
        """Split text into chunks (without metadata)."""
        return self._splitter.split_text(text)
