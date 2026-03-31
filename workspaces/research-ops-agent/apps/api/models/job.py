"""ORM model: Job — durable background job queue.

Each job references a ResearchRun and drives its execution.
A single worker instance polls this table for QUEUED jobs
and uses an optimistic-lease strategy to prevent duplicate execution.

Job lifecycle
-------------
QUEUED  ─► RUNNING  ─► SUCCEEDED
                   └──► FAILED   (retry_count < max_retries → back to QUEUED)
                   └──► CANCELLED
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from apps.api.database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Job(Base):
    __tablename__ = "jobs"

    # ── Identity ──────────────────────────────────────────
    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )

    # ── Classification ────────────────────────────────────
    # Registered job types: RESEARCH_RUN
    job_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    # JSON-encoded arguments for the handler
    payload_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")

    # ── State machine ─────────────────────────────────────
    # QUEUED | RUNNING | SUCCEEDED | FAILED | CANCELLED
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="QUEUED", index=True
    )

    # ── Retry ─────────────────────────────────────────────
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_retries: Mapped[int] = mapped_column(Integer, nullable=False, default=3)

    # ── Lease / heartbeat ─────────────────────────────────
    # Worker sets this to now() + lease_seconds when it claims the job.
    # A stale lease (< now()) makes the job available to be re-claimed.
    lease_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Worker updates this periodically to signal liveness.
    heartbeat_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # ── Error ─────────────────────────────────────────────
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    # ── Timestamps ────────────────────────────────────────
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now, onupdate=_now
    )

    def __repr__(self) -> str:
        return f"<Job id={self.id!r} type={self.job_type!r} status={self.status!r}>"
