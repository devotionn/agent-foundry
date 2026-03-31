"""
Unit tests for the LangGraph research workflow (Phase 3 — Evidence Ledger).

Verify:
  - StateGraph compiles with all 9 nodes
  - Each node honours its input/output contract
  - The full graph produces evidence_candidates, report_markdown, step_logs
  - needs_review flag is set correctly by apply_human_review
  - Streaming yields exactly 9 chunks (one per node)
"""
from __future__ import annotations

import asyncio
import re

import pytest

from packages.agent.nodes import (
    apply_human_review,
    draft_report,
    gather_file_evidence,
    gather_web_evidence,
    ingest_brief,
    merge_evidence,
    plan_research,
    route_tools,
    synthesize_findings,
)
from packages.agent.state import ResearchState
from packages.agent.workflow import build_graph, initial_state


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────


def _base_state(**overrides) -> ResearchState:
    s = initial_state(
        task_id="task-001",
        run_id="run-001",
        brief="Analyse the competitive landscape for cloud storage providers in 2024.",
    )
    s.update(overrides)  # type: ignore[typeddict-item]
    return s


def _candidate(uri: str = "https://example.com", score: float = 0.8) -> dict:
    return {
        "source_type": "web_search",
        "source_uri": uri,
        "title": f"Article at {uri}",
        "excerpt": "Some relevant excerpt.",
        "score": score,
        "domain": "example.com",
        "metadata": {},
    }


# ─────────────────────────────────────────────────────────────────────────────
# Graph compilation
# ─────────────────────────────────────────────────────────────────────────────


def test_graph_compiles():
    graph = build_graph()
    assert graph is not None


# ─────────────────────────────────────────────────────────────────────────────
# ingest_brief
# ─────────────────────────────────────────────────────────────────────────────


def test_ingest_brief_normalises_whitespace():
    state = _base_state(brief="  hello world  ")
    delta = asyncio.run(ingest_brief(state))
    assert delta["brief"] == "hello world"
    assert delta["step_logs"][-1]["step"] == "ingest_brief"
    assert delta["step_logs"][-1]["status"] == "ok"


def test_ingest_brief_empty_raises():
    state = _base_state(brief="   ")
    with pytest.raises(ValueError, match="empty"):
        asyncio.run(ingest_brief(state))


# ─────────────────────────────────────────────────────────────────────────────
# plan_research
# ─────────────────────────────────────────────────────────────────────────────


def test_plan_research_returns_list():
    state = _base_state()
    delta = asyncio.run(plan_research(state))
    assert isinstance(delta["plan"], list)
    assert len(delta["plan"]) > 0
    assert all(isinstance(q, str) for q in delta["plan"])
    assert delta["step_logs"][-1]["step"] == "plan_research"


# ─────────────────────────────────────────────────────────────────────────────
# route_tools
# ─────────────────────────────────────────────────────────────────────────────


def test_route_tools_creates_tool_plan():
    state = _base_state(plan=["What is cloud storage market size?", "Who are the top vendors?"])
    delta = asyncio.run(route_tools(state))
    plan = delta["tool_plan"]
    assert isinstance(plan, list)
    assert len(plan) >= 2
    assert all("tool" in entry and "query" in entry for entry in plan)
    tools_used = {e["tool"] for e in plan}
    assert "web_search" in tools_used
    assert delta["step_logs"][-1]["step"] == "route_tools"


def test_route_tools_includes_file_search():
    state = _base_state(plan=["Q1?", "Q2?", "Q3?", "Q4?"])
    delta = asyncio.run(route_tools(state))
    tools = [e["tool"] for e in delta["tool_plan"]]
    assert "file_search" in tools


# ─────────────────────────────────────────────────────────────────────────────
# gather_web_evidence
# ─────────────────────────────────────────────────────────────────────────────


def test_gather_web_evidence_returns_evidence():
    state = _base_state(
        tool_plan=[
            {"tool": "web_search", "query": "cloud storage market trends"},
        ]
    )
    delta = asyncio.run(gather_web_evidence(state))
    assert "web_evidence" in delta
    assert isinstance(delta["web_evidence"], list)
    assert len(delta["web_evidence"]) > 0
    # Each item should be a dict with required keys
    for item in delta["web_evidence"]:
        assert "source_type" in item
        assert "source_uri" in item
        assert item["source_type"] == "web_search"
    assert delta["step_logs"][-1]["step"] == "gather_web_evidence"


