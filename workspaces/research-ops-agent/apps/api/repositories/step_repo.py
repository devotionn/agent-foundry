"""StepRepository — persistence for AgentStep execution logs.

Steps are written by the worker, not the API. They are read-only from the
API perspective (GET /v1/runs/{id}/steps).
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.models.agent_step import AgentStep


def _now() -> datetime:
    return datetime.now(timezone.utc)


class StepRepository:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def start(
        self,
        run_id: str,
        step_name: str,
        input_summary: str | None = None,
    ) -> AgentStep:
        """Create a step record in RUNNING state."""
        step = AgentStep(
            run_id=run_id,
            step_name=step_name,
            status="RUNNING",
            input_summary=input_summary[:2000] if input_summary else None,
        )
        self._db.add(step)
        await self._db.flush()
        return step

    async def finish(
        self,
        step: AgentStep,
        output_summary: str | None = None,
        *,
        connector_error_type: str | None = None,
        connector_retry_count: int | None = None,
    ) -> AgentStep:
        """Mark a step as SUCCEEDED, optionally storing connector governance metadata."""
        step.status = "SUCCEEDED"
        step.finished_at = _now()
        step.output_summary = output_summary[:2000] if output_summary else None
        if connector_error_type is not None:
            step.connector_error_type = connector_error_type
        if connector_retry_count is not None:
            step.connector_retry_count = connector_retry_count
        await self._db.flush()
        return step

    async def skip(
        self,
        step: AgentStep,
        output_summary: str | None = None,
    ) -> AgentStep:
        """Mark a step as SKIPPED (node was bypassed due to partial resume)."""
        step.status = "SKIPPED"
        step.finished_at = _now()
        step.output_summary = output_summary[:2000] if output_summary else None
        await self._db.flush()
        return step

    async def fail(self, step: AgentStep, error: str) -> AgentStep:
        """Mark a step as FAILED."""
        step.status = "FAILED"
        step.finished_at = _now()
        step.error = error[:2000]
        await self._db.flush()
        return step

    async def list_for_run(self, run_id: str) -> list[AgentStep]:
        result = await self._db.execute(
            select(AgentStep)
            .where(AgentStep.run_id == run_id)
            .order_by(AgentStep.started_at)
        )
        return list(result.scalars())
