# ============================================================================
# NEON Backend — Multi-Stage Dockerfile
# Base: python:3.11-slim | Server: Uvicorn
# ============================================================================

# ---- Stage 1: Builder ------------------------------------------------------
FROM python:3.11-slim AS builder

WORKDIR /build

# Install build deps (gcc for some C extensions)
RUN apt-get update && \
    apt-get install -y --no-install-recommends gcc libpq-dev && \
    rm -rf /var/lib/apt/lists/*

COPY requirements.txt .

RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

# ---- Stage 2: Runtime ------------------------------------------------------
FROM python:3.11-slim AS runtime

LABEL maintainer="NEON Team"
LABEL description="NEON Enterprise AI Proxy — Backend API"

WORKDIR /app

# Minimal runtime deps
RUN apt-get update && \
    apt-get install -y --no-install-recommends libpq5 curl && \
    rm -rf /var/lib/apt/lists/* && \
    groupadd -r neon && useradd -r -g neon -s /sbin/nologin neon

# Copy installed packages from builder
COPY --from=builder /install /usr/local

# Copy application source
COPY app/ ./app/

# Non-root user
USER neon

# Runtime environment defaults
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    NEON_DATABASE_URL="postgresql+asyncpg://neon:neon@db:5432/neon" \
    NEON_REDIS_URL="redis://cache:6379/0" \
    NEON_LOG_LEVEL="INFO" \
    NEON_LLM_DEFAULT_MODEL="gemini-2.5-flash" \
    NEON_RATE_LIMIT_MAX="50" \
    NEON_RATE_LIMIT_WINDOW="60" \
    NEON_CACHE_TTL="86400" \
    NEON_AUTO_CREATE_TABLES="true"

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "4", "--log-level", "info"]
