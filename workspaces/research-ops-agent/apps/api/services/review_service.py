"""ReviewService — drives the review lifecycle for a run.

Supported actions
-----------------
approve      → run: NEEDS_REVIEW → SUCCEEDED
               draft: DRAFT → APPROVED
               task: → COMPLETED

reject       → run: NEEDS_REVIEW → FAILED
               draft: DRAFT → REJECTED
               task: → FAILED

request_rerun→ run: NEEDS_REVIEW | FAILED → CANCELLED
               (new QUEUED run + job created)
               task: → IN_PROGRESS  (kept alive pending the new run)

State machine rules (allowed run statuses per action) are centralised in
``apps.api.state_machine``.  This service never hard-codes status strings.

All transitions write a ReviewRecord and an AuditEvent for traceability.
The audit payload includes old_status/new_status, draft_status, and task_status
so that post-hoc debugging requires no cross-join queries.
"""
from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api import state_machine
from apps.api.models.review_record import ReviewRecord
from apps.api.repositories.audit_repo import AuditRepository
from apps.api.repositories.job_repo import JobRepository
from apps.api.repositories.report_repo import ReportRepository
from apps.api.repositories.review_repo import ReviewRepository
from apps.api.repositories.run_repo import RunRepository
from apps.api.repositories.task_repo import TaskRepository


class ReviewService:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db
        self._run_repo = RunRepository(db)
        self._job_repo = JobRepository(db)
        self._report_repo = ReportRepository(db)
        self._review_repo = ReviewRepository(db)
        self._task_repo = TaskRepository(db)
        self._audit = AuditRepository(db)

    async def submit(
        self,
        run_id: str,
        action: str,
        reviewer: str,
        notes: str | None,
        resume_from: str | None = None,
        operator_note: str | None = None,
    ) -> ReviewRecord:
        # ── Validate run exists ───────────────────────────────────────────
        run = await self._run_repo.get(run_id)
        if run is None:
            raise HTTPException(
                status_code=404,
                detail={"error": "NOT_FOUND", "message": f"Run {run_id!r} not found"},
            )

        # ── Guard: action must be valid for current run status ────────────
        state_machine.assert_run_reviewable(run.status, action)

        # Snapshot pre-mutation statuses for the audit trail
        old_run_status = run.status
        task_id = run.task_id

        # ── Get latest draft (may be None) ────────────────────────────────
        draft = await self._report_repo.get_latest_for_run(run_id)
        old_draft_status = draft.status if draft else None

        new_run_id: str | None = None
        new_run_status = state_machine.RUN_STATUS_AFTER_REVIEW[action]
        new_task_status = state_machine.TASK_STATUS_AFTER_REVIEW[action]
        new_draft_status = state_machine.DRAFT_STATUS_AFTER_REVIEW.get(action)

        if action == "approve":
            await self._run_repo.update(run, status=new_run_status)
            if draft and old_draft_status not in state_machine.DRAFT_TERMINAL:
                await self._report_repo.update_status(draft, new_draft_status, notes)
            await self._task_repo.update_status(task_id, new_task_status)

        elif action == "reject":
            await self._run_repo.update(run, status=new_run_status)
            if draft and old_draft_status not in state_machine.DRAFT_TERMINAL:
                await self._report_repo.update_status(draft, new_draft_status, notes)
            await self._task_repo.update_status(task_id, new_task_status)

        elif action == "request_rerun":
            # Inherit planner_version, prompt_version, and model_name from the
            # originating run so the rerun's metadata is consistent with its
            # llm_calls.  A version bump only applies to fresh runs via run_service.
            new_run = await self._run_repo.create(
                {
                    "task_id": task_id,
                    "status": "QUEUED",
                    "planner_version": run.planner_version,
                    "prompt_version": run.prompt_version,
                    "model_name": run.model_name,
                    "resume_from": resume_from,
                    "operator_note": operator_note,
                    "parent_run_id": run.id,
                }
            )
            await self._job_repo.create(
                "RESEARCH_RUN",
                {"run_id": new_run.id, "task_id": task_id},
            )
            await self._run_repo.update(run, status=new_run_status)
            await self._task_repo.update_status(task_id, new_task_status)
            new_run_id = new_run.id

        # ── Write review record ───────────────────────────────────────────
        record = await self._review_repo.create(
            run_id=run_id,
            action=action,
            reviewer=reviewer,
            notes=notes,
            draft_id=draft.id if draft else None,
            new_run_id=new_run_id,
        )

        # ── Audit event with full state snapshot ─────────────────────────
        await self._audit.append(
            f"REVIEW_{action.upper()}",
            run_id=run_id,
            task_id=task_id,
            actor=reviewer,
            payload={
                "action": action,
                "reviewer": reviewer,
                "run_id": run_id,
                "old_run_status": old_run_status,
                "new_run_status": new_run_status,
                "draft_id": draft.id if draft else None,
                "old_draft_status": old_draft_status,
                "new_draft_status": new_draft_status,
                "task_id": task_id,
                "new_task_status": new_task_status,
                "new_run_id": new_run_id,
                "notes": notes,
            },
        )

        return record

