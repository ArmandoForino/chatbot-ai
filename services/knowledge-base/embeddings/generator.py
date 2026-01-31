"""Embedding generator with LangChain HuggingFace."""

import os
from functools import lru_cache

# CRITICAL: Set ALL HuggingFace environment variables BEFORE any HF imports
# This prevents permission errors with token cache in Docker

# Use the cache directory from environment (set in Dockerfile) or fallback to /tmp
# Dockerfile sets HF_HOME=/app/.cache/huggingface with proper permissions
# We read it here to stay consistent, but if it points to /root/.cache, we override
_default_cache = os.environ.get("HF_HOME", "/app/.cache/huggingface")

# Safety check: if the path contains /root/.cache, force use of /tmp instead
if "/root/" in _default_cache:
    _hf_cache = "/tmp/huggingface"
else:
    _hf_cache = _default_cache

# Set all HuggingFace cache environment variables consistently
os.environ["HF_HOME"] = _hf_cache
os.environ["TRANSFORMERS_CACHE"] = _hf_cache
os.environ["HUGGINGFACE_HUB_CACHE"] = _hf_cache
os.environ["HF_HUB_CACHE"] = _hf_cache
os.environ["HF_DATASETS_CACHE"] = f"{_hf_cache}/datasets"
os.environ["SENTENCE_TRANSFORMERS_HOME"] = _hf_cache

# Disable telemetry and warnings
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"
os.environ["TOKENIZERS_PARALLELISM"] = "false"

# CRITICAL: Disable token lookup completely to avoid /root/.cache access
os.environ["HF_TOKEN"] = ""
os.environ["HUGGING_FACE_HUB_TOKEN"] = ""
os.environ["HF_HUB_DISABLE_IMPLICIT_TOKEN"] = "1"

# Create cache directories with proper error handling
try:
    os.makedirs(_hf_cache, exist_ok=True)
    os.makedirs(f"{_hf_cache}/datasets", exist_ok=True)
except PermissionError:
    # Fallback to /tmp if primary cache directory fails
    _hf_cache = "/tmp/huggingface"
    os.environ["HF_HOME"] = _hf_cache
    os.environ["TRANSFORMERS_CACHE"] = _hf_cache
    os.environ["HUGGINGFACE_HUB_CACHE"] = _hf_cache
    os.environ["HF_HUB_CACHE"] = _hf_cache
    os.environ["HF_DATASETS_CACHE"] = f"{_hf_cache}/datasets"
    os.environ["SENTENCE_TRANSFORMERS_HOME"] = _hf_cache
    os.makedirs(_hf_cache, exist_ok=True)
    os.makedirs(f"{_hf_cache}/datasets", exist_ok=True)

import structlog
from langchain_huggingface import HuggingFaceEmbeddings

from config import config

logger = structlog.get_logger()


class EmbeddingGenerator:
    """Generates embeddings using HuggingFace models."""

    def __init__(self):
        self._embeddings = None

    def initialize(self):
        """Initialize embeddings model."""
        logger.info(
            "initializing_embeddings",
            model=config.embedding_model,
            device=config.embedding_device,
            hf_home=os.environ.get("HF_HOME", "default"),
        )

        try:
            self._embeddings = HuggingFaceEmbeddings(
                model_name=config.embedding_model,
                model_kwargs={"device": config.embedding_device},
                encode_kwargs={
                    "normalize_embeddings": True,
                    "batch_size": 32,
                },
                cache_folder=os.environ.get("HF_HOME", "/tmp/huggingface"),
            )
            logger.info("embeddings_initialized")
        except PermissionError as e:
            logger.error(
                "embeddings_permission_error",
                error=str(e),
                hf_home=os.environ.get("HF_HOME"),
                suggestion="Check directory permissions or set HF_HOME env variable"
            )
            raise
        except Exception as e:
            logger.error(
                "embeddings_initialization_failed",
                error=str(e),
                error_type=type(e).__name__
            )
            raise

    @property
    def embeddings(self) -> HuggingFaceEmbeddings:
        """Get embeddings model."""
        if not self._embeddings:
            self.initialize()
        return self._embeddings

    async def embed_text(self, text: str) -> list:
        """Embed a single text."""
        return self._embeddings.embed_query(text)

    async def embed_texts(self, texts: list) -> list:
        """Embed multiple texts."""
        return self._embeddings.embed_documents(texts)


# Global singleton
_embedding_generator = None


@lru_cache
def get_embeddings() -> HuggingFaceEmbeddings:
    """Get singleton embeddings instance."""
    global _embedding_generator

    if _embedding_generator is None:
        _embedding_generator = EmbeddingGenerator()
        _embedding_generator.initialize()

    return _embedding_generator.embeddings


def get_embedding_generator() -> EmbeddingGenerator:
    """Get embedding generator instance."""
    global _embedding_generator

    if _embedding_generator is None:
        _embedding_generator = EmbeddingGenerator()
        _embedding_generator.initialize()

    return _embedding_generator
