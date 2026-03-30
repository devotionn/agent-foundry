"""Eval router — metrics dashboard (Phase 4 implementation)."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from deps import get_db, require_role
from schemas.eval_ import EvalMetrics

router = APIRouter()


@router.get("/eval/summary", response_model=EvalMetrics)
async def get_eval_summary(
    from_date: Optional[datetime] = None,
    to_date: Optional[datetime] = None,
    current_user=Depends(require_role("manager", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """Return aggregated pipeline eval metrics.
    
    Requires: manager or admin role.
    Optional filters: from_date, to_date (ISO 8601 datetime strings).
    """
    from repositories.eval_repo import EvalRepository
    repo = EvalRepository(db)
    metrics = await repo.aggregate_metrics(from_date=from_date, to_date=to_date)
    return metrics
