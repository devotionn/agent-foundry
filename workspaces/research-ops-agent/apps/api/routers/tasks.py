"""Tasks router — /v1/tasks and /v1/tasks/{id}/runs."""
from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.auth import require_analyst
from apps.api.deps import get_db
from apps.api.repositories.run_repo import RunRepository
from apps.api.schemas.run import RunResponse
from apps.api.schemas.task import TaskCreate, TaskListResponse, TaskResponse
from apps.api.services.run_service import RunService
from apps.api.services.task_service import TaskService

router = APIRouter(prefix="/v1")


@router.post("/tasks", response_model=TaskResponse, status_code=201)
async def create_task(
    payload: TaskCreate,
    db: AsyncSession = Depends(get_db),
    _auth: None = require_analyst,
) -> TaskResponse:
    svc = TaskService(db)
    task = await svc.create(payload.model_dump())
    return task


@router.get("/tasks", response_model=TaskListResponse)
async def list_tasks(
    response: Response,
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _auth: None = require_analyst,
) -> TaskListResponse:
    svc = TaskService(db)
    items, total = await svc.list(offset=offset, limit=limit)
    response.headers["X-Total-Count"] = str(total)
    return TaskListResponse(items=items, total=total, offset=offset, limit=limit)


@router.get("/tasks/{task_id}", response_model=TaskResponse)
async def get_task(
    task_id: str,
    db: AsyncSession = Depends(get_db),
    _auth: None = require_analyst,
) -> TaskResponse:
    svc = TaskService(db)
    return await svc.get(task_id)


@router.get("/tasks/{task_id}/runs", response_model=list[RunResponse])
async def list_runs_for_task(
    task_id: str,
    db: AsyncSession = Depends(get_db),
    _auth: None = require_analyst,
) -> list[RunResponse]:
    """Return all runs for a task, newest first."""
    task_svc = TaskService(db)
    await task_svc.get(task_id)  # 404 guard
    return await RunRepository(db).list_for_task(task_id)


@router.post("/tasks/{task_id}/runs", response_model=RunResponse, status_code=202)
async def create_run(
    task_id: str,
    db: AsyncSession = Depends(get_db),
    _auth: None = require_analyst,
) -> RunResponse:
    svc = RunService(db)
    run = await svc.enqueue(task_id)
    return run
