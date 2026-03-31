"""ReviewRepository — data-access layer for review_records table."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.models.review_record import ReviewRecord


class ReviewRepository:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def create(
        self,
        run_id: str,
        action: str,
        reviewer: str,
        notes: str | None = None,
        draft_id: str | None = None,
        new_run_id: str | None = None,
    ) -> ReviewRecord:
        record = ReviewRecord(
            run_id=run_id,
            draft_id=draft_id,
            action=action,
            reviewer=reviewer,
            notes=notes,
            new_run_id=new_run_id,
        )
        self._db.add(record)
        await self._db.flush()
        return record

    async def list_for_run(self, run_id: str) -> list[ReviewRecord]:
        result = await self._db.execute(
            select(ReviewRecord)
            .where(ReviewRecord.run_id == run_id)
            .order_by(ReviewRecord.created_at)
        )
        return list(result.scalars())
