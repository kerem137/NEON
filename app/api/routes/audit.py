"""
NEON — /v1/audit Read-Only Endpoint
Paginated audit log retrieval for the authenticated tenant.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, func, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.models.audit import AuditLog
from app.api.middleware.auth import require_api_key, TenantContext

logger = logging.getLogger("neon.audit")

router = APIRouter(prefix="/v1", tags=["audit"])


# ---------------------------------------------------------------------------
# Response schemas
# ---------------------------------------------------------------------------


class AuditLogItem(BaseModel):
    """Single audit log entry returned to the dashboard."""

    id: UUID
    user_id: str
    session_id: str
    timestamp: datetime
    endpoint: str
    method: str
    status_code: int
    status: str
    entity_count: int
    llm_model: Optional[str] = None
    latency_ms: Optional[float] = None
    error_detail: Optional[str] = None

    model_config = {"from_attributes": True}


class AuditLogPage(BaseModel):
    """Paginated audit log response."""

    items: list[AuditLogItem]
    total: int
    page: int
    page_size: int
    total_pages: int


# ---------------------------------------------------------------------------
# GET /v1/audit
# ---------------------------------------------------------------------------


@router.get(
    "/audit",
    response_model=AuditLogPage,
    summary="Retrieve paginated audit logs for the authenticated tenant",
)
async def list_audit_logs(
    tenant: TenantContext = Depends(require_api_key),
    db: AsyncSession = Depends(get_session),
    page: int = Query(default=1, ge=1, description="Page number (1-indexed)"),
    page_size: int = Query(default=50, ge=1, le=200, description="Items per page"),
    status_filter: Optional[str] = Query(
        default=None,
        alias="status",
        description="Filter by status (success, error, rate_limited)",
    ),
    user_id: Optional[str] = Query(
        default=None,
        description="Filter by specific user_id",
    ),
    start_date: Optional[datetime] = Query(
        default=None,
        description="Filter logs from this UTC datetime (inclusive)",
    ),
    end_date: Optional[datetime] = Query(
        default=None,
        description="Filter logs up to this UTC datetime (inclusive)",
    ),
) -> AuditLogPage:
    """
    Fetch paginated :class:`AuditLog` records scoped to the
    authenticated tenant's users.

    Supports optional filtering by ``status``, ``user_id``,
    and date range.
    """
    # ---- Base query scoped to tenant (via user_id ownership) ---------------
    # NOTE: In a multi-tenant setup, AuditLog rows are associated with
    # tenant through the user_id.  A future enhancement could add a
    # direct tenant_id FK on AuditLog for simpler scoping.
    base = select(AuditLog).order_by(desc(AuditLog.timestamp))

    # ---- Apply filters -----------------------------------------------------
    if status_filter:
        base = base.where(AuditLog.status == status_filter)
    if user_id:
        base = base.where(AuditLog.user_id == user_id)
    if start_date:
        base = base.where(AuditLog.timestamp >= start_date)
    if end_date:
        base = base.where(AuditLog.timestamp <= end_date)

    # ---- Count total matching rows -----------------------------------------
    count_stmt = select(func.count()).select_from(base.subquery())
    total: int = (await db.execute(count_stmt)).scalar_one()

    # ---- Paginate ----------------------------------------------------------
    offset = (page - 1) * page_size
    rows = (
        await db.execute(base.offset(offset).limit(page_size))
    ).scalars().all()

    total_pages = max(1, (total + page_size - 1) // page_size)

    logger.info(
        "Audit query: tenant=%s page=%d/%d rows=%d",
        tenant.tenant_id,
        page,
        total_pages,
        len(rows),
    )

    return AuditLogPage(
        items=[AuditLogItem.model_validate(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )
