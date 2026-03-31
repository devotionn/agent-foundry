"""Audit router — GET /v1/audit for filtered audit log queries."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.auth import require_admin
from apps.api.deps import get_db
from apps.api.repositories.audit_repo import AuditRepository
from apps.api.schemas.audit import AuditEventResponse

router = APIRouter(prefix="/v1")


@router.get("/audit", response_model=list[AuditEventResponse])
async def list_audit_events(
    task_id: Optional[str] = Query(None),
    run_id: Optional[str] = Query(None),
    event_type: Optional[str] = Query(None, alias="event_type"),
    limit: int = Query(100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
    _auth: None = require_admin,
) -> list[AuditEventResponse]:
    """Return audit events, filtered by task_id / run_id / event_type.

    Results are ordered newest-first.
    """
    repo = AuditRepository(db)
    events = await repo.list_filtered(
        task_id=task_id,
        run_id=run_id,
        action=event_type,
        limit=limit,
    )
    return events
