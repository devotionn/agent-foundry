"""
TicketState — the single data contract for the LangGraph pipeline.

All 19 pipeline nodes read from and write to this TypedDict.
No data passes between nodes via function arguments.

Full field documentation: docs/agent/state-contract.md
"""
from __future__ import annotations

import operator
from dataclasses import dataclass, field
from datetime import datetime
from typing import Annotated, Optional, TypedDict


# ─── Sub-types ────────────────────────────────────────────

@dataclass
class Chunk:
    """A raw retrieved KB chunk from ChromaDB."""
    id: str
    content: str
    source: str          # knowledge_sources.name
    doc_id: str          # knowledge_documents.id
    chunk_index: int
    similarity: float    # cosine similarity 0.0-1.0
    domain: str = "unknown"   # KB domain tag for cross-domain detection


@dataclass
class GradedChunk:
    """A chunk after hybrid retrieval grading."""
    chunk_id: str
    content: str
    source: str
    similarity: float
    relevance_score: float    # combined final score, 0.0-1.0
    relevance_reason: str
    citation_label: str       # e.g. "A", "B"
    # Rich citation evidence fields
    excerpt: str = ""         # best matching span/excerpt (<=300 chars)
    rerank_score: float = 0.0 # LLM cross-encoder rerank score
    rrf_score: float = 0.0    # Reciprocal Rank Fusion score
    vector_rank: int = -1     # rank in vector channel (-1 = absent)
    keyword_rank: int = -1    # rank in keyword channel (-1 = absent)


@dataclass
class StepLog:
    """Per-node execution record — written to agent_steps table."""
    node_name: str
    sequence_order: int
    started_at: datetime
    duration_ms: int
    input_summary: dict
    output_summary: dict
    llm_model: Optional[str] = None
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    error: Optional[str] = None
    # Governance fields (Phase 6)
    prompt_version: str = ""
    temperature: Optional[float] = None
    max_tokens: Optional[int] = None
    error_type: Optional[str] = None
    full_prompt: Optional[str] = None


# ─── Reducers ─────────────────────────────────────────────

def _add_tokens(current: int, new: int) -> int:
    """Custom reducer: accumulate token counts across LLM nodes."""
    return current + new


# ─── Main State ───────────────────────────────────────────

class TicketState(TypedDict):
    # ── Immutable inputs (set at pipeline start, never overwritten) ──
    ticket_id: str
    run_id: str
    subject: str
    body: str
    customer_email: str
    source_channel: str   # 'api' | 'email' | 'slack'

    # ── normalize_ticket outputs ──────────────────────────
    normalized_subject: Optional[str]
    normalized_body: Optional[str]
    intent_summary: Optional[str]
    detected_language: Optional[str]   # 'zh' | 'en' | 'other'
    normalize_skipped: bool

    # ── classify_ticket outputs ───────────────────────────
    category: Optional[str]
    sub_category: Optional[str]
    classification_confidence: Optional[float]
    classification_reasoning: Optional[str]
    classify_failed: bool

    # ── score_priority outputs ────────────────────────────
    priority: Optional[str]    # 'LOW'|'MEDIUM'|'HIGH'|'URGENT'
    urgency_reason: Optional[str]
    priority_method: Optional[str]   # 'rule' | 'llm'

    # ── score_risk outputs ────────────────────────────────
    risk_flags: Annotated[list[str], operator.add]   # append reducer
    risk_level: Optional[str]    # 'NONE'|'LOW'|'MEDIUM'|'HIGH'
    requires_human: bool
    risk_summary: Optional[str]

    # ── route_knowledge_domain outputs ───────────────────
    knowledge_domain: Optional[str]
    metadata_filter: Optional[dict]

    # ── retrieve_knowledge outputs ────────────────────────
    retrieved_chunks: Annotated[list[Chunk], operator.add]  # append — supports rewrite retry
    retrieval_query: Optional[str]
    retrieval_queries: Annotated[list[str], operator.add]   # all queries tried (append)
    # Per-pass retrieval trace records — append reducer so each pass is preserved
    retrieval_trace: Annotated[list[dict], operator.add]

    # ── grade_retrieval outputs ───────────────────────────
    graded_chunks: list[GradedChunk]      # overwrite (default reducer)
    retrieval_quality: Optional[str]     # 'good' | 'acceptable' | 'poor' | 'empty'
    first_retrieval_quality: Optional[str]   # quality on first pass (before any rewrite)
    grade_skipped: bool

    # ── rewrite_query_if_needed outputs ──────────────────
    rewrite_count: int
    rewritten_query: Optional[str]
    rewrite_reasoning: Optional[str]

    # ── draft_response outputs ────────────────────────────
    draft_content: Optional[str]
    draft_citations: list[dict]          # [{citation_label, source, chunk_id}]
    draft_char_count: int
    draft_failed: bool
    draft_type: Optional[str]            # 'llm' | 'template'

    # ── suggest_actions outputs ───────────────────────────
    primary_action: Optional[str]
    secondary_actions: list[str]
    action_reasoning: Optional[str]

    # ── policy_check outputs ──────────────────────────────
    policy_flags: list[str]
    blocking_flags: list[str]
    warning_flags: list[str]
    policy_passed: bool

    # ── decide_next_step outputs ──────────────────────────
    next_step: Optional[str]             # 'HITL' | 'AUTO_DRAFT'
    hitl_reason: Optional[str]
    secondary_hitl_reasons: list[str]

    # ── HITL partial resume context ───────────────────────────────────────────
    # Set by review_service when operator rejects; read by apply_human_review
    # to resume from the right node with operator instructions.
    reject_context: Optional[dict]    # {reject_reason, resume_from, operator_hint}
    review_action: Optional[str]      # 'approved' | 'rejected' | 'escalated'
    operator_hint: Optional[str]      # extracted from reject_context; fed into rewrite/draft

    # ── Pipeline metadata ─────────────────────────────────
    step_logs: Annotated[list[StepLog], operator.add]   # append reducer
    total_prompt_tokens: Annotated[int, _add_tokens]    # accumulate
    total_completion_tokens: Annotated[int, _add_tokens]
    pipeline_error: Optional[str]
    pipeline_status: str    # 'running' | 'completed' | 'failed'

    # ── Phase 4: Eval signal (populated by record_eval_signal node) ─────────
    eval_signal: Optional[dict]   # written to eval_results table by worker


