"""Repository for querying audit_events table."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.audit_event import AuditEvent


class AuditRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def query(
        self,
        *,
        ticket_id: str | None = None,
        actor: str | None = None,
        action: str | None = None,
        from_date: datetime | None = None,
        to_date: datetime | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[AuditEvent], int]:
        """Query audit events with optional filters. Returns (items, total)."""
        base_q = select(AuditEvent)

        if ticket_id:
            base_q = base_q.where(AuditEvent.ticket_id == ticket_id)
        if actor:
            base_q = base_q.where(AuditEvent.actor.contains(actor))
        if action:
            base_q = base_q.where(AuditEvent.action == action)
        if from_date:
            base_q = base_q.where(AuditEvent.created_at >= from_date)
        if to_date:
            base_q = base_q.where(AuditEvent.created_at <= to_date)

        # Total count
        from sqlalchemy import func, select as sel
        count_q = sel(func.count()).select_from(base_q.subquery())
        total: int = (await self.db.execute(count_q)).scalar_one()

        # Paginated results (newest first)
        items_q = base_q.order_by(AuditEvent.created_at.desc()).offset(offset).limit(limit)
        rows = (await self.db.execute(items_q)).scalars().all()

        return list(rows), total
