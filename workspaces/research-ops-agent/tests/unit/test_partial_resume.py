"""Tests for partial resume node-skipping logic and reused_checkpoints tracking."""
import asyncio

import pytest

from packages.agent.nodes import (
    _RESUME_SKIP_SETS,
    _append_reused,
    _should_skip,
    draft_report,
    gather_file_evidence,
    gather_web_evidence,
    ingest_brief,
    merge_evidence,
    plan_research,
    route_tools,
    synthesize_findings,
)
from packages.agent.workflow import initial_state


# ─────────────────────────────────────────────────────────────────────────────
# _should_skip logic
# ─────────────────────────────────────────────────────────────────────────────

class TestShouldSkip:
    def test_no_resume_from_never_skips(self):
        state = initial_state("t", "r", "hello")
        for node in ["ingest_brief", "plan_research", "route_tools",
                     "draft_report", "synthesize_findings"]:
            assert _should_skip(state, node) is False

    def test_resume_from_plan_research_skips_ingest(self):
        state = initial_state("t", "r", "hello", resume_from="plan_research")
        assert _should_skip(state, "ingest_brief") is True
        assert _should_skip(state, "plan_research") is False
        assert _should_skip(state, "route_tools") is False

    def test_resume_from_route_tools_skips_earlier(self):
        state = initial_state("t", "r", "hello", resume_from="route_tools")
        assert _should_skip(state, "ingest_brief") is True
        assert _should_skip(state, "plan_research") is True
        assert _should_skip(state, "route_tools") is False

    def test_resume_from_draft_report_skips_gather_and_merge(self):
        state = initial_state("t", "r", "hello", resume_from="draft_report")
        assert _should_skip(state, "ingest_brief") is True
        assert _should_skip(state, "plan_research") is True
        assert _should_skip(state, "route_tools") is True
        assert _should_skip(state, "gather_web_evidence") is True
        assert _should_skip(state, "gather_file_evidence") is True
        assert _should_skip(state, "merge_evidence") is True
        # draft_report checkpoint does NOT skip synthesize_findings —
        # it re-runs synthesis with parent evidence to get fresh findings.
        assert _should_skip(state, "synthesize_findings") is False
        assert _should_skip(state, "draft_report") is False

    def test_resume_from_synthesize_findings_skips_all_before_draft(self):
        """synthesize_findings checkpoint skips everything up to and including
        synthesize_findings; only draft_report and apply_human_review re-run."""
        state = initial_state("t", "r", "hello", resume_from="synthesize_findings")
        for skipped in [
            "ingest_brief", "plan_research", "route_tools",
            "gather_web_evidence", "gather_file_evidence", "merge_evidence",
            "synthesize_findings",
        ]:
            assert _should_skip(state, skipped) is True, f"{skipped} should be skipped"
        # Only draft_report and apply_human_review should run
        assert _should_skip(state, "draft_report") is False
        assert _should_skip(state, "apply_human_review") is False

    def test_invalid_resume_from_does_not_skip(self):
        state = initial_state("t", "r", "hello", resume_from="nonexistent_node")
        for node in ["ingest_brief", "plan_research"]:
            assert _should_skip(state, node) is False

    # ── Skip set monotonicity ─────────────────────────────────────────────

    def test_route_tools_set_is_superset_of_plan_research(self):
        assert _RESUME_SKIP_SETS["plan_research"].issubset(_RESUME_SKIP_SETS["route_tools"])

    def test_draft_report_set_is_superset_of_route_tools(self):
        assert _RESUME_SKIP_SETS["route_tools"].issubset(_RESUME_SKIP_SETS["draft_report"])

    def test_synthesize_findings_set_is_superset_of_draft_report(self):
        assert _RESUME_SKIP_SETS["draft_report"].issubset(
            _RESUME_SKIP_SETS["synthesize_findings"]
        )

    def test_synthesize_findings_skipped_only_for_its_own_checkpoint(self):
        """synthesize_findings is NOT skipped for plan_research / route_tools /
        draft_report — only skipped for resume_from=synthesize_findings."""
        for checkpoint in ("plan_research", "route_tools", "draft_report"):
            state = initial_state("t", "r", "brief", resume_from=checkpoint)
            assert not _should_skip(state, "synthesize_findings"), (
                f"synthesize_findings should not be skipped for resume_from={checkpoint!r}"
            )
        # But IS skipped for its own checkpoint
        state = initial_state("t", "r", "brief", resume_from="synthesize_findings")
        assert _should_skip(state, "synthesize_findings") is True


