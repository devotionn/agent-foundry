"""
Tests for the agent State contract — TypedDict structure, reducers, build_initial_state.
"""
import operator
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', '..', '..', 'packages'))

import pytest
from agent.state import TicketState, build_initial_state, Chunk, GradedChunk, _add_tokens


def test_build_initial_state_keys():
    state = build_initial_state(
        ticket_id="t-001",
        run_id="run-001",
        subject="Test",
        body="Body",
        customer_email="c@example.com",
    )
    # All required keys must be present
    required = [
        "ticket_id", "run_id", "subject", "body", "customer_email",
        "category", "priority", "risk_flags", "retrieved_chunks",
        "graded_chunks", "draft_content", "policy_flags", "blocking_flags",
        "pipeline_status", "step_logs", "total_prompt_tokens",
    ]
    for key in required:
        assert key in state, f"Missing key: {key}"


def test_build_initial_state_defaults():
    state = build_initial_state(
        ticket_id="t-001", run_id="r-001",
        subject="s", body="b", customer_email="x@y.com",
    )
    assert state["pipeline_status"] == "running"
    assert state["total_prompt_tokens"] == 0
    assert state["total_completion_tokens"] == 0
    assert state["normalize_skipped"] is False
    assert state["classify_failed"] is False
    assert state["policy_passed"] is True
    assert state["rewrite_count"] == 0
    assert state["risk_flags"] == []
    assert state["retrieved_chunks"] == []
    assert state["step_logs"] == []


def test_build_initial_state_source_channel_default():
    state = build_initial_state(
        ticket_id="t", run_id="r", subject="s", body="b", customer_email="e@e.com"
    )
    assert state["source_channel"] == "api"


def test_build_initial_state_custom_channel():
    state = build_initial_state(
        ticket_id="t", run_id="r", subject="s", body="b",
        customer_email="e@e.com", source_channel="email"
    )
    assert state["source_channel"] == "email"


def test_list_append_reducer_semantics():
    """Verify operator.add works as list append (the reducer used in TicketState)."""
    existing = [1, 2]
    new = [3, 4]
    result = operator.add(existing, new)
    assert result == [1, 2, 3, 4]


def test_token_accumulator():
    """Custom token reducer must sum values."""
    assert _add_tokens(100, 50) == 150
    assert _add_tokens(0, 200) == 200


def test_chunk_dataclass():
    chunk = Chunk(
        id="c-001", content="Some text", source="billing-faq",
        doc_id="d-001", chunk_index=0, similarity=0.87,
    )
    assert chunk.similarity == 0.87
    assert chunk.source == "billing-faq"


def test_graded_chunk_dataclass():
    gc = GradedChunk(
        chunk_id="c-001", content="text", source="billing-faq",
        similarity=0.87, relevance_score=0.9,
        relevance_reason="Directly answers the question",
        citation_label="[1]",
    )
    assert gc.citation_label == "[1]"
    assert gc.relevance_score == 0.9
