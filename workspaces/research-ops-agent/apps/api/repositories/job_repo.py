"""JobRepository — data-access layer for the jobs table.

All methods call flush() only; the caller (service or worker) owns the
transaction boundary.

Lease semantics
---------------
A worker claims a job by calling ``claim_next()``, which atomically sets
``status=RUNNING`` and ``lease_expires_at = now() + lease_seconds``.
If the worker process dies, its lease will expire and another worker
(or the same one after restart) can re-claim the job.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.models.job import Job


class JobRepository:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    # ── Writes ────────────────────────────────────────────

    async def create(self, job_type: str, payload: dict) -> Job:
        job = Job(job_type=job_type, payload_json=json.dumps(payload))
        self._db.add(job)
        await self._db.flush()
        return job

    async def claim_next(
        self, job_type: str, lease_seconds: int
    ) -> Job | None:
        """Atomically claim the oldest QUEUED (or expired-lease RUNNING) job.

        Returns None if no job is available.
        Within a transaction this is a select-then-update, which SQLite
        serialises correctly because we hold a write transaction.
        """
        now = datetime.now(timezone.utc)
        stmt = (
            select(Job)
            .where(
                Job.job_type == job_type,
                or_(
                    Job.status == "QUEUED",
                    # Re-claim stale leases
                    (Job.status == "RUNNING") & (Job.lease_expires_at < now),
                ),
            )
            .order_by(Job.created_at)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        result = await self._db.execute(stmt)
        job = result.scalar_one_or_none()
        if job is None:
            return None

        job.status = "RUNNING"
        job.lease_expires_at = now + timedelta(seconds=lease_seconds)
        job.heartbeat_at = now
        await self._db.flush()
        return job

    async def heartbeat(self, job: Job, lease_seconds: int) -> None:
        now = datetime.now(timezone.utc)
        job.heartbeat_at = now
        job.lease_expires_at = now + timedelta(seconds=lease_seconds)
        await self._db.flush()

    async def mark_succeeded(self, job: Job) -> None:
        job.status = "SUCCEEDED"
        job.lease_expires_at = None
        await self._db.flush()

    async def mark_failed(self, job: Job, error: str, *, requeue: bool) -> None:
        job.retry_count += 1
        job.last_error = error[:2000]
        if requeue and job.retry_count < job.max_retries:
            job.status = "QUEUED"
            job.lease_expires_at = None
        else:
            job.status = "FAILED"
            job.lease_expires_at = None
        await self._db.flush()

    # ── Reads ─────────────────────────────────────────────

    async def get(self, job_id: str) -> Job | None:
        result = await self._db.execute(select(Job).where(Job.id == job_id))
        return result.scalar_one_or_none()

    async def get_by_payload_field(
        self, job_type: str, field: str, value: str
    ) -> Job | None:
        """Find an existing job by a field inside its JSON payload.

        Useful for deduplication: check if a job already exists for a run_id.
        NOTE: This loads all rows of the given type — suitable only at low volumes.
        """
        result = await self._db.execute(
            select(Job).where(Job.job_type == job_type)
        )
        for job in result.scalars():
            try:
                payload = json.loads(job.payload_json)
                if payload.get(field) == value:
                    return job
            except (json.JSONDecodeError, AttributeError):
                continue
        return None
