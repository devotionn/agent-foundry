"""Audit router — query the append-only audit trail (Phase 4)."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from deps import get_db, require_role
from schemas.audit import AuditEventResponse, AuditListResponse

router = APIRouter()


@router.get("/audit", response_model=AuditListResponse)
async def list_audit_events(
    ticket_id: Optional[str] = None,
    actor: Optional[str] = None,
    action: Optional[str] = None,
    from_date: Optional[datetime] = None,
    to_date: Optional[datetime] = None,
    offset: int = 0,
    limit: int = 50,
    current_user=Depends(require_role("manager", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """Query audit events with optional filters.

    Requires manager or admin role.
    Returns newest-first, paginated.
    """
    from repositories.audit_repo import AuditRepository
    repo = AuditRepository(db)
    items, total = await repo.query(
        ticket_id=ticket_id,
        actor=actor,
        action=action,
        from_date=from_date,
        to_date=to_date,
        offset=offset,
        limit=min(limit, 200),
    )
    return AuditListResponse(items=items, total=total, offset=offset, limit=limit)
