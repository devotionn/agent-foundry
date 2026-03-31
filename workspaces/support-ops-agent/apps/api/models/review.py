"""ORM model: ticket_reviews — operator HITL decisions on agent drafts."""
import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class TicketReview(Base):
    __tablename__ = "ticket_reviews"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    ticket_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    draft_id: Mapped[str] = mapped_column(String(36), nullable=False)

    # Who reviewed
    reviewer_actor: Mapped[str] = mapped_column(String(64), nullable=False)

    # 'approve' | 'reject' | 'escalate'
    action: Mapped[str] = mapped_column(String(16), nullable=False)

    # Approve: final reply text (may differ from draft)
    final_reply: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Reject: why rejected + partial-resume instructions
    reject_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 'draft_response' | 'rewrite_query_if_needed' | 'retrieve_knowledge'
    resume_from: Mapped[str | None] = mapped_column(String(64), nullable=True)
    operator_hint: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Escalate: target + reason
    escalate_to: Mapped[str | None] = mapped_column(String(128), nullable=True)
    escalate_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)

    def __repr__(self) -> str:
        return f"<TicketReview id={self.id!r} ticket={self.ticket_id!r} action={self.action!r}>"
