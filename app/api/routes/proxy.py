"""
NEON — /v1/chat Proxy Route
Full intercept → mask → LLM forward → unmask → respond pipeline.
Secured via API key auth; audit and usage logged as background tasks.
"""

from __future__ import annotations

import time
import logging
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
import redis.asyncio as aioredis

from app.schemas.chat import (
    PromptRequest,
    PromptResponse,
    ErrorResponse,
    LLMUsage,
)
from app.core.masker import mask_prompt
from app.core.unmasker import unmask_response, delete_session, SessionExpiredError
from app.core.llm_client import (
    LLMClient,
    LLMClientError,
    LLMAuthenticationError,
    LLMRateLimitError,
)
from app.core.tasks import log_audit_and_usage
from app.core.cache import get_cached_response, set_cached_response
from app.api.middleware.auth import TenantContext
from app.api.middleware.rate_limit import check_rate_limit

logger = logging.getLogger("neon.proxy")

router = APIRouter(prefix="/v1", tags=["proxy"])

# ---------------------------------------------------------------------------
# Dependency: Redis connection
# ---------------------------------------------------------------------------

_redis_pool: aioredis.Redis | None = None


async def get_redis() -> aioredis.Redis:
    """
    Return the shared async Redis connection pool.
    Must be initialised at application startup via :func:`init_redis`.
    """
    if _redis_pool is None:
        raise RuntimeError(
            "Redis pool not initialised. Call init_redis() during app startup."
        )
    return _redis_pool


async def init_redis(url: str = "redis://localhost:6379/0") -> None:
    """Initialise the module-level Redis connection pool."""
    global _redis_pool
    _redis_pool = aioredis.from_url(
        url,
        encoding="utf-8",
        decode_responses=True,
        max_connections=50,
    )
    # Verify connectivity
    await _redis_pool.ping()
    logger.info("Redis connection pool initialised: %s", url)


async def close_redis() -> None:
    """Gracefully close the Redis connection pool."""
    global _redis_pool
    if _redis_pool:
        await _redis_pool.aclose()
        _redis_pool = None
        logger.info("Redis connection pool closed.")


# ---------------------------------------------------------------------------
# POST /v1/chat
# ---------------------------------------------------------------------------


