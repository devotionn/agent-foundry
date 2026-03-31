"""ReportRepository — data-access layer for report_drafts table."""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.models.report_draft import ReportDraft


class ReportRepository:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def _next_version(self, run_id: str) -> int:
        result = await self._db.execute(
            select(func.count()).where(ReportDraft.run_id == run_id)
        )
        return (result.scalar_one() or 0) + 1

    async def create(self, run_id: str, content_markdown: str) -> ReportDraft:
        version = await self._next_version(run_id)
        draft = ReportDraft(
            run_id=run_id,
            version=version,
            content_markdown=content_markdown,
            status="DRAFT",
        )
        self._db.add(draft)
        await self._db.flush()
        return draft

    async def get(self, draft_id: str) -> ReportDraft | None:
        result = await self._db.execute(
            select(ReportDraft).where(ReportDraft.id == draft_id)
        )
        return result.scalar_one_or_none()

    async def get_latest_for_run(self, run_id: str) -> ReportDraft | None:
        result = await self._db.execute(
            select(ReportDraft)
            .where(ReportDraft.run_id == run_id)
            .order_by(ReportDraft.version.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def update_status(
        self,
        draft: ReportDraft,
        status: str,
        notes: str | None = None,
    ) -> ReportDraft:
        draft.status = status
        if notes is not None:
            draft.review_notes = notes
        await self._db.flush()
        return draft