# ─────────────────────────────────────────────────────────────────────────────
# Skipped node output shape
# ─────────────────────────────────────────────────────────────────────────────

class TestSkippedNodeOutput:
    def test_ingest_brief_skips_when_resume_from_plan(self):
        state = initial_state("t", "r", "test brief", resume_from="plan_research")
        result = asyncio.run(ingest_brief(state))
        logs = result.get("step_logs", [])
        assert any("skipped" in e.get("status", "") for e in logs)

    def test_plan_research_skips_when_resume_from_route_tools(self):
        state = initial_state("t", "r", "test brief", resume_from="route_tools")
        result = asyncio.run(plan_research(state))
        logs = result.get("step_logs", [])
        assert any("skipped" in e.get("status", "") for e in logs)

    def test_route_tools_runs_when_not_skipped(self):
        state = initial_state("t", "r", "test brief")
        plan_result = asyncio.run(plan_research(state))
        state.update(plan_result)
        result = asyncio.run(route_tools(state))
        assert len(result.get("tool_plan", [])) > 0

    def test_gather_web_evidence_skips_for_draft_report_resume(self):
        """gather_web_evidence returns only step_logs when skipped."""
        state = initial_state("t", "r", "test", resume_from="draft_report",
                              tool_plan=[{"tool": "web_search", "query": "x"}])
        result = asyncio.run(gather_web_evidence(state))
        assert any(e["status"] == "skipped" for e in result.get("step_logs", []))
        # Node was skipped — web_evidence must NOT appear in the returned delta
        assert "web_evidence" not in result

    def test_gather_file_evidence_skips_for_draft_report_resume(self):
        state = initial_state("t", "r", "test", resume_from="draft_report",
                              tool_plan=[{"tool": "file_search", "query": "x"}])
        result = asyncio.run(gather_file_evidence(state))
        assert any(e["status"] == "skipped" for e in result.get("step_logs", []))
        assert "file_evidence" not in result

    def test_merge_evidence_skips_for_draft_report_resume(self):
        """merge_evidence is skipped; pre-populated evidence_candidates survive intact."""
        pre_ev = [
            {"source_uri": "http://a.com", "score": 0.9, "title": "A", "excerpt": "X",
             "source_type": "web", "domain": "a.com"},
        ]
        state = initial_state("t", "r", "test", resume_from="draft_report",
                              evidence_candidates=pre_ev)
        result = asyncio.run(merge_evidence(state))
        assert any(e["status"] == "skipped" for e in result.get("step_logs", []))
        assert "evidence_candidates" not in result
        assert state["evidence_candidates"] == pre_ev

    def test_synthesize_findings_runs_with_prepopulated_evidence(self):
        """For draft_report resume, synthesize_findings re-runs with inherited evidence."""
        pre_ev = [
            {"source_uri": "http://b.com", "score": 0.8, "title": "B",
             "excerpt": "Some finding", "source_type": "web", "domain": "b.com"},
        ]
        state = initial_state("t", "r", "test brief", resume_from="draft_report",
                              evidence_candidates=pre_ev)
        result = asyncio.run(synthesize_findings(state))
        assert not any(e["status"] == "skipped" for e in result.get("step_logs", []))
        assert result.get("findings", "")

    def test_synthesize_findings_skips_for_synthesize_findings_resume(self):
        """synthesize_findings is skipped when resume_from=synthesize_findings."""
        state = initial_state("t", "r", "test brief",
                              resume_from="synthesize_findings",
                              findings="Pre-populated findings text.")
        result = asyncio.run(synthesize_findings(state))
        assert any(e["status"] == "skipped" for e in result.get("step_logs", []))
        # No new findings produced — delta must not overwrite pre-populated findings
        assert "findings" not in result


