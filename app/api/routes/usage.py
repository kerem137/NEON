"""
NEON — /v1/usage Read-Only Endpoint
Usage metrics retrieval for the authenticated tenant.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.models.usage import UsageRecord
from app.api.middleware.auth import require_api_key, TenantContext

logger = logging.getLogger("neon.usage")

router = APIRouter(prefix="/v1", tags=["usage"])


# ---------------------------------------------------------------------------
# Response schemas
# ---------------------------------------------------------------------------


class UsageItem(BaseModel):
    """Single billing-month usage record."""

    tenant_id: str
    billing_month: str
    api_calls: int
    bytes_processed: int
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int = 0
    pii_entities_masked: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class UsageSummary(BaseModel):
    """Aggregated usage response."""

    tenant_id: str
    records: list[UsageItem]
    total_api_calls: int
    total_bytes_processed: int
    total_tokens: int


# ---------------------------------------------------------------------------
# GET /v1/usage
# ---------------------------------------------------------------------------


@router.get(
    "/usage",
    response_model=UsageSummary,
    summary="Retrieve usage metrics for the authenticated tenant",
)
async def get_usage(
    tenant: TenantContext = Depends(require_api_key),
    db: AsyncSession = Depends(get_session),
    billing_month: Optional[str] = Query(
        default=None,
        description="Filter by specific billing month (YYYY-MM format)",
        pattern=r"^\d{4}-\d{2}$",
    ),
    limit: int = Query(
        default=12,
        ge=1,
        le=60,
        description="Number of most recent billing months to return",
    ),
) -> UsageSummary:
    """
    Fetch :class:`UsageRecord` metrics for the authenticated tenant.

    Returns individual monthly records plus rolled-up totals.
    If ``billing_month`` is provided, returns only that month's data.
    Otherwise returns the most recent ``limit`` months.
    """
    stmt = (
        select(UsageRecord)
        .where(UsageRecord.tenant_id == tenant.tenant_id)
        .order_by(desc(UsageRecord.billing_month))
    )

    if billing_month:
        stmt = stmt.where(UsageRecord.billing_month == billing_month)
    else:
        stmt = stmt.limit(limit)

    rows = (await db.execute(stmt)).scalars().all()

    # ---- Build response items with computed total_tokens --------------------
    items: list[UsageItem] = []
    total_api_calls = 0
    total_bytes = 0
    total_tokens = 0

    for row in rows:
        row_total_tokens = row.prompt_tokens + row.completion_tokens
        items.append(
            UsageItem(
                tenant_id=row.tenant_id,
                billing_month=row.billing_month,
                api_calls=row.api_calls,
                bytes_processed=row.bytes_processed,
                prompt_tokens=row.prompt_tokens,
                completion_tokens=row.completion_tokens,
                total_tokens=row_total_tokens,
                pii_entities_masked=row.pii_entities_masked,
                created_at=row.created_at,
                updated_at=row.updated_at,
            )
        )
        total_api_calls += row.api_calls
        total_bytes += row.bytes_processed
        total_tokens += row_total_tokens

    logger.info(
        "Usage query: tenant=%s months=%d total_calls=%d",
        tenant.tenant_id,
        len(items),
        total_api_calls,
    )

    return UsageSummary(
        tenant_id=tenant.tenant_id,
        records=items,
        total_api_calls=total_api_calls,
        total_bytes_processed=total_bytes,
        total_tokens=total_tokens,
    )
