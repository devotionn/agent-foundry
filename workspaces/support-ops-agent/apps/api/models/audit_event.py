"""ORM model: audit_events — append-only audit trail.

IMPORTANT: This table must NEVER be updated or deleted.
The repository exposes only `append()` — no update/delete methods.
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, String, Text, event
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    ticket_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)

    # actor is a string label, NOT a FK (intentional: preserves audit chain
    # even if the user account is later deleted)
    # Format: "operator:a3b4" | "agent" | "system"
    actor: Mapped[str] = mapped_column(String(64), nullable=False)

    # See security-and-permissions.md §4.1 for all valid action values
    action: Mapped[str] = mapped_column(String(64), nullable=False, index=True)

    # JSON text blob — schema varies by action type
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now, index=True)

    def __repr__(self) -> str:
        return f"<AuditEvent id={self.id!r} action={self.action!r} actor={self.actor!r}>"


# ── Guard against accidental mutations ───────────────────
# These SQLAlchemy event listeners mirror the DB-level triggers described
# in security-and-permissions.md §3.5

@event.listens_for(AuditEvent, "before_update")
def _prevent_update(mapper, connection, target):
    raise RuntimeError(
        "audit_events is append-only — UPDATE is not allowed. "
        "See docs/security/security-and-permissions.md §3.5"
    )
