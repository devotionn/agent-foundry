"""TaskService — business logic for research task lifecycle."""
from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.models.research_task import ResearchTask
from apps.api.repositories.audit_repo import AuditRepository
from apps.api.repositories.task_repo import TaskRepository


class TaskService:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db
        self._repo = TaskRepository(db)
        self._audit = AuditRepository(db)

    async def create(self, payload: dict) -> ResearchTask:
        task = await self._repo.create(payload)
        await self._audit.append(
            "TASK_CREATED",
            task_id=task.id,
            payload={
                "title": task.title[:100],
                "priority": task.priority,
                "requested_by": task.requested_by,
            },
        )
        return task

    async def get(self, task_id: str) -> ResearchTask:
        task = await self._repo.get(task_id)
        if task is None:
            raise HTTPException(
                status_code=404,
                detail={"error": "NOT_FOUND", "message": f"Task {task_id!r} not found"},
            )
        return task

    async def list(
        self, offset: int = 0, limit: int = 25
    ) -> tuple[list[ResearchTask], int]:
        return await self._repo.list(offset=offset, limit=limit)
