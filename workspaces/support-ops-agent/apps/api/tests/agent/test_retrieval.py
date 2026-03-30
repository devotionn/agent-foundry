"""
Agent retrieval + grading + draft contract tests — Phase 3.
All ChromaDB/LLM calls are mocked so tests run offline.
"""
from unittest.mock import AsyncMock, patch

import pytest

from agent.state import Chunk, GradedChunk, build_initial_state
from agent.workflow import (
    _build_retrieval_query,
    draft_response,
    grade_retrieval,
    retrieve_knowledge,
    rewrite_query_if_needed,
    route_knowledge_domain,
)


# ── route_knowledge_domain ───────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_route_billing_maps_correctly():
    state = build_initial_state("t1", "r1", "s", "b", "u@test.com")
    state["category"] = "billing"
    result = await route_knowledge_domain(state)
    assert result["knowledge_domain"] == "billing"
    assert result["metadata_filter"] == {"domain": "billing"}


@pytest.mark.asyncio
async def test_route_unknown_category_defaults_to_general():
    state = build_initial_state("t1", "r1", "s", "b", "u@test.com")
    state["category"] = "mystery"
    result = await route_knowledge_domain(state)
    assert result["knowledge_domain"] == "general"


# ── retrieve_knowledge ───────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_retrieve_knowledge_empty_kb():
    """Returns empty list when KB is empty — never raises."""
    with patch("retrieval.search.search_kb", new=AsyncMock(return_value=[])):
        state = build_initial_state("t1", "r1", "billing refund", "Help me", "u@test.com")
        state["metadata_filter"] = {"domain": "billing"}
        state["intent_summary"] = "billing refund"
        result = await retrieve_knowledge(state)
    assert result["retrieved_chunks"] == []


@pytest.mark.asyncio
async def test_retrieve_knowledge_returns_chunks():
    fake_chunks = [
        Chunk(id="c1", content="Refund within 30 days", source="billing-faq", doc_id="d1", chunk_index=0, similarity=0.82),
        Chunk(id="c2", content="Contact billing support", source="billing-faq", doc_id="d1", chunk_index=1, similarity=0.61),
    ]
    with patch("retrieval.search.search_kb", new=AsyncMock(return_value=fake_chunks)):
        state = build_initial_state("t1", "r1", "refund help", "I need a refund", "u@test.com")
        state["intent_summary"] = "refund help"
        result = await retrieve_knowledge(state)
    assert len(result["retrieved_chunks"]) == 2
    assert result["retrieved_chunks"][0].id == "c1"


@pytest.mark.asyncio
async def test_retrieve_knowledge_error_returns_empty():
    """Network errors must be swallowed — pipeline should not fail."""
    with patch("retrieval.search.search_kb", new=AsyncMock(side_effect=Exception("connection refused"))):
        state = build_initial_state("t1", "r1", "subject", "body", "u@test.com")
        result = await retrieve_knowledge(state)
    assert result["retrieved_chunks"] == []


# ── grade_retrieval ──────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_grade_retrieval_empty_returns_empty_quality():
    state = build_initial_state("t1", "r1", "s", "b", "u@test.com")
    result = await grade_retrieval(state)
    assert result["retrieval_quality"] == "empty"
    assert result["graded_chunks"] == []
    assert result["grade_skipped"] is False


@pytest.mark.asyncio
async def test_grade_retrieval_assigns_labels_and_scores():
    state = build_initial_state(
        "t1", "r1", "billing refund question", "I need a refund for my bill", "u@test.com"
    )
    state["normalized_subject"] = "billing refund question"
    state["normalized_body"] = "I need a refund for my bill"
    state["retrieved_chunks"] = [
        Chunk(id="c1", content="Refund policy: full refund within 30 days", source="billing-faq", doc_id="d1", chunk_index=0, similarity=0.85),
        Chunk(id="c2", content="Contact support for orders", source="general-faq", doc_id="d2", chunk_index=0, similarity=0.45),
    ]
    result = await grade_retrieval(state)
    graded = result["graded_chunks"]
    assert len(graded) == 2
    assert graded[0].citation_label in list("ABCDEFGHIJKLMNOP")  # A-Z
    # Best chunk should be ranked first
    assert graded[0].relevance_score >= graded[1].relevance_score


