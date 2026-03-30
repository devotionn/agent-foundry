"""ORM model: jobs — durable task queue table.

Every unit of background work (AGENT_RUN, INGEST) is persisted here before
execution begins.  The worker polls this table, claims jobs with a lease, and
updates status on completion or failure.

Status transitions
──────────────────
  QUEUED  → RUNNING → SUCCEEDED
  QUEUED  → RUNNING → QUEUED     (retry, retry_count < max_retries)
  QUEUED  → RUNNING → DEAD       (exhausted retries)
  RUNNING → QUEUED               (lease expired; worker crashed or stalled)
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _uuid4() -> str:
    return str(uuid.uuid4())


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid4)

    # ── Job type + payload ────────────────────────────────
    # AGENT_RUN | INGEST
    job_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    # JSON-encoded dict passed verbatim to the handler function
    payload: Mapped[str] = mapped_column(Text, nullable=False)

    # ── Status ────────────────────────────────────────────
    # QUEUED | RUNNING | SUCCEEDED | FAILED | DEAD
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="QUEUED", index=True
    )

    # ── Idempotency ───────────────────────────────────────
    # Optional unique key — enqueue() skips insertion if this key already exists.
    idempotency_key: Mapped[str | None] = mapped_column(
        String(256), nullable=True, unique=True, index=True
    )

    # ── Retry tracking ────────────────────────────────────
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_retries: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    # ── Lease (heartbeat) ─────────────────────────────────
    # Set to now()+lease_seconds when status transitions to RUNNING.
    # Workers periodically UPDATE this to prevent expiry.
    # If a worker crashes, the lease expires and another worker re-claims the job.
    lease_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # ── Timestamps ────────────────────────────────────────
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now, index=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )

    def __repr__(self) -> str:
        return (
            f"<Job id={self.id!r} type={self.job_type!r} "
            f"status={self.status!r} retry={self.retry_count}/{self.max_retries}>"
        )