def test_gather_web_evidence_skips_non_web_queries():
    """file_search entries in tool_plan should be ignored by gather_web_evidence."""
    state = _base_state(
        tool_plan=[
            {"tool": "file_search", "query": "internal docs"},
        ]
    )
    delta = asyncio.run(gather_web_evidence(state))
    assert delta["web_evidence"] == []


# ─────────────────────────────────────────────────────────────────────────────
# gather_file_evidence
# ─────────────────────────────────────────────────────────────────────────────


def test_gather_file_evidence_returns_evidence():
    state = _base_state(
        tool_plan=[
            {"tool": "file_search", "query": "internal storage policy"},
        ]
    )
    delta = asyncio.run(gather_file_evidence(state))
    assert "file_evidence" in delta
    assert len(delta["file_evidence"]) > 0
    for item in delta["file_evidence"]:
        assert item["source_type"] == "file_search"
    assert delta["step_logs"][-1]["step"] == "gather_file_evidence"


def test_gather_file_evidence_skips_web_queries():
    state = _base_state(
        tool_plan=[{"tool": "web_search", "query": "web-only"}]
    )
    delta = asyncio.run(gather_file_evidence(state))
    assert delta["file_evidence"] == []


# ─────────────────────────────────────────────────────────────────────────────
# merge_evidence
# ─────────────────────────────────────────────────────────────────────────────


def test_merge_evidence_combines_both_channels():
    web = [_candidate("https://web.com/1", 0.9)]
    file = [_candidate("file://doc.pdf", 0.7)]
    state = _base_state(web_evidence=web, file_evidence=file)
    delta = asyncio.run(merge_evidence(state))
    uris = {e["source_uri"] for e in delta["evidence_candidates"]}
    assert "https://web.com/1" in uris
    assert "file://doc.pdf" in uris
    assert delta["step_logs"][-1]["step"] == "merge_evidence"


def test_merge_evidence_deduplicates_by_uri():
    dup = _candidate("https://same.com/page", 0.9)
    state = _base_state(web_evidence=[dup], file_evidence=[dup])
    delta = asyncio.run(merge_evidence(state))
    uris = [e["source_uri"] for e in delta["evidence_candidates"]]
    assert uris.count("https://same.com/page") == 1


def test_merge_evidence_sorts_by_score_descending():
    web = [_candidate("https://low.com", 0.3)]
    file = [_candidate("https://high.com", 0.95)]
    state = _base_state(web_evidence=web, file_evidence=file)
    delta = asyncio.run(merge_evidence(state))
    scores = [e["score"] for e in delta["evidence_candidates"]]
    assert scores == sorted(scores, reverse=True)


# ─────────────────────────────────────────────────────────────────────────────
# synthesize_findings
# ─────────────────────────────────────────────────────────────────────────────


def test_synthesize_findings_produces_text():
    candidates = [_candidate(f"https://ex.com/{i}") for i in range(3)]
    state = _base_state(evidence_candidates=candidates, plan=["Q1?"])
    delta = asyncio.run(synthesize_findings(state))
    assert "findings" in delta
    assert len(delta["findings"]) > 0
    assert delta["step_logs"][-1]["step"] == "synthesize_findings"


# ─────────────────────────────────────────────────────────────────────────────
# draft_report
# ─────────────────────────────────────────────────────────────────────────────


def test_draft_report_contains_citations():
    candidates = [
        _candidate(f"https://source{i}.com/p", 0.9 - i * 0.05)
        for i in range(4)
    ]
    state = _base_state(
        evidence_candidates=candidates,
        plan=["Q1?", "Q2?"],
        findings="Some key findings text.",
    )
    delta = asyncio.run(draft_report(state))
    report = delta["report_markdown"]
    assert "# Research Report" in report
    assert "## References" in report
    # Should have inline [N] citations
    citations = re.findall(r"\[\d+\]", report)
    assert len(citations) > 0
    assert delta["step_logs"][-1]["step"] == "draft_report"


def test_draft_report_includes_brief():
    state = _base_state(
        evidence_candidates=[_candidate()],
        findings="findings",
        plan=["Q?"],
    )
    delta = asyncio.run(draft_report(state))
    assert "cloud storage" in delta["report_markdown"].lower()


