"""ORM model: ResearchTask."""
import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from apps.api.database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class ResearchTask(Base):
    __tablename__ = "research_tasks"

    # ── Identity ──────────────────────────────────────────
    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )

    # ── Content ───────────────────────────────────────────
    title: Mapped[str] = mapped_column(Text, nullable=False)
    brief: Mapped[str] = mapped_column(Text, nullable=False)

    # ── State ─────────────────────────────────────────────
    # PENDING | IN_PROGRESS | COMPLETED | FAILED | CANCELLED
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="PENDING", index=True
    )
    # LOW | MEDIUM | HIGH | URGENT
    priority: Mapped[str] = mapped_column(
        String(16), nullable=False, default="MEDIUM"
    )

    # ── Metadata ──────────────────────────────────────────
    requested_by: Mapped[str | None] = mapped_column(String(256), nullable=True)

    # ── Timestamps ────────────────────────────────────────
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now, index=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now, onupdate=_now
    )

    def __repr__(self) -> str:
        return f"<ResearchTask id={self.id!r} status={self.status!r}>"