@router.post(
    "/chat",
    response_model=PromptResponse,
    responses={
        401: {"model": ErrorResponse, "description": "Invalid or missing API key"},
        429: {"model": ErrorResponse, "description": "Rate limit exceeded"},
        502: {"model": ErrorResponse, "description": "LLM upstream error"},
        503: {"model": ErrorResponse, "description": "Service dependency unavailable"},
    },
    summary="Proxy a chat prompt through NEON's PII masking pipeline",
)
async def chat_proxy(
    body: PromptRequest,
    background_tasks: BackgroundTasks,
    tenant: TenantContext = Depends(check_rate_limit),
    redis: aioredis.Redis = Depends(get_redis),
) -> PromptResponse:
    """
    End-to-end proxy pipeline:

    1. **Rate Limit** — Enforce per-tenant request quota.
    2. **Mask** — Detect PII in the user prompt and replace with pseudonyms.
    3. **Cache Check** — Return cached LLM response if available.
    4. **Forward** — Send masked prompt to the external LLM API.
    5. **Cache Store** — Store the LLM response for future hits.
    6. **Unmask** — Restore original PII values in the LLM response.
    7. **Cleanup** — Delete the Redis mapping immediately after use.
    8. **Log** — Enqueue audit + usage write as a background task.
    """
    t0 = time.perf_counter()

    # ---- Step 1: Mask PII --------------------------------------------------
    try:
        mask_result = await mask_prompt(
            text=body.prompt,
            redis=redis,
            session_id=body.session_id,
        )
    except Exception as exc:
        logger.exception("Masking failed for user=%s", body.user_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"PII masking error: {exc}",
        )

    session_id: str = mask_result["session_id"]
    masked_text: str = mask_result["masked_text"]
    entity_count: int = mask_result["entity_count"]

    logger.info(
        "Masked %d entities for user=%s session=%s",
        entity_count,
        body.user_id,
        session_id,
    )

    # ---- Step 2: Check semantic cache --------------------------------------
    cache_hit = False
    llm_result = await get_cached_response(
        redis,
        masked_prompt=masked_text,
        model=body.model,
        system_prompt=body.system_prompt,
        temperature=body.temperature,
    )

    if llm_result is not None:
        cache_hit = True
        logger.info("Cache HIT for session=%s", session_id)
    else:
        # ---- Step 3: Forward to LLM ----------------------------------------
        try:
            async with LLMClient() as llm:
                llm_result = await llm.chat_completion(
                    masked_prompt=masked_text,
                    model=body.model,
                    system_prompt=body.system_prompt,
                    temperature=body.temperature,
                    max_tokens=body.max_tokens,
                )
        except LLMAuthenticationError as exc:
            logger.error("LLM auth failure: %s", exc)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="LLM authentication error. Check NEON_LLM_API_KEY.",
            )
        except LLMRateLimitError as exc:
            logger.warning("LLM rate-limited: %s", exc)
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Upstream LLM rate limit reached. Retry later.",
            )
        except LLMClientError as exc:
            logger.error("LLM client error: %s (status=%s)", exc, exc.status_code)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"LLM upstream error: {exc}",
            )

        # ---- Step 4: Store in cache ----------------------------------------
        await set_cached_response(
            redis,
            llm_result,
            masked_prompt=masked_text,
            model=body.model,
            system_prompt=body.system_prompt,
            temperature=body.temperature,
        )

    llm_content: str = llm_result["content"]
    llm_model: str = llm_result["model"]
    llm_usage: dict[str, int] = llm_result["usage"]

    # ---- Step 3: Unmask PII in LLM response --------------------------------
    try:
        unmask_result = await unmask_response(
            masked_text=llm_content,
            session_id=session_id,
            redis=redis,
        )
    except SessionExpiredError:
        logger.warning("Session %s expired before unmasking", session_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Session mapping expired. The request took too long.",
        )
    except Exception as exc:
        logger.exception("Unmasking failed for session=%s", session_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"PII unmasking error: {exc}",
        )

    # ---- Step 4: Cleanup session mapping -----------------------------------
    await delete_session(session_id, redis)

    elapsed_ms = (time.perf_counter() - t0) * 1000
    logger.info(
        "Proxy complete: tenant=%s session=%s user=%s latency=%.1fms entities=%d cached=%s",
        tenant.tenant_id,
        session_id,
        body.user_id,
        elapsed_ms,
        entity_count,
        cache_hit,
    )

    # ---- Step 5: Enqueue background audit + usage logging ------------------
    # Safe entity metadata for audit (never log original PII values)
    safe_entities = [
        {"type": e["type"], "score": e["score"], "pseudonym": e["pseudonym"]}
        for e in mask_result.get("entities_detected", [])
    ]

    background_tasks.add_task(
        log_audit_and_usage,
        tenant_id=tenant.tenant_id,
        user_id=body.user_id,
        session_id=session_id,
        endpoint="/v1/chat",
        method="POST",
        status_code=200,
        status_label="success",
        pii_entities_detected=safe_entities,
        entity_count=entity_count,
        llm_model=llm_model,
        latency_ms=elapsed_ms,
        bytes_processed=len(body.prompt.encode("utf-8")),
        prompt_tokens=llm_usage.get("prompt_tokens", 0),
        completion_tokens=llm_usage.get("completion_tokens", 0),
    )

    # ---- Build response ----------------------------------------------------
    return PromptResponse(
        session_id=session_id,
        response=unmask_result["unmasked_text"],
        model=llm_model,
        usage=LLMUsage(**llm_usage),
        entities_detected=entity_count,
        replacements_made=unmask_result["replacements_made"],
    )
