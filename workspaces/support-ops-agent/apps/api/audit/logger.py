"""
Audit event logger — the single function all services use to write audit_events.
append_event() is the ONLY way to write audit records.
"""
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

log = logging.getLogger(__name__)


async def append_event(
    db: AsyncSession,
    action: str,
    actor: str,
    ticket_id: str | None = None,
    detail: dict[str, Any] | None = None,
) -> None:
    """Write one immutable audit event row.

    Args:
        db:        Open async DB session (caller owns commit).
        action:    One of the defined action strings (see security-and-permissions.md §4.1).
        actor:     Actor label, e.g. "operator:a3b4" or "agent".
        ticket_id: Related ticket (optional).
        detail:    Extra context as a dict (serialised to JSON).
    """
    from models.audit_event import AuditEvent

    event = AuditEvent(
        id=str(uuid.uuid4()),
        ticket_id=ticket_id,
        actor=actor,
        action=action,
        detail=json.dumps(detail, default=str) if detail else None,
        created_at=datetime.now(timezone.utc),
    )
    db.add(event)
    # Note: caller commits the transaction; we do NOT commit here.
    log.info(
        "Audit event appended",
        extra={"audit_action": action, "actor": actor, "ticket_id": ticket_id},
    )
