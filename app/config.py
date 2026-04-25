"""
config.py — Central configuration using Pydantic Settings.
Reads from .env file automatically.
"""

from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # PostgreSQL
    database_url: str = "postgresql+asyncpg://postgres:password@localhost:5432/log_analyzer"
    sync_database_url: str = "postgresql://postgres:password@localhost:5432/log_analyzer"

    # Redis
    redis_url: str = "redis://localhost:6379"
    redis_ttl: int = 300  # seconds

    # Qdrant (Phase 4)
    qdrant_host: str = "localhost"
    qdrant_port: int = 6333
    qdrant_collection: str = "log_embeddings"

    # Embedding model (Phase 4)
    embedding_model: str = "all-MiniLM-L6-v2"

    # App
    app_env: str = "development"
    log_level: str = "INFO"

    class Config:
        env_file = ".env"
        extra = "ignore"


@lru_cache()
def get_settings() -> Settings:
    """Cached settings instance — only loaded once."""
    return Settings()


settings = get_settings()
