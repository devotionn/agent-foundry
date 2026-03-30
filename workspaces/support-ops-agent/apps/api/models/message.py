"""ORM model: ticket_messages — inbound/outbound message thread."""
import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class TicketMessage(Base):
    __tablename__ = "ticket_messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    ticket_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)

    # 'inbound' (from customer) | 'outbound' (from operator/agent)
    direction: Mapped[str] = mapped_column(String(16), nullable=False)

    body: Mapped[str] = mapped_column(Text, nullable=False)

    # Customer email or operator actor label
    sender: Mapped[str] = mapped_column(Text, nullable=False)

    # 'api' | 'email' | 'approved_draft'
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="api")

    # If this message came from an approved draft
    draft_id: Mapped[str | None] = mapped_column(String(36), nullable=True)

    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now, index=True)

    def __repr__(self) -> str:
        return f"<TicketMessage id={self.id!r} ticket={self.ticket_id!r} dir={self.direction!r}>"
