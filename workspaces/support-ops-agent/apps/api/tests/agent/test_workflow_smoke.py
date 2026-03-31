"""
Smoke test: run the stub workflow end-to-end.
Phase 1: verifies graph compiles and runs without exceptions.
Phase 3: verifies per-node StepLog emission and token accumulation.
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', '..', '..', 'packages'))
os.environ.setdefault("DASHSCOPE_API_KEY", "test-key")

import pytest
from agent.state import build_initial_state
from agent.workflow import workflow


@pytest.mark.asyncio
async def test_workflow_compiles():
    """The LangGraph graph must compile without errors."""
    assert workflow is not None


@pytest.mark.asyncio
async def test_workflow_smoke_run():
    """A minimal pipeline run must complete without raising."""
    initial = build_initial_state(
        ticket_id="t-smoke-001",
        run_id="run-smoke-001",
        subject="I need a refund",
        body="Please refund my last payment.",
        customer_email="smoke@test.com",
    )
    final = await workflow.ainvoke(initial)

    # Must reach a terminal pipeline_status
    assert final["pipeline_status"] in ("completed", "failed")
    # ticket_id must be preserved (immutable)
    assert final["ticket_id"] == "t-smoke-001"
    assert final["run_id"] == "run-smoke-001"


@pytest.mark.asyncio
async def test_workflow_stub_hitl_path():
    """Stub workflow routes to HITL (decide_next_step stub returns HITL)."""
    initial = build_initial_state(
        ticket_id="t-hitl-001",
        run_id="run-hitl-001",
        subject="Something complex",
        body="This is ambiguous.",
        customer_email="hitl@test.com",
    )
    final = await workflow.ainvoke(initial)

    # Phase 1 stub: decide_next_step always returns HITL
    assert final.get("next_step") == "HITL"


@pytest.mark.asyncio
async def test_workflow_preserves_immutable_fields():
    """subject/body/customer_email must not be modified by any node."""
    subject = "Original subject"
    body = "Original body text."
    email = "immutable@test.com"

    initial = build_initial_state(
        ticket_id="t-imm-001", run_id="run-imm-001",
        subject=subject, body=body, customer_email=email,
    )
    final = await workflow.ainvoke(initial)

    assert final["subject"] == subject
    assert final["body"] == body
    assert final["customer_email"] == email


@pytest.mark.asyncio
async def test_workflow_emits_step_logs():
    """Every node that runs must emit at least one StepLog entry."""
    initial = build_initial_state(
        ticket_id="t-sl-001",
        run_id="run-sl-001",
        subject="Billing question",
        body="I was charged twice this month.",
        customer_email="sl@test.com",
    )
    final = await workflow.ainvoke(initial)

    step_logs = final.get("step_logs") or []
    assert len(step_logs) >= 4, f"Expected >=4 step_logs, got {len(step_logs)}"

    node_names = {sl.node_name for sl in step_logs}
    for expected in ("ingest_ticket", "normalize_ticket", "classify_ticket", "decide_next_step"):
        assert expected in node_names, f"Missing StepLog for node '{expected}'"


@pytest.mark.asyncio
async def test_workflow_token_counters_non_negative():
    """Accumulated token counters must be >= 0 (0 in test env without real LLM)."""
    initial = build_initial_state(
        ticket_id="t-tok-001",
        run_id="run-tok-001",
        subject="Password reset",
        body="I cannot log in.",
        customer_email="tok@test.com",
    )
    final = await workflow.ainvoke(initial)

    assert (final.get("total_prompt_tokens") or 0) >= 0
    assert (final.get("total_completion_tokens") or 0) >= 0


@pytest.mark.asyncio
async def test_step_logs_have_sequence_order():
    """StepLog entries must have positive sequence_order values within expected range.

    Note: retrieve_knowledge (8), grade_retrieval (9), and rewrite_query_if_needed (10)
    can legitimately run more than once when the rewrite path is taken.
    sequence_order identifies *node type*, not execution instance.
    """
    initial = build_initial_state(
        ticket_id="t-seq-001",
        run_id="run-seq-001",
        subject="Return request",
        body="I want to return my order.",
        customer_email="seq@test.com",
    )
    final = await workflow.ainvoke(initial)

    step_logs = final.get("step_logs") or []
    assert step_logs, "No step_logs emitted"
    for sl in step_logs:
        assert sl.sequence_order > 0, f"sequence_order must be > 0, got {sl.sequence_order}"
        assert sl.sequence_order <= 20, f"sequence_order out of range: {sl.sequence_order}"
    # All *node names* (not sequence_order) must be from the known set
    known_nodes = {
        "ingest_ticket", "normalize_ticket", "classify_ticket", "score_priority",
        "score_risk", "merge_scores", "route_knowledge_domain", "retrieve_knowledge",
        "grade_retrieval", "rewrite_query_if_needed", "draft_response", "suggest_actions",
        "policy_check", "decide_next_step", "pause_for_human_review", "apply_human_review",
        "finalize_ticket", "escalate_case", "record_audit_event", "record_eval_signal",
    }
    for sl in step_logs:
        assert sl.node_name in known_nodes, f"Unknown node in step_logs: {sl.node_name!r}"


# ── Partial resume smoke tests ────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_draft_only_resume_skips_retrieval_nodes():
    """draft_response resume: when graded_chunks are pre-populated, the pipeline must skip
    retrieve_knowledge and grade_retrieval (observable via step_logs)."""
    from agent.state import GradedChunk

    # Simulate restored graded evidence from a previous run
    previous_evidence = [
        GradedChunk(
            chunk_id="chunk-prev-1",
            content="Refund policy: items may be returned within 30 days.",
            source="billing-faq",
            similarity=0.82,
            relevance_score=0.82,
            relevance_reason="restored from previous graded citations",
            citation_label="1",
            excerpt="Refund policy: items may be returned within 30 days.",
        )
    ]

    initial = build_initial_state(
        ticket_id="t-resume-draft-001",
        run_id="run-resume-draft-001",
        subject="Refund request",
        body="Please refund my order.",
        customer_email="resume@test.com",
        reject_context={"resume_from": "draft_response", "operator_hint": "Be concise"},
        graded_chunks_init=previous_evidence,
    )

    final = await workflow.ainvoke(initial)

    node_names = {sl.node_name for sl in (final.get("step_logs") or [])}
    # Must NOT have run the retrieval steps (skipped via conditional routing)
    assert "retrieve_knowledge" not in node_names, (
        "draft_response resume must skip retrieve_knowledge"
    )
    assert "grade_retrieval" not in node_names, (
        "draft_response resume must skip grade_retrieval"
    )
    # Must have run draft_response
    assert "draft_response" in node_names, "draft_response must still run"
    # graded_chunks must be preserved (the restored evidence)
    assert len(final.get("graded_chunks") or []) >= 1


@pytest.mark.asyncio
async def test_rewrite_resume_forces_rewrite_on_first_pass():
    """rewrite_query_if_needed resume: pipeline must include a rewrite step even when
    first-pass retrieval quality would normally be 'ok'."""
    initial = build_initial_state(
        ticket_id="t-resume-rewrite-001",
        run_id="run-resume-rewrite-001",
        subject="Billing question",
        body="I was charged twice this month.",
        customer_email="rewrite@test.com",
        reject_context={
            "resume_from": "rewrite_query_if_needed",
            "operator_hint": "Focus on duplicate charge scenario",
        },
    )

    final = await workflow.ainvoke(initial)

    node_names = [sl.node_name for sl in (final.get("step_logs") or [])]
    # rewrite_query_if_needed must have run (forced on first pass by _should_rewrite)
    assert "rewrite_query_if_needed" in node_names, (
        "rewrite_query_if_needed resume must always include a rewrite step"
    )
    # operator_hint must be reflected in state
    assert final.get("operator_hint") == "Focus on duplicate charge scenario"


@pytest.mark.asyncio
async def test_retrieve_knowledge_resume_does_full_run():
    """retrieve_knowledge resume: pipeline runs the full retrieve → grade → draft path."""
    initial = build_initial_state(
        ticket_id="t-resume-retrieve-001",
        run_id="run-resume-retrieve-001",
        subject="Technical support",
        body="My device won't turn on.",
        customer_email="fullrun@test.com",
        reject_context={"resume_from": "retrieve_knowledge", "operator_hint": ""},
    )

    final = await workflow.ainvoke(initial)

    node_names = {sl.node_name for sl in (final.get("step_logs") or [])}
    # Full retrieval path must run
    assert "retrieve_knowledge" in node_names
    assert "grade_retrieval" in node_names
    assert "draft_response" in node_names
