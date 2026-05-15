"""
NEON — Async PostgreSQL Session
Provides async engine, session factory, and declarative base
for all SQLAlchemy ORM models.
"""

from __future__ import annotations

import os
import logging
from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncAttrs,
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import AsyncAdaptedQueuePool

logger = logging.getLogger("neon.db")

# ---------------------------------------------------------------------------
# Configuration (env-driven)
# ---------------------------------------------------------------------------

DATABASE_URL: str = os.getenv(
    "NEON_DATABASE_URL",
    "postgresql+asyncpg://neon:neon@localhost:5432/neon",
)
DB_POOL_SIZE: int = int(os.getenv("NEON_DB_POOL_SIZE", "20"))
DB_MAX_OVERFLOW: int = int(os.getenv("NEON_DB_MAX_OVERFLOW", "10"))
DB_POOL_RECYCLE: int = int(os.getenv("NEON_DB_POOL_RECYCLE", "3600"))
DB_ECHO: bool = os.getenv("NEON_DB_ECHO", "false").lower() == "true"

# ---------------------------------------------------------------------------
# Declarative Base
# ---------------------------------------------------------------------------


class Base(AsyncAttrs, DeclarativeBase):
    """Base class for all NEON ORM models."""

    pass


# ---------------------------------------------------------------------------
# Engine & Session Factory
# ---------------------------------------------------------------------------

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def _build_engine(url: str | None = None) -> AsyncEngine:
    """Create a new async engine with connection pooling."""
    return create_async_engine(
        url or DATABASE_URL,
        poolclass=AsyncAdaptedQueuePool,
        pool_size=DB_POOL_SIZE,
        max_overflow=DB_MAX_OVERFLOW,
        pool_recycle=DB_POOL_RECYCLE,
        pool_pre_ping=True,
        echo=DB_ECHO,
    )


async def init_db(url: str | None = None) -> None:
    """
    Initialise the async engine and session factory.
    Call once during application startup.
    """
    global _engine, _session_factory

    _engine = _build_engine(url)
    _session_factory = async_sessionmaker(
        bind=_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    logger.info("Database engine initialised (pool_size=%d).", DB_POOL_SIZE)


async def close_db() -> None:
    """Dispose the engine and release all pooled connections."""
    global _engine, _session_factory

    if _engine:
        await _engine.dispose()
        _engine = None
        _session_factory = None
        logger.info("Database engine disposed.")


async def create_tables() -> None:
    """
    Create all tables declared on :class:`Base`.
    Intended for development / first-run bootstrapping;
    use Alembic migrations in production.
    """
    if _engine is None:
        raise RuntimeError("Database engine not initialised. Call init_db() first.")

    async with _engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("All tables created.")


# ---------------------------------------------------------------------------
# Dependency: Session generator (for FastAPI Depends)
# ---------------------------------------------------------------------------


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """
    Yield an async session scoped to a single request.
    Usage::

        @router.post("/example")
        async def handler(db: AsyncSession = Depends(get_session)):
            ...
    """
    if _session_factory is None:
        raise RuntimeError(
            "Session factory not initialised. Call init_db() during app startup."
        )

    async with _session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
