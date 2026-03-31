"""ORM model: EvidenceItem — a single evidence record gathered during a run.

Evidence items are written by the worker after the LangGraph graph completes.
Each item maps an evidence candidate (from a connector) to a persistent row.

The citation index used in report drafts is the 1-based position of the
item in the ordered list returned by ``EvidenceRepository.list_for_run()``.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from apps.api.database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class EvidenceItem(Base):
    __tablename__ = "evidence_items"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    run_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)

    # ── Provenance ────────────────────────────────────────
    # web_search | file_search | mock
    source_type: Mapped[str] = mapped_column(String(64), nullable=False)
    source_uri: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    excerpt: Mapped[str] = mapped_column(Text, nullable=False)

    # ── Scoring ───────────────────────────────────────────
    score: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)
    domain: Mapped[str] = mapped_column(String(256), nullable=False, default="")

    # ── Extra metadata ────────────────────────────────────
    metadata_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")

    retrieved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )

    def __repr__(self) -> str:
        return f"<EvidenceItem id={self.id!r} run={self.run_id!r} source={self.source_type!r}>"
