"""HITL trigger heuristics — rule-based conditions that flag a run for human review.

These rules apply after the ``apply_human_review`` LangGraph node executes.
When any rule fires, the worker marks the run as ``NEEDS_REVIEW`` instead
of ``SUCCEEDED``, and an operator must explicitly approve/reject via the API.

Thresholds
----------
All thresholds are module-level constants so they are easy to override in tests
via ``monkeypatch`` or by importing and reassigning before the check.

Mock → Real upgrade
--------------------
Replace or extend the individual checker functions.  The main entry point
``check_needs_review(state)`` always returns ``(bool, list[str])`` — the
worker only cares about that contract.
"""
from __future__ import annotations

import re

# ── Configurable thresholds ───────────────────────────────────────────────────

MIN_EVIDENCE_COUNT: int = 3
"""Minimum number of evidence items required to proceed without review."""

MAX_TOOL_ERROR_RATE: float = 0.5
"""If (tool errors) / (total tool calls attempted) >= this, flag for review."""

MIN_CITATION_COUNT: int = 2
"""Minimum number of [N] inline citations that must appear in the report."""


# ── Individual checks ─────────────────────────────────────────────────────────


def _check_evidence_count(state: dict) -> str | None:
    n = len(state.get("evidence_candidates", []))
    if n < MIN_EVIDENCE_COUNT:
        return (
            f"Insufficient evidence: {n} item(s) collected "
            f"(minimum required: {MIN_EVIDENCE_COUNT})"
        )
    return None


def _check_tool_errors(state: dict) -> str | None:
    errors = state.get("tool_errors", [])
    tool_plan = state.get("tool_plan", [])
    if not tool_plan:
        return None
    rate = len(errors) / len(tool_plan)
    if rate >= MAX_TOOL_ERROR_RATE:
        return (
            f"High tool error rate: {len(errors)}/{len(tool_plan)} calls failed "
            f"({rate:.0%} ≥ threshold {MAX_TOOL_ERROR_RATE:.0%})"
        )
    return None


def _check_citations(state: dict) -> str | None:
    report = state.get("report_markdown", "")
    # Count [N] citation markers like [1], [2], [10]
    citation_count = len(re.findall(r"\[\d+\]", report))
    if citation_count < MIN_CITATION_COUNT:
        return (
            f"Report has only {citation_count} citation(s); "
            f"minimum required: {MIN_CITATION_COUNT}"
        )
    return None


# ── Main entry point ──────────────────────────────────────────────────────────


def check_needs_review(state: dict) -> tuple[bool, list[str]]:
    """Run all heuristic checks and return (needs_review, reasons).

    Parameters
    ----------
    state : dict
        The LangGraph ResearchState dict at the end of execution.

    Returns
    -------
    (True, [reason1, reason2, ...]) if any check fires.
    (False, []) if all checks pass.
    """
    reasons: list[str] = []
    for checker in (_check_evidence_count, _check_tool_errors, _check_citations):
        msg = checker(state)
        if msg:
            reasons.append(msg)
    return bool(reasons), reasons
