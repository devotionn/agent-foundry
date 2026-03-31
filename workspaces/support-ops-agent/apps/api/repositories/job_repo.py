"""
JobRepository — claim, heartbeat, and status-update operations for the jobs table.

Designed for concurrent workers:
  - claim_next() uses SELECT ... FOR UPDATE SKIP LOCKED on Postgres so that
    multiple workers never claim the same job.
  - SQLite serialises writes at the engine level, so the same query is safe
    without the SKIP LOCKED hint (used for dev / testing).
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.job import Job


def _is_postgres() -> bool:
    try:
        from config import get_settings
        return "postgresql" in get_settings().database_url
    except Exception:
        return False


def _now() -> datetime:
    return datetime.now(timezone.utc)


class JobRepository:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    # ── Enqueue ───────────────────────────────────────────────────────────────

    async def enqueue(
        self,
        job_type: str,
        payload: dict,
        *,
        idempotency_key: str | None = None,
        max_retries: int = 3,
    ) -> Job | None:
        """Insert a new QUEUED job.

        Returns None (with no error) if an identical idempotency_key already
        exists.  Otherwise returns the newly created Job.
        """
        if idempotency_key:
            stmt = select(Job).where(Job.idempotency_key == idempotency_key)
            existing = (await self._db.execute(stmt)).scalar_one_or_none()
            if existing is not None:
                return existing

        job = Job(
            job_type=job_type,
            payload=json.dumps(payload),
            idempotency_key=idempotency_key,
            max_retries=max_retries,
        )
        self._db.add(job)
        await self._db.flush()
        return job

    # ── Claim (atomic lease acquisition) ─────────────────────────────────────

    async def claim_next(
        self,
        job_types: list[str],
        lease_seconds: int = 120,
    ) -> Job | None:
        """Atomically claim the oldest eligible job.

        Eligible means status=QUEUED OR (status=RUNNING AND lease expired).

        Returns None if no eligible job is found.
        Uses FOR UPDATE SKIP LOCKED on Postgres; plain SELECT on SQLite.
        """
        now = _now()
        expires = now + timedelta(seconds=lease_seconds)

        eligible = or_(
            Job.status == "QUEUED",
            and_(Job.status == "RUNNING", Job.lease_expires_at < now),
        )

        stmt = (
            select(Job)
            .where(Job.job_type.in_(job_types), eligible)
            .order_by(Job.created_at.asc())
            .limit(1)
        )

        if _is_postgres():
            stmt = stmt.with_for_update(skip_locked=True)

        job = (await self._db.execute(stmt)).scalar_one_or_none()
        if job is None:
            return None

        job.status = "RUNNING"
        job.lease_expires_at = expires
        job.updated_at = now
        await self._db.flush()
        return job

    # ── Heartbeat ─────────────────────────────────────────────────────────────

    async def heartbeat(self, job_id: str, lease_seconds: int = 120) -> None:
        """Extend the lease on a running job."""
        job = await self._db.get(Job, job_id)
        if job and job.status == "RUNNING":
            job.lease_expires_at = _now() + timedelta(seconds=lease_seconds)
            job.updated_at = _now()
            await self._db.flush()

    # ── Completion ────────────────────────────────────────────────────────────

    async def mark_succeeded(self, job_id: str) -> Job | None:
        """Transition running → SUCCEEDED."""
        job = await self._db.get(Job, job_id)
        if job is not None:
            job.status = "SUCCEEDED"
            job.lease_expires_at = None
            job.updated_at = _now()
            await self._db.flush()
        return job

    async def mark_failed(self, job_id: str, error: str) -> Job | None:
        """Increment retry_count.  Re-queue if retries remain, otherwise DEAD."""
        job = await self._db.get(Job, job_id)
        if job is None:
            return None

        now = _now()
        job.last_error = error[:2000]
        job.retry_count += 1
        job.lease_expires_at = None
        job.updated_at = now

        if job.retry_count < job.max_retries:
            job.status = "QUEUED"   # will be picked up again
        else:
            job.status = "DEAD"     # dead-letter; retained for inspection

        await self._db.flush()
        return job

    # ── Queries ───────────────────────────────────────────────────────────────

    async def get(self, job_id: str) -> Job | None:
        return await self._db.get(Job, job_id)

    async def list_dead(self, limit: int = 100) -> list[Job]:
        """Return dead-letter jobs, newest first."""
        stmt = (
            select(Job)
            .where(Job.status == "DEAD")
            .order_by(Job.updated_at.desc())
            .limit(limit)
        )
        return list((await self._db.execute(stmt)).scalars().all())
