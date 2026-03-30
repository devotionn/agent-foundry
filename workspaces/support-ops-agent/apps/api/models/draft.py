"""ORM model: ticket_drafts — agent-generated draft responses."""
import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class TicketDraft(Base):
    __tablename__ = "ticket_drafts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    ticket_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    run_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)

    # Draft content
    content: Mapped[str] = mapped_column(Text, nullable=False)
    citations: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON array
    char_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    # 'llm' | 'template' | 'stub'
    draft_type: Mapped[str] = mapped_column(String(16), nullable=False, default="stub")

    # Optimistic locking for this draft
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)

    def __repr__(self) -> str:
        return f"<TicketDraft id={self.id!r} ticket={self.ticket_id!r} type={self.draft_type!r}>"
