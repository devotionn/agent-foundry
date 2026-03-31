"""TaskRepository — data-access layer for research_tasks table.

Rules
-----
- Never raises HTTPException (that is the service/router's responsibility).
- Never commits; callers own the transaction boundary.
"""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.models.research_task import ResearchTask


class TaskRepository:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def create(self, data: dict) -> ResearchTask:
        task = ResearchTask(**data)
        self._db.add(task)
        await self._db.flush()
        return task

    async def get(self, task_id: str) -> ResearchTask | None:
        result = await self._db.execute(
            select(ResearchTask).where(ResearchTask.id == task_id)
        )
        return result.scalar_one_or_none()

    async def list(
        self, offset: int = 0, limit: int = 25
    ) -> tuple[list[ResearchTask], int]:
        count = (
            await self._db.execute(select(func.count()).select_from(ResearchTask))
        ).scalar_one()
        items = (
            await self._db.execute(
                select(ResearchTask)
                .order_by(ResearchTask.created_at.desc())
                .offset(offset)
                .limit(limit)
            )
        ).scalars().all()
        return list(items), count

    async def update_status(self, task_id: str, status: str) -> ResearchTask | None:
        task = await self.get(task_id)
        if task is not None:
            task.status = status
            await self._db.flush()
        return task
