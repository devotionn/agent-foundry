"""Reviews router -- HITL approve / escalate / reject.

Role requirement: operator, reviewer, or admin only.
Managers can view audit/eval but do not action tickets directly.
"""
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from deps import get_actor_label, get_db, require_role
from schemas.review import ReviewResponse, ReviewSubmit
from services.review_service import ReviewService

router = APIRouter()


@router.post("/tickets/{ticket_id}/reviews", response_model=ReviewResponse, status_code=201)
async def submit_review(
    ticket_id: str,
    payload: ReviewSubmit,
    actor: str = Depends(get_actor_label),
    _user=Depends(require_role("operator", "reviewer", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """Submit an operator review decision (approve / reject / escalate).

    Requires: operator, reviewer, or admin role.
    """
    svc = ReviewService(db)
    return await svc.submit(ticket_id=ticket_id, payload=payload.model_dump(), actor=actor)