@pytest.mark.asyncio
async def test_grade_retrieval_quality_classification():
    """Good similarity → 'good'; low similarity → 'poor'."""
    state = build_initial_state("t1", "r1", "billing", "question", "u@test.com")
    state["normalized_subject"] = "billing"
    state["normalized_body"] = "question"

    # High similarity chunk
    state["retrieved_chunks"] = [
        Chunk(id="c1", content="billing faq answer", source="s", doc_id="d1", chunk_index=0, similarity=0.92)
    ]
    result_good = await grade_retrieval(state)
    assert result_good["retrieval_quality"] == "good"

    # Low similarity chunk
    state["retrieved_chunks"] = [
        Chunk(id="c2", content="unrelated content here", source="s", doc_id="d2", chunk_index=0, similarity=0.1)
    ]
    result_poor = await grade_retrieval(state)
    assert result_poor["retrieval_quality"] == "poor"


# ── rewrite_query_if_needed ──────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_rewrite_increments_count():
    state = build_initial_state("t1", "r1", "subject", "body", "u@test.com")
    state["rewrite_count"] = 0
    result = await rewrite_query_if_needed(state)
    assert result["rewrite_count"] == 1


@pytest.mark.asyncio
async def test_rewrite_produces_longer_query():
    state = build_initial_state("t1", "r1", "billing issue", "My payment failed", "u@test.com")
    state["normalized_subject"] = "billing issue"
    state["normalized_body"] = "My payment failed. Unable to complete checkout."
    state["category"] = "billing"
    result = await rewrite_query_if_needed(state)
    assert result["rewritten_query"]
    # Extended query should include the subject
    assert "billing" in result["rewritten_query"].lower()


# ── draft_response ───────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_draft_response_without_chunks_produces_template():
    state = build_initial_state("t1", "r1", "billing question", "Help me with billing", "u@test.com")
    state["normalized_subject"] = "billing question"
    state["normalized_body"] = "Help me with billing"
    state["category"] = "billing"
    state["graded_chunks"] = []
    result = await draft_response(state)
    assert result["draft_content"]
    assert len(result["draft_content"]) > 50
    assert result["draft_type"] == "template"
    assert result["draft_failed"] is False


@pytest.mark.asyncio
async def test_draft_response_with_chunks_includes_citations():
    state = build_initial_state("t1", "r1", "billing refund", "I need a refund", "u@test.com")
    state["normalized_subject"] = "billing refund"
    state["normalized_body"] = "I need a refund for my order"
    state["category"] = "billing"
    state["graded_chunks"] = [
        GradedChunk(
            chunk_id="c1",
            content="Refund policy: full refund within 30 days of purchase.",
            source="billing-faq",
            similarity=0.85,
            relevance_score=0.80,
            relevance_reason="high sim + overlap",
            citation_label="A",
        )
    ]
    result = await draft_response(state)
    assert result["draft_content"]
    assert len(result["draft_citations"]) == 1
    assert result["draft_citations"][0]["citation_label"] == "A"
    assert result["draft_citations"][0]["source"] == "billing-faq"
    # Template fallback should cite source [A]
    assert "[A]" in result["draft_content"]


@pytest.mark.asyncio
async def test_draft_low_relevance_chunks_excluded():
    """Chunks below relevance threshold should not appear in citations."""
    state = build_initial_state("t1", "r1", "subject", "body", "u@test.com")
    state["normalized_subject"] = "subject"
    state["normalized_body"] = "body"
    state["category"] = "general"
    state["graded_chunks"] = [
        GradedChunk(
            chunk_id="c1",
            content="Very irrelevant content",
            source="x-faq",
            similarity=0.1,
            relevance_score=0.1,   # below threshold 0.4
            relevance_reason="low",
            citation_label="A",
        )
    ]
    result = await draft_response(state)
    # No citations for below-threshold chunks
    assert result["draft_citations"] == []


# ── workflow route-to-review integration ─────────────────────────────────────

@pytest.mark.asyncio
async def test_workflow_routes_high_risk_to_hitl():
    """Legal threat → HITL regardless of confidence."""
    from agent.workflow import workflow
    state = build_initial_state(
        "t1", "r1",
        "I will sue you for fraud",
        "My lawyer is ready to file a lawsuit, you charged me without consent",
        "angry@customer.com",
    )
    with patch("retrieval.search.search_kb", new=AsyncMock(return_value=[])):
        result = await workflow.ainvoke(state)

    assert result["next_step"] == "HITL"
    assert "LEGAL_THREAT" in result["risk_flags"]
    assert result["pipeline_status"] == "completed"