# ─────────────────────────────────────────────────────────────────────────────
# apply_human_review
# ─────────────────────────────────────────────────────────────────────────────


def test_apply_human_review_flags_insufficient_evidence():
    # 0 evidence items → heuristics triggers NEEDS_REVIEW
    state = _base_state(
        evidence_candidates=[],
        tool_plan=[{"tool": "web_search", "query": "q"}],
        tool_errors=[],
        report_markdown="# Report\n\n[1] citation\n[2] citation\n\n## References\n",
    )
    delta = asyncio.run(apply_human_review(state))
    assert delta["needs_review"] is True
    assert len(delta["review_reasons"]) > 0
    assert delta["step_logs"][-1]["step"] == "apply_human_review"


def test_apply_human_review_passes_healthy_state():
    candidates = [
        {"source_type": "web", "source_uri": f"https://ex.com/{i}",
         "title": "T", "excerpt": "E", "score": 0.9, "domain": "d", "metadata": {}}
        for i in range(5)
    ]
    report = "# Report\n\nFinding [1] and [2] and [3].\n\n[1] R1\n[2] R2\n[3] R3\n"
    state = _base_state(
        evidence_candidates=candidates,
        tool_plan=[{"tool": "web_search", "query": "q"}] * 4,
        tool_errors=[],
        report_markdown=report,
    )
    delta = asyncio.run(apply_human_review(state))
    assert delta["needs_review"] is False
    assert delta["review_reasons"] == []


# ─────────────────────────────────────────────────────────────────────────────
# Full workflow
# ─────────────────────────────────────────────────────────────────────────────


def test_full_workflow_produces_evidence_and_report():
    graph = build_graph()
    state = _base_state()
    final = asyncio.run(graph.ainvoke(state))

    assert len(final["plan"]) > 0
    assert len(final["tool_plan"]) > 0
    assert len(final["evidence_candidates"]) > 0
    assert "# Research Report" in final["report_markdown"]
    assert "## References" in final["report_markdown"]


def test_full_workflow_step_logs_has_nine_entries():
    graph = build_graph()
    final = asyncio.run(graph.ainvoke(_base_state()))
    step_names = [e["step"] for e in final["step_logs"]]
    expected = (
        "ingest_brief", "plan_research", "route_tools",
        "gather_web_evidence", "gather_file_evidence", "merge_evidence",
        "synthesize_findings", "draft_report", "apply_human_review",
    )
    for name in expected:
        assert name in step_names, f"Missing step: {name}"
    assert len(step_names) == 9


def test_full_workflow_streaming_yields_nine_chunks():
    graph = build_graph()

    async def _stream():
        chunks = []
        async for chunk in graph.astream(_base_state()):
            chunks.append(chunk)
        return chunks

    chunks = asyncio.run(_stream())
    assert len(chunks) == 9
    node_names = [next(iter(c.keys())) for c in chunks]
    assert "ingest_brief" in node_names
    assert "apply_human_review" in node_names


def test_full_workflow_evidence_candidates_deduplicated():
    """Cross-check: merged evidence has unique URIs."""
    graph = build_graph()
    final = asyncio.run(graph.ainvoke(_base_state()))
    uris = [e["source_uri"] for e in final["evidence_candidates"]]
    assert len(uris) == len(set(uris)), "Duplicate source_uris in evidence_candidates"


# -----------------------------------------------------------------------------
# LLM governance records
# -----------------------------------------------------------------------------


def test_plan_research_emits_llm_call_record():
    """plan_research must add an llm_calls entry with required fields."""
    state = _base_state()
    delta = asyncio.run(plan_research(state))
    assert "llm_calls" in delta
    assert len(delta["llm_calls"]) == 1
    record = delta["llm_calls"][0]
    for field in ("node_name", "model_name", "prompt_version",
                  "temperature", "max_tokens", "prompt_tokens",
                  "completion_tokens", "duration_ms"):
        assert field in record, f"llm_calls record missing field: {field}"
    assert record["node_name"] == "plan_research"
    # error_type may be None (mock path) but must be present
    assert "error_type" in record