# ─────────────────────────────────────────────────────────────────────────────
# reused_checkpoints tracking
# ─────────────────────────────────────────────────────────────────────────────

class TestReusedCheckpointsTracking:
    """_append_reused helper and per-node accumulation."""

    def test_append_reused_empty_state(self):
        state = initial_state("t", "r", "brief")
        result = _append_reused(state, "ingest_brief")
        assert result == ["ingest_brief"]

    def test_append_reused_existing_list(self):
        state = initial_state("t", "r", "brief")
        state["reused_checkpoints"] = ["ingest_brief"]
        result = _append_reused(state, "plan_research")
        assert result == ["ingest_brief", "plan_research"]

    def test_append_reused_does_not_mutate_state(self):
        state = initial_state("t", "r", "brief")
        state["reused_checkpoints"] = ["ingest_brief"]
        _ = _append_reused(state, "plan_research")
        # original list unchanged
        assert state["reused_checkpoints"] == ["ingest_brief"]

    def test_ingest_brief_skip_emits_reused_checkpoints(self):
        state = initial_state("t", "r", "brief", resume_from="plan_research")
        result = asyncio.run(ingest_brief(state))
        assert "reused_checkpoints" in result
        assert "ingest_brief" in result["reused_checkpoints"]

    def test_plan_research_skip_emits_reused_checkpoints(self):
        state = initial_state("t", "r", "brief", resume_from="route_tools")
        result = asyncio.run(plan_research(state))
        assert "plan_research" in result.get("reused_checkpoints", [])

    def test_synthesize_findings_skip_emits_reused_checkpoints(self):
        state = initial_state("t", "r", "brief",
                              resume_from="synthesize_findings",
                              findings="Some findings")
        result = asyncio.run(synthesize_findings(state))
        assert "synthesize_findings" in result.get("reused_checkpoints", [])

    def test_reused_checkpoints_accumulate_across_nodes(self):
        """For draft_report resume, all gather node names end up in reused_checkpoints."""
        # Simulate accumulation across the skipped nodes for draft_report
        state = initial_state("t", "r", "brief", resume_from="draft_report",
                              tool_plan=[{"tool": "web_search", "query": "q"}])

        result1 = asyncio.run(ingest_brief(state))
        state.update(result1)
        result2 = asyncio.run(plan_research(state))
        state.update(result2)
        result3 = asyncio.run(route_tools(state))
        state.update(result3)
        result4 = asyncio.run(gather_web_evidence(state))
        state.update(result4)
        result5 = asyncio.run(gather_file_evidence(state))
        state.update(result5)
        result6 = asyncio.run(merge_evidence(state))
        state.update(result6)

        expected_skipped = {
            "ingest_brief", "plan_research", "route_tools",
            "gather_web_evidence", "gather_file_evidence", "merge_evidence",
        }
        assert set(state["reused_checkpoints"]) == expected_skipped

    def test_synthesize_findings_resume_accumulates_all_skipped(self):
        """synthesize_findings resume accumulates one extra skipped node."""
        state = initial_state("t", "r", "brief",
                              resume_from="synthesize_findings",
                              tool_plan=[{"tool": "web_search", "query": "q"}],
                              findings="pre-populated")

        for fn in [ingest_brief, plan_research, route_tools,
                   gather_web_evidence, gather_file_evidence,
                   merge_evidence, synthesize_findings]:
            result = asyncio.run(fn(state))
            state.update(result)

        expected_skipped = {
            "ingest_brief", "plan_research", "route_tools",
            "gather_web_evidence", "gather_file_evidence",
            "merge_evidence", "synthesize_findings",
        }
        assert set(state["reused_checkpoints"]) == expected_skipped

    def test_full_run_has_no_reused_checkpoints(self):
        """A fresh run (no resume_from) never sets reused_checkpoints."""
        state = initial_state("t", "r", "brief")
        for fn in [ingest_brief, plan_research]:
            result = asyncio.run(fn(state))
            assert "reused_checkpoints" not in result, (
                f"Node {fn.__name__} should not append to reused_checkpoints "
                "on a fresh run"
            )


# ─────────────────────────────────────────────────────────────────────────────
# Resume strategy comparisons
# ─────────────────────────────────────────────────────────────────────────────