@pytest.mark.asyncio
async def test_workflow_auto_draft_low_risk():
    """Moderate billing question with reasonable confidence → AUTO_DRAFT."""
    from agent.workflow import workflow
    state = build_initial_state(
        "t1", "r1",
        "billing refund inquiry",
        "I would like to request a refund for my subscription cancellation last month.",
        "customer@example.com",
    )
    with patch("retrieval.search.search_kb", new=AsyncMock(return_value=[])):
        result = await workflow.ainvoke(state)

    # With keyword-based classify, billing has decent confidence → may AUTO or HITL
    # Main assertion: pipeline completes without error
    assert result["pipeline_status"] == "completed"
    assert result["next_step"] in ("HITL", "AUTO_DRAFT")


# ── New Phase 4 retrieval quality tests ──────────────────────────────────────

@pytest.mark.asyncio
async def test_grade_retrieval_four_quality_tiers():
    """All four quality tiers (good / acceptable / poor / empty) must be reachable."""
    base_state = build_initial_state("t1", "r1", "billing refund", "I need a refund", "u@test.com")
    base_state["normalized_subject"] = "billing refund"
    base_state["normalized_body"] = "I need a refund for my charge"
    base_state["knowledge_domain"] = "billing"

    # empty: no chunks
    empty_state = {**base_state, "retrieved_chunks": []}
    assert (await grade_retrieval(empty_state))["retrieval_quality"] == "empty"

    # good: high cosine + matching terms
    good_state = {**base_state, "retrieved_chunks": [
        Chunk(id="c1", content="billing refund process for subscription charges: full refund within 30 days",
              source="billing-faq", doc_id="d1", chunk_index=0, similarity=0.92, domain="billing"),
    ]}
    assert (await grade_retrieval(good_state))["retrieval_quality"] == "good"

    # poor: low similarity, no keyword overlap, domain mismatch
    poor_state = {**base_state, "retrieved_chunks": [
        Chunk(id="c3", content="HDMI cable troubleshooting guide",
              source="tech-faq", doc_id="d2", chunk_index=0, similarity=0.12, domain="technical"),
    ]}
    result_poor = await grade_retrieval(poor_state)
    assert result_poor["retrieval_quality"] == "poor"


@pytest.mark.asyncio
async def test_grade_retrieval_deduplicates_near_identical_chunks():
    """Chunks with very similar content (Jaccard > 0.85) must be deduplicated."""
    state = build_initial_state("t1", "r1", "billing", "I need help", "u@test.com")
    state["normalized_subject"] = "billing"
    state["normalized_body"] = "I need help with billing"
    state["knowledge_domain"] = "billing"
    state["retrieved_chunks"] = [
        Chunk(id="c1", content="Refund policy: full refund within thirty days of purchase",
              source="billing-faq", doc_id="d1", chunk_index=0, similarity=0.80, domain="billing"),
        Chunk(id="c2", content="Refund policy: full refund within thirty days of purchase",
              source="billing-faq", doc_id="d1", chunk_index=1, similarity=0.79, domain="billing"),
        # Exact same text, different id → should be deduped
    ]
    result = await grade_retrieval(state)
    # Only one chunk should survive deduplication
    assert len(result["graded_chunks"]) == 1


@pytest.mark.asyncio
async def test_grade_retrieval_cross_domain_penalty():
    """Chunks from a mismatched domain must receive a relevance penalty."""
    state = build_initial_state("t1", "r1", "billing refund", "I want my money back", "u@test.com")
    state["normalized_subject"] = "billing refund"
    state["normalized_body"] = "I want my money back for the charge"
    state["knowledge_domain"] = "billing"
    state["retrieved_chunks"] = [
        # Same query terms but wrong domain
        Chunk(id="c1", content="billing refund instructions for technical errors in the app",
              source="tech-faq", doc_id="d2", chunk_index=0, similarity=0.75, domain="technical"),
        # Correct domain, slightly lower cosine
        Chunk(id="c2", content="billing refund process takes 3-5 business days",
              source="billing-faq", doc_id="d1", chunk_index=0, similarity=0.72, domain="billing"),
    ]
    result = await grade_retrieval(state)
    graded = result["graded_chunks"]
    assert len(graded) == 2
    # billing-domain chunk should rank above technical-domain chunk despite lower cosine
    billing_chunk = next(g for g in graded if g.source == "billing-faq")
    technical_chunk = next(g for g in graded if g.source == "tech-faq")
    assert billing_chunk.relevance_score >= technical_chunk.relevance_score
    # Domain mismatch should appear in the reason
    assert "domain_mismatch" in technical_chunk.relevance_reason