def test_route_tools_emits_llm_call_record():
    state = _base_state(plan=["Q1?", "Q2?"])
    delta = asyncio.run(route_tools(state))
    assert len(delta["llm_calls"]) == 1
    assert delta["llm_calls"][0]["node_name"] == "route_tools"
    assert "error_type" in delta["llm_calls"][0]


def test_synthesize_findings_emits_llm_call_record():
    candidates = [_candidate(f"https://ex.com/{i}") for i in range(2)]
    state = _base_state(evidence_candidates=candidates, plan=["Q1?"])
    delta = asyncio.run(synthesize_findings(state))
    assert len(delta["llm_calls"]) == 1
    assert delta["llm_calls"][0]["node_name"] == "synthesize_findings"
    assert "error_type" in delta["llm_calls"][0]


def test_draft_report_emits_llm_call_record():
    candidates = [_candidate(f"https://ex.com/{i}") for i in range(2)]
    state = _base_state(
        evidence_candidates=candidates,
        plan=["Q1?"],
        findings="Some findings.",
    )
    delta = asyncio.run(draft_report(state))
    assert len(delta["llm_calls"]) == 1
    assert delta["llm_calls"][0]["node_name"] == "draft_report"
    assert "error_type" in delta["llm_calls"][0]


def test_full_workflow_has_four_llm_call_records():
    """plan_research + route_tools + synthesize_findings + draft_report = 4 LLM calls."""
    graph = build_graph()
    final = asyncio.run(graph.ainvoke(_base_state()))
    assert len(final["llm_calls"]) == 4
    node_names = [r["node_name"] for r in final["llm_calls"]]
    assert "plan_research" in node_names
    assert "route_tools" in node_names
    assert "synthesize_findings" in node_names
    assert "draft_report" in node_names


def test_mock_llm_call_error_type_is_none():
    """In mock mode, error_type must be None (no failure occurred)."""
    state = _base_state()
    delta = asyncio.run(plan_research(state))
    assert delta["llm_calls"][0]["error_type"] is None


def test_gather_web_evidence_stores_kind_on_connector_error():
    """Connector errors in gather_web_evidence must include 'kind' field."""
    from packages.connectors.mock import MockConnector
    import unittest.mock as mock

    # Patch WebSearchConnector.search_safe to raise a typed ConnectorError
    from packages.connectors.base import ConnectorError, ConnectorErrorKind
    state = _base_state(
        tool_plan=[{"tool": "web_search", "query": "test query"}]
    )

    async def _failing_search(q, max_results=5):
        raise ConnectorError("web_search", "simulated timeout", query=q,
                             kind=ConnectorErrorKind.timeout)

    with mock.patch(
        "packages.agent.nodes.WebSearchConnector.search_safe",
        side_effect=_failing_search,
    ):
        delta = asyncio.run(gather_web_evidence(state))

    assert len(delta["tool_errors"]) == 1
    err = delta["tool_errors"][0]
    assert err["kind"] == "timeout"
    assert err["query"] == "test query"


# -----------------------------------------------------------------------------
# Prompt version consistency
# -----------------------------------------------------------------------------


def test_prompt_version_from_state_propagates_to_llm_call_record():
    """Nodes must read prompt_version from state, not hardcode it."""
    state = _base_state()
    state["prompt_version"] = "v99-test"
    delta = asyncio.run(plan_research(state))
    assert delta["llm_calls"][0]["prompt_version"] == "v99-test", (
        "plan_research must use state['prompt_version'], not a hardcoded string"
    )


def test_all_llm_nodes_inherit_same_prompt_version():
    """All 4 LLM nodes in one workflow run must produce the same prompt_version."""
    state = _base_state()
    state["prompt_version"] = "v42"
    graph = build_graph()
    final = asyncio.run(graph.ainvoke(state))
    versions = {r["prompt_version"] for r in final["llm_calls"]}
    assert versions == {"v42"}, (
        f"Expected all llm_calls to carry prompt_version='v42', got: {versions}"
    )


def test_initial_state_prompt_version_default():
    """initial_state() without prompt_version uses settings.default_prompt_version."""
    from apps.api.config import get_settings
    s = initial_state(task_id="t", run_id="r", brief="b")
    assert s["prompt_version"] == get_settings().default_prompt_version


def test_initial_state_prompt_version_custom():
    """initial_state() accepts a custom prompt_version."""
    s = initial_state(task_id="t", run_id="r", brief="b", prompt_version="v2")
    assert s["prompt_version"] == "v2"


