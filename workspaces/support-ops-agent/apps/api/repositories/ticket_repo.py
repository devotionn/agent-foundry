"""
TicketRepository — data access for tickets table.
No business rules here: pure CRUD + queries.
"""
from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.ticket import Ticket

if TYPE_CHECKING:
    pass


class TicketRepository:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def create(self, data: dict) -> Ticket:
        ticket = Ticket(
            id=data.get("id") or str(uuid.uuid4()),
            subject=data["subject"],
            body=data["body"],
            customer_email=data["customer_email"],
            source_channel=data.get("source_channel", "api"),
            idempotency_key=data.get("idempotency_key"),
        )
        self._db.add(ticket)
        await self._db.flush()  # get DB-generated defaults without committing
        return ticket

    async def get(self, ticket_id: str) -> Ticket | None:
        result = await self._db.get(Ticket, ticket_id)
        return result

    async def list(
        self,
        offset: int = 0,
        limit: int = 25,
        status: str | None = None,
        category: str | None = None,
    ) -> tuple[list[Ticket], int]:
        stmt = select(Ticket)
        count_stmt = select(func.count()).select_from(Ticket)
        if status:
            stmt = stmt.where(Ticket.status == status)
            count_stmt = count_stmt.where(Ticket.status == status)
        if category:
            stmt = stmt.where(Ticket.category == category)
            count_stmt = count_stmt.where(Ticket.category == category)
        stmt = stmt.order_by(Ticket.created_at.desc()).offset(offset).limit(limit)
        rows = (await self._db.execute(stmt)).scalars().all()
        total = (await self._db.execute(count_stmt)).scalar_one()
        return list(rows), total

    async def update_status(
        self,
        ticket_id: str,
        new_status: str,
        version: int,
        extra: dict | None = None,
    ) -> "Ticket":
        """Update ticket status with optimistic locking (version check).

        Raises:
            LookupError: if ticket does not exist.
            ValueError: if the supplied version does not match (concurrent modification).
        """
        ticket = await self.get(ticket_id)
        if ticket is None:
            raise LookupError(f"Ticket {ticket_id} not found")
        if ticket.version != version:
            raise ValueError(
                f"Ticket was modified. Current version: {ticket.version}"
            )
        ticket.status = new_status
        ticket.version = version + 1
        if extra:
            for key, val in extra.items():
                setattr(ticket, key, val)
        await self._db.flush()
        return ticket

    async def update_agent_run(self, ticket_id: str, run_id: str) -> None:
        """Record the current agent run ID on the ticket."""
        ticket = await self.get(ticket_id)
        if ticket:
            ticket.current_run_id = run_id
            await self._db.flush()
