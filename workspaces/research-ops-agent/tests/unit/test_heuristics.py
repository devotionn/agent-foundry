"""Unit tests for HITL heuristics (packages/agent/heuristics.py).

Covers all three heuristic checks and the main check_needs_review entrypoint.
Tests use monkeypatch to override threshold constants where needed.
"""
from __future__ import annotations

import pytest

from packages.agent import heuristics
from packages.agent.heuristics import (
    MIN_CITATION_COUNT,
    MIN_EVIDENCE_COUNT,
    MAX_TOOL_ERROR_RATE,
    check_needs_review,
)


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────


def _make_candidate(score: float = 0.8) -> dict:
    return {
        "source_type": "web_search",
        "source_uri": f"https://example.com/{score}",
        "title": "Test",
        "excerpt": "Test excerpt.",
        "score": score,
        "domain": "example.com",
        "metadata": {},
    }


def _make_tool_call(tool: str = "web_search") -> dict:
    return {"tool": tool, "query": "test query"}


def _make_state(
    n_evidence: int = 5,
    n_errors: int = 0,
    n_tool_calls: int = 4,
    citation_count: int = 5,
) -> dict:
    """Build a minimal state dict for heuristic testing."""
    evidence = [_make_candidate() for _ in range(n_evidence)]
    errors = [{"connector": "web", "error": "fail", "query": "q"} for _ in range(n_errors)]
    tool_plan = [_make_tool_call() for _ in range(n_tool_calls)]

    # Produce a report markdown with exactly `citation_count` [N] citations
    citations = " ".join(f"[{i}]" for i in range(1, citation_count + 1))
    report = f"# Report\n\nFindings here {citations}\n\n## References\n"

    return {
        "evidence_candidates": evidence,
        "tool_errors": errors,
        "tool_plan": tool_plan,
        "report_markdown": report,
    }


# ─────────────────────────────────────────────────────────────────────────────
# Evidence count check
# ─────────────────────────────────────────────────────────────────────────────


def test_insufficient_evidence_triggers_review():
    state = _make_state(n_evidence=0)
    needs, reasons = check_needs_review(state)
    assert needs is True
    assert any("evidence" in r.lower() for r in reasons)


def test_exactly_min_evidence_does_not_trigger():
    state = _make_state(n_evidence=MIN_EVIDENCE_COUNT)
    needs, reasons = check_needs_review(state)
    evidence_triggered = any("evidence" in r.lower() for r in reasons)
    assert not evidence_triggered


def test_sufficient_evidence_no_evidence_reason():
    state = _make_state(n_evidence=MIN_EVIDENCE_COUNT + 3)
    needs, reasons = check_needs_review(state)
    assert not any("evidence" in r.lower() for r in reasons)


def test_evidence_count_threshold_overridable(monkeypatch):
    """Threshold override via monkeypatch is used in integration tests."""
    monkeypatch.setattr(heuristics, "MIN_EVIDENCE_COUNT", 100)
    state = _make_state(n_evidence=5)
    needs, reasons = check_needs_review(state)
    assert needs is True
    assert any("evidence" in r.lower() for r in reasons)


# ─────────────────────────────────────────────────────────────────────────────
# Tool error rate check
# ─────────────────────────────────────────────────────────────────────────────


def test_high_error_rate_triggers_review():
    # 4 errors out of 4 calls = 100% error rate (>= 50% threshold)
    state = _make_state(n_errors=4, n_tool_calls=4, n_evidence=MIN_EVIDENCE_COUNT)
    needs, reasons = check_needs_review(state)
    assert any("error" in r.lower() for r in reasons)


def test_acceptable_error_rate_no_review():
    # 1 error out of 4 calls = 25% error rate (< 50%)
    state = _make_state(n_errors=1, n_tool_calls=4, n_evidence=MIN_EVIDENCE_COUNT)
    needs, reasons = check_needs_review(state)
    assert not any("error rate" in r.lower() for r in reasons)


def test_zero_tool_calls_no_error_rate_trigger():
    """No tool plan → error rate check should be skipped."""
    state = _make_state(n_tool_calls=0, n_errors=0, n_evidence=MIN_EVIDENCE_COUNT)
    needs, reasons = check_needs_review(state)
    assert not any("error rate" in r.lower() for r in reasons)


def test_exactly_max_error_rate_triggers(monkeypatch):
    monkeypatch.setattr(heuristics, "MAX_TOOL_ERROR_RATE", 0.5)
    # 2 errors / 4 calls = 50% which equals threshold → should trigger
    state = _make_state(n_errors=2, n_tool_calls=4, n_evidence=MIN_EVIDENCE_COUNT)
    needs, reasons = check_needs_review(state)
    assert any("error" in r.lower() for r in reasons)


# ─────────────────────────────────────────────────────────────────────────────
# Citation count check
# ─────────────────────────────────────────────────────────────────────────────


def test_no_citations_triggers_review():
    state = _make_state(n_evidence=MIN_EVIDENCE_COUNT, citation_count=0)
    needs, reasons = check_needs_review(state)
    assert any("citation" in r.lower() for r in reasons)


def test_one_citation_triggers_when_min_is_two():
    # MIN_CITATION_COUNT is 2 by default
    state = _make_state(n_evidence=MIN_EVIDENCE_COUNT, citation_count=1)
    needs, reasons = check_needs_review(state)
    assert any("citation" in r.lower() for r in reasons)


def test_sufficient_citations_no_citation_reason():
    state = _make_state(n_evidence=MIN_EVIDENCE_COUNT, citation_count=MIN_CITATION_COUNT)
    needs, reasons = check_needs_review(state)
    assert not any("citation" in r.lower() for r in reasons)


def test_citation_count_threshold_overridable(monkeypatch):
    monkeypatch.setattr(heuristics, "MIN_CITATION_COUNT", 20)
    state = _make_state(n_evidence=MIN_EVIDENCE_COUNT, citation_count=5)
    needs, reasons = check_needs_review(state)
    assert any("citation" in r.lower() for r in reasons)


# ─────────────────────────────────────────────────────────────────────────────
# Combined checks
# ─────────────────────────────────────────────────────────────────────────────


def test_all_checks_pass_returns_no_review():
    state = _make_state(
        n_evidence=MIN_EVIDENCE_COUNT + 2,
        n_errors=0,
        n_tool_calls=4,
        citation_count=MIN_CITATION_COUNT + 2,
    )
    needs, reasons = check_needs_review(state)
    assert needs is False
    assert reasons == []


def test_multiple_failures_returns_all_reasons():
    state = _make_state(
        n_evidence=0,       # triggers evidence check
        n_errors=4,         # triggers error rate check
        n_tool_calls=4,
        citation_count=0,   # triggers citation check
    )
    needs, reasons = check_needs_review(state)
    assert needs is True
    assert len(reasons) >= 2, f"Expected multiple reasons, got: {reasons}"


def test_check_needs_review_returns_bool():
    state = _make_state(n_evidence=5, citation_count=5)
    result = check_needs_review(state)
    assert isinstance(result, tuple)
    assert isinstance(result[0], bool)
    assert isinstance(result[1], list)