def test_route_tools_uses_state_prompt_version():
    """route_tools node must use state['prompt_version']."""
    state = _base_state(plan=["Q1?", "Q2?"])
    state["prompt_version"] = "v-route-test"
    delta = asyncio.run(route_tools(state))
    assert delta["llm_calls"][0]["prompt_version"] == "v-route-test"


def test_synthesize_findings_uses_state_prompt_version():
    """synthesize_findings node must use state['prompt_version']."""
    candidates = [_candidate(f"https://ex.com/{i}") for i in range(2)]
    state = _base_state(evidence_candidates=candidates, plan=["Q1?"])
    state["prompt_version"] = "v-synth-test"
    delta = asyncio.run(synthesize_findings(state))
    assert delta["llm_calls"][0]["prompt_version"] == "v-synth-test"


def test_draft_report_uses_state_prompt_version():
    """draft_report node must use state['prompt_version']."""
    candidates = [_candidate(f"https://ex.com/{i}") for i in range(2)]
    state = _base_state(
        evidence_candidates=candidates, plan=["Q1?"], findings="Some findings."
    )
    state["prompt_version"] = "v-draft-test"
    delta = asyncio.run(draft_report(state))
    assert delta["llm_calls"][0]["prompt_version"] == "v-draft-test"


# ── Prompt storage governance (llm_call unit tests) ──────────────────────────

