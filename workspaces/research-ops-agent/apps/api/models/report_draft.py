"""ORM model: ReportDraft — a versioned research report for a run.

Multiple drafts may exist for one run (e.g., after a request_rerun).
The latest draft (highest version number) is the authoritative one.

Status lifecycle:
  DRAFT → APPROVED   (via review action=approve)
  DRAFT → REJECTED   (via review action=reject)
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from apps.api.database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class ReportDraft(Base):
    __tablename__ = "report_drafts"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    run_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)

    # ── Versioning ────────────────────────────────────────
    # Starts at 1; increment whenever a new draft is created for the same run.
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    # ── Content ───────────────────────────────────────────
    # Markdown string with inline citations [1], [2], ... and ## References section.
    content_markdown: Mapped[str] = mapped_column(Text, nullable=False)

    # ── Review state ──────────────────────────────────────
    # DRAFT | APPROVED | REJECTED
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="DRAFT")
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )

    def __repr__(self) -> str:
        return (
            f"<ReportDraft id={self.id!r} run={self.run_id!r} "
            f"v={self.version} status={self.status!r}>"
        )
