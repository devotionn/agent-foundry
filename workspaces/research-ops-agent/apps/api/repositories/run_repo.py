"""RunRepository — data-access layer for research_runs table."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.models.research_run import ResearchRun


class RunRepository:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def create(self, data: dict) -> ResearchRun:
        run = ResearchRun(**data)
        self._db.add(run)
        await self._db.flush()
        return run

    async def get(self, run_id: str) -> ResearchRun | None:
        result = await self._db.execute(
            select(ResearchRun).where(ResearchRun.id == run_id)
        )
        return result.scalar_one_or_none()

    async def list_for_task(self, task_id: str) -> list[ResearchRun]:
        result = await self._db.execute(
            select(ResearchRun)
            .where(ResearchRun.task_id == task_id)
            .order_by(ResearchRun.created_at.desc())
        )
        return list(result.scalars())

    async def update(self, run: ResearchRun, **kwargs) -> ResearchRun:
        for key, value in kwargs.items():
            setattr(run, key, value)
        await self._db.flush()
        return run
