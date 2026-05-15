"""
NEON — Background Audit & Usage Tasks
Async functions designed to run as FastAPI BackgroundTasks
so they never block the response to the client.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import _session_factory
from app.models.audit import AuditLog
from app.models.usage import UsageRecord

logger = logging.getLogger("neon.tasks")


# ---------------------------------------------------------------------------
# Public API — called from BackgroundTasks
# ---------------------------------------------------------------------------


async def log_audit_and_usage(
    *,
    tenant_id: str,
    user_id: str,
    session_id: str,
    endpoint: str = "/v1/chat",
    method: str = "POST",
    status_code: int = 200,
    status_label: str = "success",
    pii_entities_detected: list[dict] | None = None,
    entity_count: int = 0,
    llm_model: str | None = None,
    latency_ms: float | None = None,
    bytes_processed: int = 0,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    error_detail: str | None = None,
) -> None:
    """
    Insert an :class:`AuditLog` row and upsert counters on
    :class:`UsageRecord` for the current billing month.

    This function creates its own session directly from the session
    factory (not the FastAPI dependency generator) to avoid lifecycle
    issues with background tasks running after the request scope ends.
    """
    if _session_factory is None:
        logger.error("Session factory not initialised — skipping audit write.")
        return

    now = datetime.now(timezone.utc)
    billing_month = now.strftime("%Y-%m")

    # Create a standalone session — NOT via the request-scoped generator
    session: AsyncSession = _session_factory()

    try:
        # ---- 1. Insert audit log ------------------------------------------
        audit = AuditLog(
            user_id=user_id,
            session_id=session_id,
            timestamp=now,
            endpoint=endpoint,
            method=method,
            status_code=status_code,
            status=status_label,
            pii_entities_detected=pii_entities_detected or [],
            entity_count=entity_count,
            llm_model=llm_model,
            latency_ms=latency_ms,
            error_detail=error_detail,
        )
        session.add(audit)

        # ---- 2. Upsert usage record --------------------------------------
        stmt = pg_insert(UsageRecord).values(
            tenant_id=tenant_id,
            billing_month=billing_month,
            api_calls=1,
            bytes_processed=bytes_processed,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            pii_entities_masked=entity_count,
            created_at=now,
            updated_at=now,
        )
        stmt = stmt.on_conflict_on_constraint("uq_tenant_month").do_update(
            set_={
                "api_calls": UsageRecord.api_calls + 1,
                "bytes_processed": UsageRecord.bytes_processed + bytes_processed,
                "prompt_tokens": UsageRecord.prompt_tokens + prompt_tokens,
                "completion_tokens": UsageRecord.completion_tokens + completion_tokens,
                "pii_entities_masked": UsageRecord.pii_entities_masked + entity_count,
                "updated_at": now,
            }
        )
        await session.execute(stmt)

        # ---- 3. Commit explicitly -----------------------------------------
        await session.commit()
        logger.info(
            "Audit+usage logged: tenant=%s user=%s session=%s entities=%d",
            tenant_id,
            user_id,
            session_id,
            entity_count,
        )

    except Exception:
        await session.rollback()
        logger.exception(
            "Failed to log audit/usage: tenant=%s session=%s",
            tenant_id,
            session_id,
        )
    finally:
        await session.close()
