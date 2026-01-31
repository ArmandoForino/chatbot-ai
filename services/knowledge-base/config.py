"""Knowledge Base service configuration."""

from pydantic_settings import BaseSettings
from functools import lru_cache


class KnowledgeBaseConfig(BaseSettings):
    """Knowledge Base service configuration."""

    # Service info
    service_name: str = "knowledge-base"
    service_host: str = "0.0.0.0"
    service_port: int = 8004

    # Logging
    log_level: str = "INFO"
    json_logs: bool = True

    # Database
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_user: str = "postgres"
    postgres_password: str = "postgres"
    postgres_db: str = "chatbot_platform"

    # Qdrant
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "documents"

    # Embeddings
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_dimension: int = 384
    embedding_device: str = "cpu"

    # Chunking
    chunk_size: int = 500
    chunk_overlap: int = 50

    # Search
    default_search_k: int = 5
    default_score_threshold: float = 0.7

    @property
    def postgres_url(self) -> str:
        return f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"

    model_config = {
        "env_file": ".env",
        "case_sensitive": False,
        "extra": "ignore",
    }


@lru_cache
def get_config() -> KnowledgeBaseConfig:
    """Get cached configuration."""
    return KnowledgeBaseConfig()


config = get_config()
