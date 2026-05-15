"""
NEON — FastAPI Application Entrypoint
Configures CORS, lifecycle hooks (PostgreSQL + Redis), and all routers.
"""

from __future__ import annotations

import os
import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.db.session import init_db, close_db, create_tables
from app.api.routes.proxy import router as proxy_router, init_redis, close_redis
from app.api.routes.audit import router as audit_router
from app.api.routes.usage import router as usage_router
from app.api.routes.sanitize import router as sanitize_router

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

LOG_LEVEL: str = os.getenv("NEON_LOG_LEVEL", "INFO").upper()

logging.basicConfig(
    level=LOG_LEVEL,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
logger = logging.getLogger("neon")


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

DATABASE_URL: str = os.getenv(
    "NEON_DATABASE_URL",
    "postgresql+asyncpg://neon:neon@localhost:5432/neon",
)
REDIS_URL: str = os.getenv(
    "NEON_REDIS_URL",
    "redis://localhost:6379/0",
)
AUTO_CREATE_TABLES: bool = os.getenv(
    "NEON_AUTO_CREATE_TABLES", "true"
).lower() == "true"


# ---------------------------------------------------------------------------
# Lifespan (startup / shutdown)
# ---------------------------------------------------------------------------


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """
    Application lifespan context manager.

    **Startup**:
        - Initialise the async PostgreSQL engine + session factory.
        - Optionally create all ORM tables (dev convenience).
        - Initialise the async Redis connection pool.

    **Shutdown**:
        - Close Redis pool.
        - Dispose PostgreSQL engine.
    """
    # ---- Startup -----------------------------------------------------------
    logger.info("NEON starting up…")

    await init_db(DATABASE_URL)
    logger.info("PostgreSQL engine ready.")

    if AUTO_CREATE_TABLES:
        await create_tables()
        logger.info("Database tables verified/created.")

    await init_redis(REDIS_URL)
    logger.info("Redis pool ready.")

    logger.info("NEON is online. 🚀")

    yield

    # ---- Shutdown ----------------------------------------------------------
    logger.info("NEON shutting down…")

    await close_redis()
    logger.info("Redis pool closed.")

    await close_db()
    logger.info("PostgreSQL engine disposed.")

    logger.info("NEON shutdown complete.")


# ---------------------------------------------------------------------------
# Application Factory
# ---------------------------------------------------------------------------

app = FastAPI(
    title="NEON",
    description=(
        "Enterprise AI Proxy & Gateway — intercepts prompts, masks PII "
        "via NLP (Presidio), forwards to external LLMs, unmasks responses, "
        "and maintains a full GDPR/KVKK-compliant audit trail."
    ),
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# ---- CORS ------------------------------------------------------------------
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---- Routers ---------------------------------------------------------------
app.include_router(proxy_router)
app.include_router(audit_router)
app.include_router(usage_router)
app.include_router(sanitize_router)


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------


@app.get("/health", tags=["system"], summary="Liveness probe")
async def health_check() -> dict[str, str]:
    return {"status": "ok", "service": "neon"}
