"""
database.py — Async SQLAlchemy engine + session factory.
Uses asyncpg driver for PostgreSQL.
"""

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from app.config import settings


# Async engine — handles connection pooling automatically
engine = create_async_engine(
    settings.database_url,
    echo=(settings.app_env == "development"),  # SQL logging in dev
    pool_size=10,
    max_overflow=20,
    pool_pre_ping=True,  # test connection health before use
)

# Session factory — use this to create DB sessions
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,  # prevent lazy loading issues after commit
)


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy models."""
    pass


async def get_db() -> AsyncSession:
    """
    FastAPI dependency — yields an async DB session.
    Automatically closes session after request.
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def create_tables():
    """Create all tables on startup (dev use only — use Alembic in production)."""
    async with engine.begin() as conn:
        from app.models import Base as ModelBase
        await conn.run_sync(ModelBase.metadata.create_all)