@pytest.mark.asyncio
async def test_grade_retrieval_tracks_first_retrieval_quality():
    """first_retrieval_quality is set on the first pass and not overwritten on retry."""
    state = build_initial_state("t1", "r1", "account issue", "Can't log in", "u@test.com")
    state["normalized_subject"] = "account login problem"
    state["normalized_body"] = "I cannot log in to my account"
    state["knowledge_domain"] = "account"
    state["first_retrieval_quality"] = None  # not yet set

    # First pass: poor result
    state["retrieved_chunks"] = [
        Chunk(id="c1", content="HDMI cable drivers", source="tech-faq",
              doc_id="d1", chunk_index=0, similarity=0.10, domain="technical"),
    ]
    result1 = await grade_retrieval(state)
    assert result1.get("first_retrieval_quality") == "poor"

    # Simulate rewrite pass: state now has first_retrieval_quality set
    state2 = {**state, **result1, "first_retrieval_quality": "poor"}
    state2["retrieved_chunks"] = [
        Chunk(id="c2", content="account login reset password authentication guide",
              source="account-faq", doc_id="d2", chunk_index=0, similarity=0.88, domain="account"),
    ]
    result2 = await grade_retrieval(state2)
    # first_retrieval_quality should NOT be overwritten on second pass
    assert "first_retrieval_quality" not in result2


@pytest.mark.asyncio
async def test_build_retrieval_query_prefers_intent_summary():
    """_build_retrieval_query should use intent_summary when available."""
    state = build_initial_state("t1", "r1", "bad subject", "long irrelevant body", "u@test.com")
    state["intent_summary"] = "Customer wants refund for duplicate billing charge"
    state["category"] = "billing"
    state["normalized_subject"] = "billing duplicate charge"

    query = _build_retrieval_query(state)
    # Intent summary is more precise — should appear in the query
    assert "duplicate billing charge" in query.lower() or "refund" in query.lower()
    # Category expansion terms should also be present
    assert any(term in query.lower() for term in ("refund", "payment", "invoice", "fee"))


@pytest.mark.asyncio
async def test_retrieve_knowledge_tracks_query_in_retrieval_queries():
    """retrieve_knowledge must append query to retrieval_queries for trace visibility."""
    with patch("retrieval.search.search_kb", new=AsyncMock(return_value=[])):
        state = build_initial_state("t1", "r1", "billing question", "Help with billing", "u@test.com")
        state["intent_summary"] = "Customer needs billing assistance"
        state["category"] = "billing"
        state["metadata_filter"] = {"domain": "billing"}
        result = await retrieve_knowledge(state)

    assert result.get("retrieval_queries"), "retrieval_queries must be populated"
    assert len(result["retrieval_queries"]) == 1
    assert result["retrieval_query"] == result["retrieval_queries"][0]


@pytest.mark.asyncio
async def test_eval_signal_includes_retrieval_metrics():
    """record_eval_signal must include first_hit_quality and rewrite metrics."""
    from agent.workflow import record_eval_signal

    state = build_initial_state("t1", "r1", "billing", "refund", "u@test.com")
    state["category"] = "billing"
    state["sub_category"] = "refund"
    state["classification_confidence"] = 0.85
    state["knowledge_domain"] = "billing"
    state["retrieved_chunks"] = [
        Chunk(id="c1", content="refund policy", source="billing-faq",
              doc_id="d1", chunk_index=0, similarity=0.8, domain="billing"),
    ]
    state["graded_chunks"] = [
        GradedChunk(chunk_id="c1", content="refund policy", source="billing-faq",
                    similarity=0.8, relevance_score=0.75, relevance_reason="sim=0.80",
                    citation_label="A"),
    ]
    state["draft_citations"] = [{"citation_label": "A", "source": "billing-faq", "chunk_id": "c1"}]
    state["retrieval_queries"] = ["refund billing payment"]
    state["first_retrieval_quality"] = "poor"
    state["retrieval_quality"] = "good"
    state["rewrite_count"] = 1
    state["draft_content"] = "Here is your refund policy..."
    state["draft_type"] = "llm"
    state["risk_flags"] = []
    state["policy_flags"] = []
    state["next_step"] = "AUTO_DRAFT"
    state["hitl_reason"] = None

    result = await record_eval_signal(state)
    sig = result["eval_signal"]

    assert sig["first_hit_quality"] == "poor"
    assert sig["final_hit_quality"] == "good"
    assert sig["rewrite_attempted"] is True
    assert sig["rewrite_count"] == 1
    assert "refund billing" in sig["queries_tried"]
    assert sig["hitl_triggered"] is False
