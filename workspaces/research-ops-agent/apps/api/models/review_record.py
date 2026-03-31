"""ORM model: ReviewRecord — an immutable record of a review action.

Each time an operator approves, rejects, or requests a rerun,
one ReviewRecord is appended.  Records are never updated or deleted.

action values:
  approve       — operator accepts the report draft
  reject        — operator rejects the report (run marked FAILED)
  request_rerun — operator requests a new run from scratch
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from apps.api.database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class ReviewRecord(Base):
    __tablename__ = "review_records"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    run_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)

    # draft_id references the ReportDraft that was reviewed (nullable because
    # review can happen even before a draft exists in edge cases)
    draft_id: Mapped[str | None] = mapped_column(String(36), nullable=True)

    # ── Action ────────────────────────────────────────────
    # approve | reject | request_rerun
    action: Mapped[str] = mapped_column(String(64), nullable=False, index=True)

    reviewer: Mapped[str] = mapped_column(String(256), nullable=False, default="operator")

    # Mandatory for reject / request_rerun; optional for approve.
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    # If action=request_rerun, a new run is created — store its ID here.
    new_run_id: Mapped[str | None] = mapped_column(String(36), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )

    def __repr__(self) -> str:
        return (
            f"<ReviewRecord id={self.id!r} run={self.run_id!r} "
            f"action={self.action!r} by={self.reviewer!r}>"
        )
