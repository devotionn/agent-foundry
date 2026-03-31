"""AuditRepository — append-only writer for audit_events table."""
from __future__ import annotations

import json

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.models.audit_event import AuditEvent


class AuditRepository:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def append(
        self,
        action: str,
        payload: dict,
        *,
        task_id: str | None = None,
        run_id: str | None = None,
        actor: str = "system",
    ) -> AuditEvent:
        event = AuditEvent(
            action=action,
            actor=actor,
            task_id=task_id,
            run_id=run_id,
            payload_json=json.dumps(payload),
        )
        self._db.add(event)
        await self._db.flush()
        return event

    async def list_filtered(
        self,
        *,
        task_id: str | None = None,
        run_id: str | None = None,
        action: str | None = None,
        limit: int = 100,
    ) -> list[AuditEvent]:
        stmt = select(AuditEvent).order_by(AuditEvent.created_at.desc())
        if task_id:
            stmt = stmt.where(AuditEvent.task_id == task_id)
        if run_id:
            stmt = stmt.where(AuditEvent.run_id == run_id)
        if action:
            stmt = stmt.where(AuditEvent.action == action)
        stmt = stmt.limit(min(limit, 500))
        result = await self._db.execute(stmt)
        return list(result.scalars().all())
