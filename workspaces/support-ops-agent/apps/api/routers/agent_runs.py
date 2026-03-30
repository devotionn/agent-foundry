"""Agent runs router -- trigger pipeline and get run status."""
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from deps import get_actor_label, get_current_user, get_db
from schemas.agent_run import AgentRunResponse
from services.agent_run_service import AgentRunService

router = APIRouter()


@router.post("/tickets/{ticket_id}/agent/runs", response_model=AgentRunResponse, status_code=202)
async def trigger_agent_run(
    ticket_id: str,
    actor: str = Depends(get_actor_label),
    db: AsyncSession = Depends(get_db),
):
    """Trigger agent pipeline for a ticket.

    Returns 202 Accepted with run_id.  The job is persisted to the DB queue
    atomically and picked up by the worker process.
    """
    svc = AgentRunService(db)
    return await svc.trigger(ticket_id=ticket_id, actor=actor)


@router.get("/tickets/{ticket_id}/agent/runs/{run_id}", response_model=AgentRunResponse)
async def get_agent_run(
    ticket_id: str,
    run_id: str,
    _user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get status of a specific agent run."""
    return await AgentRunService(db).get_run(ticket_id=ticket_id, run_id=run_id)
