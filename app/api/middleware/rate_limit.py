"""
NEON — Redis-Backed Fixed Window Rate Limiter
Limits requests per tenant_id using a fixed window counter in Redis.
"""

from __future__ import annotations

import os
import logging

from fastapi import Depends, HTTPException, status, Request
import redis.asyncio as aioredis

from app.api.middleware.auth import require_api_key, TenantContext

logger = logging.getLogger("neon.rate_limit")

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

MAX_REQUESTS: int = int(os.getenv("NEON_RATE_LIMIT_MAX", "50"))
WINDOW_SECONDS: int = int(os.getenv("NEON_RATE_LIMIT_WINDOW", "60"))


# ---------------------------------------------------------------------------
# Rate Limiter Dependency
# ---------------------------------------------------------------------------


async def check_rate_limit(
    request: Request,
    tenant: TenantContext = Depends(require_api_key),
) -> TenantContext:
    """
    FastAPI dependency that enforces a fixed-window rate limit per tenant.

    Uses Redis INCR + EXPIRE for atomic, race-safe counting.
    Injects ``X-RateLimit-*`` headers into the response for client visibility.

    Returns
    -------
    TenantContext
        The authenticated tenant (pass-through from auth).

    Raises
    ------
    HTTPException 429
        If the tenant exceeds ``MAX_REQUESTS`` within ``WINDOW_SECONDS``.
    """
    # Lazy import to avoid circular dependency at module load time
    from app.api.routes.proxy import get_redis

    redis: aioredis.Redis = await get_redis()
    key = f"neon:ratelimit:{tenant.tenant_id}:{_current_window()}"

    # Atomic increment
    current = await redis.incr(key)

    # Set expiry only on the first request of the window
    if current == 1:
        await redis.expire(key, WINDOW_SECONDS)

    # Retrieve TTL for headers
    ttl = await redis.ttl(key)
    remaining = max(0, MAX_REQUESTS - current)

    # Attach rate limit info to request state for response headers
    request.state.rate_limit_limit = MAX_REQUESTS
    request.state.rate_limit_remaining = remaining
    request.state.rate_limit_reset = ttl if ttl > 0 else WINDOW_SECONDS

    if current > MAX_REQUESTS:
        logger.warning(
            "Rate limit exceeded: tenant=%s count=%d/%d window=%ds",
            tenant.tenant_id,
            current,
            MAX_REQUESTS,
            WINDOW_SECONDS,
        )
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                f"Rate limit exceeded. Max {MAX_REQUESTS} requests "
                f"per {WINDOW_SECONDS}s. Retry after {ttl}s."
            ),
            headers={
                "X-RateLimit-Limit": str(MAX_REQUESTS),
                "X-RateLimit-Remaining": "0",
                "X-RateLimit-Reset": str(ttl),
                "Retry-After": str(ttl),
            },
        )

    logger.debug(
        "Rate limit OK: tenant=%s count=%d/%d",
        tenant.tenant_id,
        current,
        MAX_REQUESTS,
    )

    return tenant


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _current_window() -> int:
    """Return the current fixed-window bucket identifier (epoch // window)."""
    import time
    return int(time.time()) // WINDOW_SECONDS
