"""
AgentRunService — orchestrate agent pipeline trigger and status tracking.
"""
from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from audit.logger import append_event
from models.agent_run import AgentRun
from repositories.agent_run_repo import AgentRunRepository
from repositories.job_repo import JobRepository
from repositories.ticket_repo import TicketRepository


class AgentRunService:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db
        self._run_repo = AgentRunRepository(db)
        self._ticket_repo = TicketRepository(db)
        self._job_repo = JobRepository(db)

    async def trigger(self, ticket_id: str, actor: str) -> AgentRun:
        """Create an agent_run row and durably enqueue the pipeline job.

        Returns the created AgentRun (status=QUEUED).
        Raises 404 if ticket not found, 409 if pipeline already running.
        The job row is committed atomically with the run row at end-of-request.
        """
        ticket = await self._ticket_repo.get(ticket_id)
        if ticket is None:
            raise HTTPException(
                status_code=404,
                detail={"error": "NOT_FOUND", "message": f"Ticket {ticket_id} not found"},
            )

        # Prevent duplicate in-flight runs
        if ticket.current_run_id:
            existing = await self._run_repo.get_run(ticket.current_run_id)
            if existing and existing.status in ("QUEUED", "RUNNING"):
                raise HTTPException(
                    status_code=409,
                    detail={
                        "error": "CONFLICT",
                        "message": f"Pipeline already running (run_id={ticket.current_run_id})",
                        "run_id": ticket.current_run_id,
                    },
                )

        # Transition ticket to CLASSIFYING
        ticket.status = "CLASSIFYING"
        ticket.version += 1

        # Create run row
        run = await self._run_repo.create_run(ticket_id)
        ticket.current_run_id = run.id
        await self._db.flush()

        await append_event(
            db=self._db,
            action="AGENT_RUN_TRIGGERED",
            actor=actor,
            ticket_id=ticket_id,
            detail={"run_id": run.id},
        )

        # Enqueue durable job — committed atomically with the run row
        await self._job_repo.enqueue(
            job_type="AGENT_RUN",
            payload={
                "ticket_id": ticket_id,
                "run_id": run.id,
                "subject": ticket.subject,
                "body": ticket.body,
                "customer_email": ticket.customer_email,
                "source_channel": ticket.source_channel,
            },
            idempotency_key=f"agent_run:{run.id}",
        )

        return run

    async def get_run(self, ticket_id: str, run_id: str) -> AgentRun:
        run = await self._run_repo.get_run(run_id)
        if run is None or run.ticket_id != ticket_id:
            raise HTTPException(
                status_code=404,
                detail={"error": "NOT_FOUND", "message": f"Run {run_id} not found"},
            )
        return run

    async def list_runs(self, ticket_id: str) -> list[AgentRun]:
        return await self._run_repo.list_runs_for_ticket(ticket_id)
