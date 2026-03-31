"""
AgentRunRepository — data access for agent_runs and agent_steps.
"""
from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.agent_run import AgentRun, AgentStep


class AgentRunRepository:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def create_run(self, ticket_id: str) -> AgentRun:
        run = AgentRun(
            id=str(uuid.uuid4()),
            ticket_id=ticket_id,
            status="QUEUED",
        )
        self._db.add(run)
        await self._db.flush()
        return run

    async def get_run(self, run_id: str) -> AgentRun | None:
        return await self._db.get(AgentRun, run_id)

    async def list_runs_for_ticket(self, ticket_id: str) -> list[AgentRun]:
        stmt = select(AgentRun).where(AgentRun.ticket_id == ticket_id).order_by(AgentRun.started_at.desc())
        return list((await self._db.execute(stmt)).scalars().all())

    async def update_run_status(
        self,
        run_id: str,
        status: str,
        error_message: str | None = None,
    ) -> AgentRun | None:
        run = await self.get_run(run_id)
        if run:
            run.status = status
            if error_message is not None:
                run.error_message = error_message
            await self._db.flush()
        return run

    async def create_step(self, data: dict) -> AgentStep:
        step = AgentStep(
            id=str(uuid.uuid4()),
            run_id=data["run_id"],
            ticket_id=data["ticket_id"],
            node_name=data["node_name"],
            sequence_order=data["sequence_order"],
            input_summary=data.get("input_summary"),
            output_summary=data.get("output_summary"),
            llm_model=data.get("llm_model"),
            prompt_tokens=data.get("prompt_tokens"),
            completion_tokens=data.get("completion_tokens"),
            duration_ms=data.get("duration_ms"),
            error=data.get("error"),
            prompt_version=data.get("prompt_version"),
            temperature=data.get("temperature"),
            max_tokens=data.get("max_tokens"),
            error_type=data.get("error_type"),
        )
        self._db.add(step)
        await self._db.flush()
        return step

    async def list_steps_for_run(self, run_id: str) -> list[AgentStep]:
        stmt = select(AgentStep).where(AgentStep.run_id == run_id).order_by(AgentStep.sequence_order)
        return list((await self._db.execute(stmt)).scalars().all())
