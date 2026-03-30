"""Repository for KnowledgeSource and KnowledgeDocument."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from models.knowledge import KnowledgeDocument, KnowledgeSource


class KnowledgeRepository:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    # ── Sources ──────────────────────────────────────────────────────────────

    async def create_source(self, source: KnowledgeSource) -> KnowledgeSource:
        self._db.add(source)
        await self._db.flush()
        return source

    async def get_source(self, source_id: str) -> KnowledgeSource | None:
        return await self._db.get(KnowledgeSource, source_id)

    async def list_sources(self, active_only: bool = True) -> list[KnowledgeSource]:
        q = select(KnowledgeSource)
        if active_only:
            q = q.where(KnowledgeSource.is_active.is_(True))
        q = q.order_by(KnowledgeSource.created_at.desc())
        result = await self._db.execute(q)
        return list(result.scalars().all())

    # ── Documents ────────────────────────────────────────────────────────────

    async def create_document(self, doc: KnowledgeDocument) -> KnowledgeDocument:
        self._db.add(doc)
        await self._db.flush()
        return doc

    async def get_document(self, doc_id: str) -> KnowledgeDocument | None:
        return await self._db.get(KnowledgeDocument, doc_id)

    async def get_document_by_hash(self, content_hash: str) -> KnowledgeDocument | None:
        q = select(KnowledgeDocument).where(KnowledgeDocument.content_hash == content_hash)
        result = await self._db.execute(q)
        return result.scalar_one_or_none()

    async def list_documents(self, source_id: str) -> list[KnowledgeDocument]:
        q = (
            select(KnowledgeDocument)
            .where(KnowledgeDocument.source_id == source_id)
            .order_by(KnowledgeDocument.created_at.desc())
        )
        result = await self._db.execute(q)
        return list(result.scalars().all())

    async def update_document_status(
        self,
        doc_id: str,
        status: str,
        chunk_count: int = 0,
        error: str | None = None,
    ) -> None:
        values: dict = {"status": status}
        if chunk_count:
            values["chunk_count"] = chunk_count
        if error is not None:
            values["error_message"] = error[:500]
        if status == "INDEXED":
            values["indexed_at"] = datetime.now(timezone.utc)
        await self._db.execute(
            update(KnowledgeDocument)
            .where(KnowledgeDocument.id == doc_id)
            .values(**values)
        )
