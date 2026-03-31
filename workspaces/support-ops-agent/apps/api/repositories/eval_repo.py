"""Repository for eval_results table."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.eval_result import EvalResult


class EvalRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create(self, data: dict[str, Any]) -> EvalResult:
        """Insert a new eval result row.

        Only passes columns that exist on EvalResult to avoid crashes when
        eval_signal gains new fields before the ORM model is updated.
        """
        known = {c.key for c in EvalResult.__table__.columns}
        safe = {k: v for k, v in data.items() if k in known}
        result = EvalResult(id=str(uuid.uuid4()), **safe)
        self.db.add(result)
        await self.db.flush()
        await self.db.refresh(result)
        return result

    async def update_operator_feedback(
        self,
        run_id: str,
        operator_action: str,
        operator_edited: bool,
    ) -> None:
        """Called by review_service after an operator review action."""
        q = select(EvalResult).where(EvalResult.run_id == run_id).limit(1)
        row = (await self.db.execute(q)).scalar_one_or_none()
        if row:
            row.operator_action = operator_action
            row.operator_edited = operator_edited
            await self.db.flush()

    async def list_recent(
        self,
        from_date: datetime | None = None,
        to_date: datetime | None = None,
        limit: int = 1000,
    ) -> list[EvalResult]:
        q = select(EvalResult).order_by(EvalResult.created_at.desc()).limit(limit)
        if from_date:
            q = q.where(EvalResult.created_at >= from_date)
        if to_date:
            q = q.where(EvalResult.created_at <= to_date)
        result = await self.db.execute(q)
        return list(result.scalars().all())

    async def aggregate_metrics(
        self,
        from_date: datetime | None = None,
        to_date: datetime | None = None,
    ) -> dict[str, Any]:
        """Return an aggregated metric dict suitable for the eval dashboard."""
        rows = await self.list_recent(from_date=from_date, to_date=to_date)
        total = len(rows)
        if total == 0:
            return {
                "total": 0,
                "hitl_rate": 0.0,
                "avg_confidence": 0.0,
                "avg_chunks_retrieved": 0.0,
                "category_distribution": {},
                "retrieval_quality_distribution": {},
                "draft_type_distribution": {},
                "hitl_reason_distribution": {},
                "operator_action_distribution": {},
                # Governance
                "prompt_version_distribution": {},
                "model_distribution": {},
                "avg_total_duration_ms": 0.0,
                "avg_llm_call_count": 0.0,
                "schema_error_rate": 0.0,
            }

        hitl_count = sum(1 for r in rows if r.hitl_triggered)
        conf_sum = sum(r.classify_confidence or 0.0 for r in rows)
        chunk_sum = sum(r.chunks_retrieved or 0 for r in rows)
        rewrite_count = sum(1 for r in rows if r.rewrite_attempted)

        # Governance aggregates
        duration_sum = sum(r.total_duration_ms or 0 for r in rows)
        llm_call_sum = sum(r.llm_call_count or 0 for r in rows)
        schema_err_total = sum(r.schema_error_count or 0 for r in rows)

        def _dist(items: list[str | None]) -> dict[str, int]:
            d: dict[str, int] = {}
            for v in items:
                if v:
                    d[v] = d.get(v, 0) + 1
            return dict(sorted(d.items(), key=lambda x: x[1], reverse=True))

        return {
            "total": total,
            "hitl_rate": round(hitl_count / total, 4),
            "avg_confidence": round(conf_sum / total, 4),
            "avg_chunks_retrieved": round(chunk_sum / total, 2),
            "rewrite_rate": round(rewrite_count / total, 4),
            "category_distribution": _dist([r.predicted_category for r in rows]),
            "retrieval_quality_distribution": _dist([r.retrieval_quality for r in rows]),
            "first_hit_quality_distribution": _dist([r.first_hit_quality for r in rows]),
            "draft_type_distribution": _dist([r.draft_type for r in rows]),
            "hitl_reason_distribution": _dist(
                [r.hitl_reason for r in rows if r.hitl_triggered]
            ),
            "operator_action_distribution": _dist([r.operator_action for r in rows]),
            # Governance dimensions
            "prompt_version_distribution": _dist([r.prompt_version for r in rows]),
            "model_distribution": _dist([r.model_name for r in rows]),
            "avg_total_duration_ms": round(duration_sum / total, 1),
            "avg_llm_call_count": round(llm_call_sum / total, 2),
            "schema_error_rate": round(schema_err_total / max(total, 1), 4),
        }
