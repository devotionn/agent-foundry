"""ORM model: ResearchRun."""
import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from apps.api.database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class ResearchRun(Base):
    __tablename__ = "research_runs"

    # ── Identity ──────────────────────────────────────────
    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    task_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)

    # ── State machine ─────────────────────────────────────
    # QUEUED | RUNNING | NEEDS_REVIEW | SUCCEEDED | FAILED | CANCELLED
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="QUEUED", index=True
    )
    # plan | gather | verify | synthesize | done
    current_step: Mapped[str | None] = mapped_column(String(64), nullable=True)

    # ── Versioning ────────────────────────────────────────
    planner_version: Mapped[str] = mapped_column(
        String(64), nullable=False, default="v1"
    )
    prompt_version: Mapped[str] = mapped_column(
        String(64), nullable=False, default="v1"
    )
    # Model governance — single truth source alongside llm_calls.model_name.
    # Set from settings.default_model_name at run creation; inherited by reruns.
    model_name: Mapped[str] = mapped_column(
        String(128), nullable=False, default="mock"
    )

    # ── Timestamps ────────────────────────────────────────
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )

    # ── Error ─────────────────────────────────────────────
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    # ── Partial resume ────────────────────────────────────
    # Set when this run was created from a request_rerun review action.
    # Valid values: None | "plan_research" | "route_tools" | "draft_report"
    resume_from: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Free-text operator instruction passed into the new run's state.
    operator_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Original run that triggered this rerun (for lineage tracing).
    parent_run_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    # ── Run output cache (for partial resume pre-population) ─────────────────
    # JSON-serialised list[str] of research questions.
    plan_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    # JSON-serialised list[dict] of {tool, query} entries.
    tool_plan_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    # JSON-serialised str: synthesized findings text (used for synthesize_findings resume).
    findings_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    # JSON-serialised list[str] of HITL heuristic reasons.
    review_reasons_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    # JSON-serialised list[dict] of connector tool errors from gather nodes.
    # Each entry: {"connector": str, "error": str, "query": str}
    tool_errors_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    # JSON-serialised list[str] of node names that were skipped (resume only).
    # Empty list for fresh (non-resume) runs.
    reused_checkpoints_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    def __repr__(self) -> str:
        return f"<ResearchRun id={self.id!r} status={self.status!r} step={self.current_step!r}>"
