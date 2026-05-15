"""
NEON — AuditLog ORM Model
Immutable, append-only audit trail for every proxied request.
Stores PII entity metadata as JSONB for flexible querying.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    String,
    Integer,
    DateTime,
    Text,
    Index,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class AuditLog(Base):
    """
    Append-only audit record created for every ``/v1/chat`` request
    that passes through the NEON proxy.

    Columns
    -------
    id : UUID
        Primary key (server-generated UUIDv4).
    user_id : str
        Identifier of the requesting user.
    session_id : str
        NEON masking session ID for this request cycle.
    timestamp : datetime
        UTC timestamp when the request was received.
    endpoint : str
        API endpoint that was invoked (e.g. ``/v1/chat``).
    method : str
        HTTP method (e.g. ``POST``).
    status_code : int
        HTTP response status code returned to the client.
    status : str
        Human-readable outcome (``success``, ``error``, ``rate_limited``).
    pii_entities_detected : dict
        JSONB blob containing the list of detected entity metadata
        (type, score, pseudonym — never the original PII values).
    entity_count : int
        Total number of PII entities detected in the request.
    llm_model : str | None
        Model identifier used for the LLM completion.
    latency_ms : float | None
        Total end-to-end proxy latency in milliseconds.
    error_detail : str | None
        Error message if the request failed.
    """

    __tablename__ = "audit_logs"

    # -- Primary key ---------------------------------------------------------
    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    # -- Core fields ---------------------------------------------------------
    user_id: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
        index=True,
    )
    session_id: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
    )
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        index=True,
    )
    endpoint: Mapped[str] = mapped_column(
        String(256),
        nullable=False,
        default="/v1/chat",
    )
    method: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
        default="POST",
    )

    # -- Outcome -------------------------------------------------------------
    status_code: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=200,
    )
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="success",
        index=True,
    )

    # -- PII metadata (never raw PII values) ---------------------------------
    pii_entities_detected: Mapped[dict] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
    )
    entity_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    # -- Optional enrichment -------------------------------------------------
    llm_model: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
    )
    latency_ms: Mapped[float | None] = mapped_column(
        nullable=True,
    )
    error_detail: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    # -- Composite indexes for dashboard queries -----------------------------
    __table_args__ = (
        Index("ix_audit_user_ts", "user_id", "timestamp"),
        Index("ix_audit_status_ts", "status", "timestamp"),
    )

    def __repr__(self) -> str:
        return (
            f"<AuditLog id={self.id!s:.8} user={self.user_id} "
            f"status={self.status} entities={self.entity_count}>"
        )
