"""
NEON — UsageRecord ORM Model
Tracks aggregated API usage per tenant for billing, quotas,
and the admin dashboard usage analytics.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    String,
    Integer,
    BigInteger,
    DateTime,
    UniqueConstraint,
    Index,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class UsageRecord(Base):
    """
    Monthly aggregated usage per tenant.

    A new row is created (or upserted) for each ``(tenant_id, billing_month)``
    combination.  Counters are atomically incremented via SQL expressions
    to avoid race conditions under concurrent load.

    Columns
    -------
    id : UUID
        Primary key.
    tenant_id : str
        Organisation / tenant identifier.
    billing_month : str
        ISO-formatted month string, e.g. ``"2026-03"``.
    api_calls : int
        Total number of proxied requests in the billing period.
    bytes_processed : int
        Cumulative bytes of user prompts processed (pre-masking).
    prompt_tokens : int
        Total prompt tokens consumed across all LLM calls.
    completion_tokens : int
        Total completion tokens returned by the LLM.
    pii_entities_masked : int
        Total PII entities detected and masked.
    created_at : datetime
        UTC timestamp when this record was first created.
    updated_at : datetime
        UTC timestamp of the last counter update.
    """

    __tablename__ = "usage_records"

    # -- Primary key ---------------------------------------------------------
    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    # -- Tenant & period -----------------------------------------------------
    tenant_id: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
        index=True,
    )
    billing_month: Mapped[str] = mapped_column(
        String(7),  # "YYYY-MM"
        nullable=False,
        index=True,
    )

    # -- Counters ------------------------------------------------------------
    api_calls: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )
    bytes_processed: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        default=0,
    )
    prompt_tokens: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        default=0,
    )
    completion_tokens: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        default=0,
    )
    pii_entities_masked: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    # -- Timestamps ----------------------------------------------------------
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    # -- Constraints & indexes -----------------------------------------------
    __table_args__ = (
        UniqueConstraint("tenant_id", "billing_month", name="uq_tenant_month"),
        Index("ix_usage_tenant_month", "tenant_id", "billing_month"),
    )

    def __repr__(self) -> str:
        return (
            f"<UsageRecord tenant={self.tenant_id} month={self.billing_month} "
            f"calls={self.api_calls} bytes={self.bytes_processed}>"
        )
