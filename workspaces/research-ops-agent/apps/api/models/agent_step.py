"""ORM model: AgentStep — per-node execution log.

One row is written for every LangGraph node that executes during a run.
This gives operators a live, queryable execution trace without
parsing unstructured logs.

Status values: RUNNING | SUCCEEDED | SKIPPED | FAILED
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from apps.api.database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class AgentStep(Base):
    __tablename__ = "agent_steps"

    # ── Identity ──────────────────────────────────────────
    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    run_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)

    # ── Step identity ─────────────────────────────────────
    # Matches the LangGraph node name: ingest_brief | plan_research |
    # gather_context | synthesize_report
    step_name: Mapped[str] = mapped_column(String(128), nullable=False)

    # ── Status ────────────────────────────────────────────
    # RUNNING | SUCCEEDED | SKIPPED | FAILED
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="RUNNING")

    # ── Timing ────────────────────────────────────────────
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # ── Payload summaries (truncated to 2 000 chars) ──────
    input_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    output_summary: Mapped[str | None] = mapped_column(Text, nullable=True)

    # ── Error (Python exception — set on FAILED steps) ────
    error: Mapped[str | None] = mapped_column(Text, nullable=True)

    # ── Connector governance (set on gather_* steps) ──────
    # Error kind of the first connector failure in this step, e.g. "timeout".
    # None when all connector calls in this step succeeded.
    connector_error_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Total retries across all connector calls in this step (error retries only).
    connector_retry_count: Mapped[int | None] = mapped_column(Integer, nullable=True)

    def __repr__(self) -> str:
        return (
            f"<AgentStep run={self.run_id!r} step={self.step_name!r} "
            f"status={self.status!r}>"
        )
