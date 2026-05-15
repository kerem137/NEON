"""
NEON — Semantic Response Cache
Caches LLM responses keyed by SHA-256 of the masked prompt + model.
Dramatically reduces cost and latency for repeated or similar queries.
"""

from __future__ import annotations

import os
import json
import hashlib
import logging
from typing import Any, Optional

import redis.asyncio as aioredis

logger = logging.getLogger("neon.cache")

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

CACHE_TTL: int = int(os.getenv("NEON_CACHE_TTL", str(24 * 3600)))  # 24 hours
CACHE_ENABLED: bool = os.getenv("NEON_CACHE_ENABLED", "true").lower() == "true"
CACHE_PREFIX: str = "neon:cache:llm:"


# ---------------------------------------------------------------------------
# Cache Key Generation
# ---------------------------------------------------------------------------


def _cache_key(
    masked_prompt: str,
    model: str,
    system_prompt: Optional[str] = None,
    temperature: float = 0.7,
) -> str:
    """
    Generate a deterministic SHA-256 cache key from the masked prompt
    and model parameters.

    Includes temperature and system_prompt in the hash so different
    configurations don't collide.
    """
    payload = json.dumps(
        {
            "prompt": masked_prompt,
            "model": model,
            "system_prompt": system_prompt or "",
            "temperature": round(temperature, 2),
        },
        sort_keys=True,
        ensure_ascii=True,
    )
    digest = hashlib.sha256(payload.encode()).hexdigest()
    return f"{CACHE_PREFIX}{digest}"


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


async def get_cached_response(
    redis: aioredis.Redis,
    *,
    masked_prompt: str,
    model: str,
    system_prompt: Optional[str] = None,
    temperature: float = 0.7,
) -> Optional[dict[str, Any]]:
    """
    Look up a cached LLM response for the given masked prompt.

    Returns
    -------
    dict | None
        The cached LLM result dict if found, else ``None``.
        Structure matches :meth:`LLMClient.chat_completion` output::

            {
                "content": str,
                "model": str,
                "usage": {"prompt_tokens": int, ...},
                "finish_reason": str,
                "cached": True,
            }
    """
    if not CACHE_ENABLED:
        return None

    key = _cache_key(masked_prompt, model, system_prompt, temperature)

    try:
        raw = await redis.get(key)
    except Exception:
        logger.warning("Cache read failed for key=%s", key[:40])
        return None

    if raw is None:
        logger.debug("Cache MISS: %s", key[:40])
        return None

    logger.info("Cache HIT: %s", key[:40])

    try:
        cached = json.loads(raw)
        cached["cached"] = True
        return cached
    except (json.JSONDecodeError, TypeError):
        logger.warning("Corrupt cache entry, ignoring: %s", key[:40])
        return None


async def set_cached_response(
    redis: aioredis.Redis,
    llm_result: dict[str, Any],
    *,
    masked_prompt: str,
    model: str,
    system_prompt: Optional[str] = None,
    temperature: float = 0.7,
    ttl: int = CACHE_TTL,
) -> None:
    """
    Store an LLM response in the cache with the configured TTL.

    Parameters
    ----------
    redis : aioredis.Redis
        Async Redis connection.
    llm_result : dict
        The response dict from :meth:`LLMClient.chat_completion`.
    masked_prompt : str
        The masked prompt that produced this response.
    model : str
        LLM model used.
    system_prompt : str | None
        System prompt used.
    temperature : float
        Temperature used.
    ttl : int
        Time-to-live in seconds (default: 24 hours).
    """
    if not CACHE_ENABLED:
        return

    key = _cache_key(masked_prompt, model, system_prompt, temperature)

    # Strip the "cached" flag before storing
    storable = {k: v for k, v in llm_result.items() if k != "cached"}

    try:
        await redis.set(key, json.dumps(storable), ex=ttl)
        logger.debug("Cache SET: %s (TTL=%ds)", key[:40], ttl)
    except Exception:
        logger.warning("Cache write failed for key=%s", key[:40])


async def invalidate_cache(
    redis: aioredis.Redis,
    *,
    masked_prompt: str,
    model: str,
    system_prompt: Optional[str] = None,
    temperature: float = 0.7,
) -> bool:
    """Explicitly remove a cached entry. Returns True if the key existed."""
    key = _cache_key(masked_prompt, model, system_prompt, temperature)
    result = await redis.delete(key)
    return result > 0