def build_initial_state(
    ticket_id: str,
    run_id: str,
    subject: str,
    body: str,
    customer_email: str,
    source_channel: str = "api",
    reject_context: Optional[dict] = None,
    graded_chunks_init: Optional[list] = None,
) -> TicketState:
    """Construct a fully-initialised TicketState for a new pipeline run."""
    return TicketState(
        ticket_id=ticket_id,
        run_id=run_id,
        subject=subject,
        body=body,
        customer_email=customer_email,
        source_channel=source_channel,
        # normalize
        normalized_subject=None,
        normalized_body=None,
        intent_summary=None,
        detected_language=None,
        normalize_skipped=False,
        # classify
        category=None,
        sub_category=None,
        classification_confidence=None,
        classification_reasoning=None,
        classify_failed=False,
        # priority
        priority=None,
        urgency_reason=None,
        priority_method=None,
        # risk
        risk_flags=[],
        risk_level=None,
        requires_human=False,
        risk_summary=None,
        # route
        knowledge_domain=None,
        metadata_filter=None,
        # retrieval
        retrieved_chunks=[],
        retrieval_query=None,
        retrieval_queries=[],
        retrieval_trace=[],
        # grading
        graded_chunks=list(graded_chunks_init) if graded_chunks_init else [],
        retrieval_quality=None,
        first_retrieval_quality=None,
        grade_skipped=False,
        # rewrite
        rewrite_count=0,
        rewritten_query=None,
        rewrite_reasoning=None,
        # draft
        draft_content=None,
        draft_citations=[],
        draft_char_count=0,
        draft_failed=False,
        draft_type=None,
        # actions
        primary_action=None,
        secondary_actions=[],
        action_reasoning=None,
        # policy
        policy_flags=[],
        blocking_flags=[],
        warning_flags=[],
        policy_passed=True,
        # decision
        next_step=None,
        hitl_reason=None,
        secondary_hitl_reasons=[],
        # HITL partial resume
        reject_context=reject_context,
        review_action=None,
        operator_hint=(reject_context.get("operator_hint") or None) if reject_context else None,
        # metadata
        step_logs=[],
        total_prompt_tokens=0,
        total_completion_tokens=0,
        pipeline_error=None,
        pipeline_status="running",
        # eval signal (populated at end of pipeline)
        eval_signal=None,
    )
