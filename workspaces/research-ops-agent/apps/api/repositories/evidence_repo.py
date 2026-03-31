"""EvidenceRepository — data-access layer for evidence_items table."""
from __future__ import annotations

import json

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.models.evidence_item import EvidenceItem


class EvidenceRepository:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def create(self, run_id: str, candidate: dict) -> EvidenceItem:
        item = EvidenceItem(
            run_id=run_id,
            source_type=candidate.get("source_type", "unknown"),
            source_uri=candidate.get("source_uri", ""),
            title=candidate.get("title", ""),
            excerpt=candidate.get("excerpt", ""),
            score=float(candidate.get("score", 0.5)),
            domain=candidate.get("domain", ""),
            metadata_json=json.dumps(candidate.get("metadata", {})),
        )
        self._db.add(item)
        await self._db.flush()
        return item

    async def bulk_create(self, run_id: str, candidates: list[dict]) -> list[EvidenceItem]:
        items = []
        for c in candidates:
            items.append(await self.create(run_id, c))
        return items

    async def list_for_run(self, run_id: str) -> list[EvidenceItem]:
        result = await self._db.execute(
            select(EvidenceItem)
            .where(EvidenceItem.run_id == run_id)
            .order_by(EvidenceItem.retrieved_at)
        )
        return list(result.scalars())
