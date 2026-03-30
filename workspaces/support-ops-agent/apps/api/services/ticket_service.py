"""
TicketService — business logic for ticket lifecycle.

Rules:
- Routers call only one service method per request.
- Service owns: state machine transitions, idempotency, audit logging.
- Repository handles: SQL only.
"""
from __future__ import annotations

import uuid

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from audit.logger import append_event
from models.ticket import Ticket
from repositories.ticket_repo import TicketRepository


# Valid status transitions (CURRENT → ALLOWED NEXT STATES)
_VALID_TRANSITIONS: dict[str, set[str]] = {
    "OPEN":           {"CLASSIFYING", "ESCALATED"},
    "CLASSIFYING":    {"PENDING_REVIEW", "AUTO_DRAFT", "ESCALATED"},
    "PENDING_REVIEW": {"APPROVED", "ESCALATED"},
    "AUTO_DRAFT":     {"APPROVED", "PENDING_REVIEW", "ESCALATED"},
    "APPROVED":       {"RESOLVED", "ESCALATED"},
    "RESOLVED":       set(),
    "ESCALATED":      {"RESOLVED"},
}


class TicketService:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db
        self._repo = TicketRepository(db)

    async def create(self, payload: dict, actor: str) -> Ticket:
        """Create a ticket, returning the persisted ORM object.

        Enforces idempotency_key uniqueness (DB UNIQUE constraint).
        """
        # Check idempotency key
        if idem_key := payload.get("idempotency_key"):
            from sqlalchemy import select
            from models.ticket import Ticket as T
            existing = (await self._db.execute(
                select(T).where(T.idempotency_key == idem_key)
            )).scalar_one_or_none()
            if existing:
                return existing  # idempotent — return existing ticket

        ticket = await self._repo.create(payload)
        await append_event(
            db=self._db,
            action="TICKET_CREATED",
            actor=actor,
            ticket_id=ticket.id,
            detail={"source_channel": ticket.source_channel, "subject": ticket.subject[:100]},
        )
        return ticket

    async def get(self, ticket_id: str) -> Ticket:
        ticket = await self._repo.get(ticket_id)
        if ticket is None:
            raise HTTPException(
                status_code=404,
                detail={"error": "NOT_FOUND", "message": f"Ticket {ticket_id} not found"},
            )
        return ticket

    async def list(
        self,
        offset: int = 0,
        limit: int = 25,
        status: str | None = None,
        category: str | None = None,
    ) -> tuple[list[Ticket], int]:
        return await self._repo.list(offset=offset, limit=limit, status=status, category=category)

    async def transition(
        self,
        ticket_id: str,
        new_status: str,
        version: int,
        actor: str,
        extra: dict | None = None,
    ) -> Ticket:
        """Validate + apply a status-machine transition."""
        ticket = await self.get(ticket_id)
        allowed = _VALID_TRANSITIONS.get(ticket.status, set())
        if new_status not in allowed:
            raise HTTPException(
                status_code=400,
                detail={
                    "error": "INVALID_TRANSITION",
                    "message": (
                        f"Ticket {ticket_id} cannot transition from "
                        f"{ticket.status} to {new_status}"
                    ),
                },
            )
        try:
            updated = await self._repo.update_status(ticket_id, new_status, version, extra)
        except ValueError as exc:
            # Concurrent modification detected by the repository (optimistic lock).
            raise HTTPException(
                status_code=409,
                detail={
                    "error": "CONCURRENT_MODIFICATION",
                    "message": str(exc),
                    "current_version": ticket.version,
                },
            ) from exc
        await append_event(
            db=self._db,
            action="TICKET_STATUS_CHANGED",
            actor=actor,
            ticket_id=ticket_id,
            detail={"old_status": ticket.status, "new_status": new_status},
        )
        return updated