class TestResumeStrategies:
    """Compare execution traces across the four resume strategies."""

    BRIEF = "Analyse quantum computing hardware trends 2024."

    def test_full_rerun_executes_all_nodes(self):
        """No resume_from → every node runs (none skipped)."""
        state = initial_state("t", "r", self.BRIEF)
        for node in [
            "ingest_brief", "plan_research", "route_tools",
            "gather_web_evidence", "gather_file_evidence",
            "merge_evidence", "synthesize_findings", "draft_report",
        ]:
            assert not _should_skip(state, node), f"{node} should not be skipped"

    def test_route_tools_preserves_pre_populated_plan(self):
        """route_tools rerun: plan_research is skipped; supplied plan is intact."""
        pre_plan = ["What drives quantum hardware?", "Who are the main vendors?"]
        state = initial_state("t", "r", self.BRIEF,
                              resume_from="route_tools", plan=pre_plan)
        assert _should_skip(state, "plan_research") is True
        assert state["plan"] == pre_plan
        assert not _should_skip(state, "route_tools")

    def test_route_tools_does_not_skip_gather_nodes(self):
        """route_tools rerun: gather nodes are NOT skipped."""
        state = initial_state("t", "r", self.BRIEF, resume_from="route_tools")
        for node in ["gather_web_evidence", "gather_file_evidence", "merge_evidence"]:
            assert not _should_skip(state, node)

    def test_draft_report_skips_gather_not_synthesize(self):
        """draft_report rerun: gather + merge skipped; synthesize + draft run."""
        state = initial_state("t", "r", self.BRIEF, resume_from="draft_report")
        for skipped in ["gather_web_evidence", "gather_file_evidence", "merge_evidence"]:
            assert _should_skip(state, skipped) is True
        for running in ["synthesize_findings", "draft_report", "apply_human_review"]:
            assert not _should_skip(state, running)

    def test_synthesize_findings_skips_one_more_node_than_draft_report(self):
        """synthesize_findings checkpoint skips exactly one more node than draft_report."""
        dr_set = _RESUME_SKIP_SETS["draft_report"]
        sf_set = _RESUME_SKIP_SETS["synthesize_findings"]
        extra_skipped = sf_set - dr_set
        assert extra_skipped == {"synthesize_findings"}

    def test_draft_report_resume_does_not_clear_evidence(self):
        """Pre-populated evidence_candidates are preserved after skipped merge."""
        pre_ev = [
            {"source_uri": f"http://e{i}.com", "score": 0.7, "title": f"E{i}",
             "excerpt": "text", "source_type": "web", "domain": "ex.com"}
            for i in range(5)
        ]
        state = initial_state("t", "r", self.BRIEF, resume_from="draft_report",
                              evidence_candidates=pre_ev)
        merge_result = asyncio.run(merge_evidence(state))
        assert "evidence_candidates" not in merge_result
        assert len(state["evidence_candidates"]) == 5

    def test_synthesize_findings_resume_uses_pre_populated_findings(self):
        """synthesize_findings checkpoint: pre-populated findings flow to draft_report."""
        pre_findings = "Key insight: quantum hardware is advancing rapidly."
        state = initial_state("t", "r", self.BRIEF,
                              resume_from="synthesize_findings",
                              findings=pre_findings)
        # Verify findings is in state before synthesize node runs (skipped)
        assert state["findings"] == pre_findings
        # After skip, findings delta is NOT returned (state unchanged)
        result = asyncio.run(synthesize_findings(state))
        assert "findings" not in result


    def test_four_strategies_produce_distinct_skip_sets(self):
        """Each strategy has a strictly distinct number of skipped nodes."""
        skipped_counts = {
            cp: len(skip_set)
            for cp, skip_set in _RESUME_SKIP_SETS.items()
        }
        # Monotonically increasing
        assert (skipped_counts["plan_research"]
                < skipped_counts["route_tools"]
                < skipped_counts["draft_report"]
                < skipped_counts["synthesize_findings"])


async def _astream(graph, state):
    chunks = []
    async for chunk in graph.astream(state):
        chunks.append(chunk)
    return chunks