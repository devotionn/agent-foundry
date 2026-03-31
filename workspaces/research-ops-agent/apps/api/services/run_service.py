"""RunService — create a ResearchRun and enqueue it for background execution.

Phase 2 behaviour
-----------------
  POST /v1/tasks/{id}/runs
    1. Validates the task exists
    2. Creates run record in QUEUED state
    3. Creates a RESEARCH_RUN job referencing the run
    4. Writes a RUN_QUEUED audit event
    5. Returns immediately — the worker drives execution

The worker is responsible for:
  QUEUED → RUNNING → SUCCEEDED | FAILED

This decouples HTTP response latency from research execution time.
"""
from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.config import get_settings
from apps.api.models.research_run import ResearchRun
from apps.api.repositories.audit_repo import AuditRepository
from apps.api.repositories.job_repo import JobRepository
from apps.api.repositories.run_repo import RunRepository
from apps.api.repositories.task_repo import TaskRepository


class RunService:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db
        self._task_repo = TaskRepository(db)
        self._run_repo = RunRepository(db)
        self._job_repo = JobRepository(db)
        self._audit = AuditRepository(db)

    async def enqueue(self, task_id: str) -> ResearchRun:
        """Create a run for *task_id* and enqueue it for background execution."""
        # 1. Validate task exists
        task = await self._task_repo.get(task_id)
        if task is None:
            raise HTTPException(
                status_code=404,
                detail={"error": "NOT_FOUND", "message": f"Task {task_id!r} not found"},
            )

        # 2. Create run in QUEUED state
        settings = get_settings()
        run = await self._run_repo.create(
            {"task_id": task_id, "status": "QUEUED",
             "planner_version": settings.default_prompt_version,
             "prompt_version": settings.default_prompt_version,
             "model_name": settings.default_model_name}
        )

        # 3. Enqueue a background job
        await self._job_repo.create(
            "RESEARCH_RUN",
            payload={"run_id": run.id, "task_id": task_id},
        )

        # 4. Mark task as IN_PROGRESS
        await self._task_repo.update_status(task_id, "IN_PROGRESS")

        # 5. Audit event
        await self._audit.append(
            "RUN_QUEUED",
            task_id=task_id,
            run_id=run.id,
            payload={"run_id": run.id, "task_id": task_id, "status": "QUEUED"},
        )

        return run

    async def get(self, run_id: str) -> ResearchRun:
        run = await self._run_repo.get(run_id)
        if run is None:
            raise HTTPException(
                status_code=404,
                detail={"error": "NOT_FOUND", "message": f"Run {run_id!r} not found"},
            )
        return run