class TestPromptStorageGovernance:
    """Four scenarios: storage on, off, transport-error fallback, schema_error."""

    def _call(self, store_on: bool, monkeypatch, force_error: str | None = None):
        """Helper: run llm_call() with storage setting and optional injected error."""
        from apps.api.config import get_settings
        from packages.shared.llm import llm_call, PlanOutput, _mock_plan

        settings = get_settings()
        monkeypatch.setattr(settings, "store_full_prompts", store_on)

        if force_error == "transport_error":
            # Force the non-mock path by naming a non-mock model and making
            # _call_real_llm raise a RuntimeError immediately.
            import packages.shared.llm as _llm_mod
            async def _fail(*a, **kw):
                raise RuntimeError("simulated transport_error")
            monkeypatch.setattr(_llm_mod, "_call_real_llm", _fail)
            model = "gpt-test"
        elif force_error == "schema_error":
            import packages.shared.llm as _llm_mod
            async def _bad_json(*a, **kw):
                return "NOT_VALID_JSON"
            monkeypatch.setattr(_llm_mod, "_call_real_llm", _bad_json)
            model = "gpt-test"
        else:
            model = "mock"

        _, record = asyncio.run(
            llm_call(
                node_name="plan_research",
                prompt="Brief: What is AI? api_key=sk-SENSITIVE",
                output_schema=PlanOutput,
                mock_fn=_mock_plan,
                mock_args=("What is AI?",),
                model_name=model,
                prompt_version="v1",
            )
        )
        return record

    def test_storage_off_yields_null_prompt_text(self, monkeypatch):
        """store_full_prompts=False: both text fields must be None."""
        record = self._call(store_on=False, monkeypatch=monkeypatch)
        assert record["prompt_text"] is None, (
            f"store_off: prompt_text must be None, got {record['prompt_text']!r}"
        )
        assert record["completion_text"] is None, (
            f"store_off: completion_text must be None, got {record['completion_text']!r}"
        )

    def test_storage_on_stores_prompt_and_completion(self, monkeypatch):
        """store_full_prompts=True: both prompt_text and completion_text must be non-null."""
        record = self._call(store_on=True, monkeypatch=monkeypatch)
        assert record["prompt_text"] is not None and len(record["prompt_text"]) > 0, (
            "store_on: prompt_text must be stored and non-empty"
        )
        assert record["completion_text"] is not None and len(record["completion_text"]) > 0, (
            "store_on: completion_text must be stored (mock serialises to JSON)"
        )

    def test_storage_on_scrubs_sensitive_values(self, monkeypatch):
        """store_full_prompts=True: prompt_text must not contain raw sensitive values."""
        record = self._call(store_on=True, monkeypatch=monkeypatch)
        # The prompt contains 'api_key=sk-SENSITIVE'; that must be redacted
        assert "sk-SENSITIVE" not in (record["prompt_text"] or ""), (
            "prompt_text must not contain raw api_key value — scrubbing failed"
        )

    def test_transport_error_fallback_stores_prompt_not_completion(self, monkeypatch):
        """On transport error with store_full_prompts=True: prompt stored, completion null, error_type set."""
        record = self._call(store_on=True, monkeypatch=monkeypatch, force_error="transport_error")
        assert record["error_type"] == "transport_error", (
            f"Expected error_type='transport_error', got {record['error_type']!r}"
        )
        assert record["prompt_text"] is not None, (
            "transport_error: prompt_text should still be stored"
        )
        assert record["completion_text"] is None, (
            "transport_error: completion_text must be None (no LLM output available)"
        )

    def test_schema_error_fallback_stores_both(self, monkeypatch):
        """On schema_error with store_full_prompts=True: both prompt and raw completion stored."""
        record = self._call(store_on=True, monkeypatch=monkeypatch, force_error="schema_error")
        assert record["error_type"] == "schema_error", (
            f"Expected error_type='schema_error', got {record['error_type']!r}"
        )
        assert record["prompt_text"] is not None, (
            "schema_error: prompt_text should be stored"
        )
        assert record["completion_text"] is not None, (
            "schema_error: completion_text should be stored (raw LLM output available)"
        )

    # ── storage_was_enabled flag ──────────────────────────────────────────

    def test_storage_on_sets_storage_was_enabled_true(self, monkeypatch):
        """When store_full_prompts=True, record['storage_was_enabled'] must be True."""
        record = self._call(store_on=True, monkeypatch=monkeypatch)
        assert record["storage_was_enabled"] is True, (
            "storage_was_enabled must be True when store_full_prompts=True"
        )

    def test_storage_off_sets_storage_was_enabled_false(self, monkeypatch):
        """When store_full_prompts=False, record['storage_was_enabled'] must be False."""
        record = self._call(store_on=False, monkeypatch=monkeypatch)
        assert record["storage_was_enabled"] is False, (
            "storage_was_enabled must be False when store_full_prompts=False"
        )

    def test_transport_error_still_sets_storage_was_enabled_true(self, monkeypatch):
        """On transport error with storage on, storage_was_enabled is still True
        so the frontend can attribute null completion_text to call failure, not config."""
        record = self._call(
            store_on=True, monkeypatch=monkeypatch, force_error="transport_error"
        )
        assert record["storage_was_enabled"] is True
        assert record["error_type"] == "transport_error"
        assert record["completion_text"] is None, (
            "completion_text must be null when transport_error (no LLM output)"
        )

    def test_schema_error_sets_storage_was_enabled_true(self, monkeypatch):
        """On schema_error with storage on, storage_was_enabled is True and
        raw completion text is stored for forensics."""
        record = self._call(
            store_on=True, monkeypatch=monkeypatch, force_error="schema_error"
        )
        assert record["storage_was_enabled"] is True
        assert record["error_type"] == "schema_error"
        assert record["completion_text"] is not None, (
            "schema_error: raw completion text should be stored for forensics"
        )

    # ── Static scrubbing patterns ─────────────────────────────────────────

    def test_scrub_bearer_token(self):
        """scrub_text must redact HTTP Bearer tokens regardless of field names."""
        from packages.shared.telemetry import scrub_text
        text = "Authorization: Bearer sk-abc123456789XYZ and more text"
        result = scrub_text(text, "")
        assert "sk-abc123456789XYZ" not in result, (
            "Bearer token value must be redacted by static scrub pattern"
        )
        assert "Bearer [REDACTED]" in result

    def test_scrub_openai_style_key(self):
        """scrub_text must redact sk-<key> API key patterns."""
        from packages.shared.telemetry import scrub_text
        text = "Use API key sk-proj-abc123456789def to authenticate"
        result = scrub_text(text, "")
        assert "sk-proj-abc123456789def" not in result
        assert "[KEY_REDACTED]" in result

    def test_scrub_field_based_and_static_combined(self, monkeypatch):
        """Both field-based and static scrubbing run together."""
        from packages.shared.telemetry import scrub_text
        text = 'Brief contains "password": "hunter2" and Bearer real-token-abc123'
        result = scrub_text(text, "password")
        assert "hunter2" not in result
        assert "real-token-abc123" not in result

