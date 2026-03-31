"""Repository for LlmCall governance records."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.models.llm_call import LlmCall


class LlmCallRepository:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def bulk_create(self, run_id: str, records: list[dict]) -> list[LlmCall]:
        """Persist a list of llm_call dicts (from state["llm_calls"]) in one shot."""
        rows: list[LlmCall] = []
        now = datetime.now(timezone.utc)
        for rec in records:
            row = LlmCall(
                id=str(uuid.uuid4()),
                run_id=run_id,
                node_name=rec.get("node_name", "unknown"),
                model_name=rec.get("model_name", "mock"),
                prompt_version=rec.get("prompt_version", "v0"),
                temperature=float(rec.get("temperature", 0.0)),
                max_tokens=int(rec.get("max_tokens", 4096)),
                prompt_tokens=int(rec.get("prompt_tokens", 0)),
                completion_tokens=int(rec.get("completion_tokens", 0)),
                duration_ms=float(rec.get("duration_ms", 0.0)),
                error_type=rec.get("error_type"),
                prompt_text=rec.get("prompt_text"),
                completion_text=rec.get("completion_text"),
                storage_was_enabled=bool(rec.get("storage_was_enabled", False)),
                created_at=now,
            )
            self._db.add(row)
            rows.append(row)
        await self._db.flush()
        return rows

    async def list_for_run(self, run_id: str) -> list[LlmCall]:
        result = await self._db.execute(
            select(LlmCall)
            .where(LlmCall.run_id == run_id)
            .order_by(LlmCall.created_at)
        )
        return list(result.scalars().all())
