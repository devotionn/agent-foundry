"""ORM model: tickets — core domain object."""
import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Ticket(Base):
    __tablename__ = "tickets"

    # ── Identity ──────────────────────────────────────────
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True, unique=True, index=True)

    # ── Input ─────────────────────────────────────────────
    subject: Mapped[str] = mapped_column(Text, nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    customer_email: Mapped[str] = mapped_column(Text, nullable=False)
    source_channel: Mapped[str] = mapped_column(String(32), nullable=False, default="api")

    # ── State Machine ─────────────────────────────────────
    # OPEN | CLASSIFYING | PENDING_REVIEW | AUTO_DRAFT | APPROVED | RESOLVED | ESCALATED
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="OPEN", index=True)

    # ── Classification (set by agent) ─────────────────────
    category: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    sub_category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    priority: Mapped[str | None] = mapped_column(String(16), nullable=True)  # LOW|MEDIUM|HIGH|URGENT

    # ── Assignments & Runs ────────────────────────────────
    assignee_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    current_run_id: Mapped[str | None] = mapped_column(String(36), nullable=True)

    # ── Optimistic Locking ────────────────────────────────
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    # ── Escalation (set when status = ESCALATED) ──────────────────────
    escalation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    escalated_to: Mapped[str | None] = mapped_column(String(128), nullable=True)

    # ── Reject context (set on reject; consumed on next run) ──────────────────
    # Stored as JSON: {reject_reason, resume_from, operator_hint}
    reject_context_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    # ── Timestamps ────────────────────────────────────────
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now, onupdate=_now)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    def __repr__(self) -> str:
        return f"<Ticket id={self.id!r} status={self.status!r} category={self.category!r}>"
