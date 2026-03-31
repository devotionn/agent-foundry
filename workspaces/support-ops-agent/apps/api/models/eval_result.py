"""ORM model: eval_results — one row per agent pipeline run.

Immutable once created; provides offline metric aggregation and
regression comparison between pipeline versions.
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class EvalResult(Base):
    __tablename__ = "eval_results"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )

    # Run linkage
    run_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    ticket_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)

    # Classification
    predicted_category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    predicted_sub_category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    classify_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Retrieval — first-pass vs final quality
    retrieval_quality: Mapped[str | None] = mapped_column(String(20), nullable=True)  # good/acceptable/poor/empty
    first_hit_quality: Mapped[str | None] = mapped_column(String(20), nullable=True)   # before any rewrite
    final_hit_quality: Mapped[str | None] = mapped_column(String(20), nullable=True)   # after rewrites
    chunks_retrieved: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_similarity: Mapped[float | None] = mapped_column(Float, nullable=True)
    domain_mismatches: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Serialised JSON arrays / lists
    queries_tried: Mapped[str | None] = mapped_column(Text, nullable=True)   # JSON list of query strings
    chunk_sources: Mapped[str | None] = mapped_column(Text, nullable=True)   # JSON list of source names

    # Rewrite tracking
    rewrite_attempted: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    rewrite_count: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Draft
    draft_type: Mapped[str | None] = mapped_column(String(20), nullable=True)  # llm/template/stub
    draft_char_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    citation_count: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Risk / Policy (JSON arrays serialised as text)
    risk_flags: Mapped[str | None] = mapped_column(Text, nullable=True)
    policy_flags: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Pipeline decision
    hitl_triggered: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    hitl_reason: Mapped[str | None] = mapped_column(String(64), nullable=True)

    # Operator feedback — populated by review_service after operator action
    operator_action: Mapped[str | None] = mapped_column(String(16), nullable=True)
    operator_edited: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    # Governance dimensions (Phase 6) — queryable for regression analysis
    prompt_version: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    model_name: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    temperature: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    llm_call_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    schema_error_count: Mapped[int | None] = mapped_column(Integer, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now, index=True
    )

    def __repr__(self) -> str:
        return (
            f"<EvalResult id={self.id!r} ticket={self.ticket_id!r} "
            f"category={self.predicted_category!r} hitl={self.hitl_triggered!r}>"
        )
