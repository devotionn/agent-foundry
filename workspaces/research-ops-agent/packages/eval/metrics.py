"""Offline eval metrics -- pure functions operating on a completed run state dict.

All metric functions accept a ``state`` dict and return a float in [0.0, 1.0]
(higher is better) unless noted.

Original metrics (structural)
------------------------------
planning_quality          -- number of research questions generated (normalised to 5)
tool_routing_accuracy     -- fraction of plan items that got a tool assignment,
                             optionally weighted by expected_tools coverage
evidence_relevance_mean   -- mean score of evidence candidates (already in [0,1])
citation_coverage         -- fraction of evidence items cited in the report
unsupported_claim_score   -- 1 - rate of [N] citations with no backing evidence
evidence_count_score      -- whether actual evidence count meets the case expectation
unnecessary_review_score  -- 1.0 when review outcome matches expected_review_behavior
resume_success_score      -- 1.0 when a resume run correctly skips earlier nodes

Quality metrics (research product depth)
-----------------------------------------
evidence_diversity_score     -- fraction of unique (source_type, domain) pairs;
                                measures breadth-of-source across evidence items
citation_precision_score     -- fraction of cited evidence items whose score is in
                                the top half of all candidates; rewards citing the
                                best-quality evidence, not just indexing everything
low_score_citation_rate      -- 1 - (fraction of cited items below median score);
                                penalises reports that heavily cite weak evidence
review_trigger_precision     -- when case expects approve: 1.0 if agent did NOT
                                trigger review; when case expects needs_review: 1.0
                                if agent DID trigger review; any: always 1.0
rerun_improvement_score      -- for resume cases: 1.0 if the resumed report is
                                non-empty and different from the parent report,
                                0.5 if identical (no improvement), 0.0 if empty
"""
from __future__ import annotations

import re
from typing import Any


# -- Structural metrics (existing) --------------------------------------------

def planning_quality(state: dict) -> float:
    """Score based on how many research questions were generated (target: 5)."""
    plan = state.get("plan", [])
    if not plan:
        return 0.0
    return min(len(plan) / 5.0, 1.0)


def tool_routing_accuracy(state: dict, case: dict[str, Any] | None = None) -> float:
    """Fraction of plan items that have at least one tool assignment.

    When *case* supplies ``expected_tools``, an additional tool-coverage score
    (fraction of expected tool types that appear in the actual ``tool_plan``)
    is averaged in to make the metric sensitive to missing tool routes.
    """
    plan = state.get("plan", [])
    tool_plan = state.get("tool_plan", [])
    if not plan:
        return 0.0
    assigned_queries = {t["query"] for t in tool_plan}
    covered = sum(1 for q in plan if q in assigned_queries)
    assignment_fraction = covered / len(plan)

    expected_tools = (case or {}).get("expected_tools")
    if expected_tools:
        actual_tools = {t["tool"] for t in tool_plan}
        tool_coverage = sum(1 for t in expected_tools if t in actual_tools) / len(expected_tools)
        return (assignment_fraction + tool_coverage) / 2.0

    return assignment_fraction


def evidence_relevance_mean(state: dict) -> float:
    """Mean relevance score of gathered evidence (0.0 when no evidence)."""
    candidates = state.get("evidence_candidates", [])
    if not candidates:
        return 0.0
    scores = [float(c.get("score", 0.0)) for c in candidates]
    return sum(scores) / len(scores)


def citation_coverage(state: dict) -> float:
    """Fraction of evidence items referenced at least once in the report."""
    candidates = state.get("evidence_candidates", [])
    if not candidates:
        return 0.0
    report = state.get("report_markdown", "")
    cited_indices = {int(m) for m in re.findall(r"\[(\d+)\]", report)}
    covered = sum(1 for i in range(1, len(candidates) + 1) if i in cited_indices)
    return covered / len(candidates)


def unsupported_claim_score(state: dict) -> float:
    """1.0 - unsupported_claim_rate (higher = fewer unsupported claims).

    An unsupported claim is a [N] citation marker where N exceeds the number
    of evidence items (i.e. the report fabricated a citation index).
    """
    candidates = state.get("evidence_candidates", [])
    report = state.get("report_markdown", "")
    cited_indices = {int(m) for m in re.findall(r"\[(\d+)\]", report)}
    if not cited_indices:
        return 1.0
    invalid = sum(1 for idx in cited_indices if idx > len(candidates))
    return 1.0 - (invalid / len(cited_indices))


def evidence_count_score(state: dict, case: dict[str, Any] | None = None) -> float:
    """Score based on whether actual evidence count meets the case expectation."""
    expected_min = int((case or {}).get("expected_min_evidence", 0))
    if expected_min <= 0:
        return 1.0
    candidates = state.get("evidence_candidates", [])
    return min(len(candidates) / expected_min, 1.0)


def unnecessary_review_score(state: dict, case: dict[str, Any] | None = None) -> float:
    """1.0 when the run review outcome matches expected_review_behavior."""
    expected = (case or {}).get("expected_review_behavior", "any")
    if expected == "any":
        return 1.0
    needs_review = state.get("needs_review", False)
    if expected == "approve":
        return 1.0 if not needs_review else 0.0
    if expected == "needs_review":
        return 1.0 if needs_review else 0.0
    return 1.0


def resume_success_score(state: dict, case: dict[str, Any] | None = None) -> float:
    """1.0 when a resume run correctly skips earlier nodes and completes."""
    if not (case or {}).get("expected_resume_from"):
        return 1.0
    reused = state.get("reused_checkpoints", [])
    completed = bool(state.get("report_markdown", "").strip())
    return 1.0 if (reused and completed) else 0.0


# -- Quality metrics (research product depth) ---------------------------------

def evidence_diversity_score(state: dict) -> float:
    """Fraction of unique (source_type, domain) pairs in evidence.

    A perfectly diverse set of N items has N distinct (source_type, domain)
    combinations -> score 1.0.  A set where every item comes from the same
    source and domain -> score 1/N.

    Returns 1.0 when there are no evidence candidates (N/A, do not penalise).
    """
    candidates = state.get("evidence_candidates", [])
    if not candidates:
        return 1.0
    pairs = {(c.get("source_type", ""), c.get("domain", "")) for c in candidates}
    return len(pairs) / len(candidates)


def citation_precision_score(state: dict) -> float:
    """Fraction of cited evidence items whose relevance score is above median.

    Rewards reports that preferentially cite the highest-quality evidence
    rather than citing low-ranked items.  Range [0, 1].

    Returns 1.0 when there are no candidates or no citations (N/A).
    """
    candidates = state.get("evidence_candidates", [])
    if not candidates:
        return 1.0
    report = state.get("report_markdown", "")
    cited_indices = {int(m) for m in re.findall(r"\[(\d+)\]", report)}
    valid_cited = [idx for idx in cited_indices if 1 <= idx <= len(candidates)]
    if not valid_cited:
        return 1.0

    scores = [float(c.get("score", 0.0)) for c in candidates]
    median_score = sorted(scores)[len(scores) // 2]

    high_quality_cited = sum(
        1 for idx in valid_cited
        if float(candidates[idx - 1].get("score", 0.0)) >= median_score
    )
    return high_quality_cited / len(valid_cited)


def low_score_citation_rate(state: dict) -> float:
    """1 - (fraction of cited items below median score).

    A report that only cites high-quality evidence -> 1.0.
    A report that predominantly cites below-median evidence -> approaches 0.0.

    Returns 1.0 when there are no candidates or no citations (N/A).
    """
    candidates = state.get("evidence_candidates", [])
    if not candidates:
        return 1.0
    report = state.get("report_markdown", "")
    cited_indices = {int(m) for m in re.findall(r"\[(\d+)\]", report)}
    valid_cited = [idx for idx in cited_indices if 1 <= idx <= len(candidates)]
    if not valid_cited:
        return 1.0

    scores = [float(c.get("score", 0.0)) for c in candidates]
    median_score = sorted(scores)[len(scores) // 2]

    low_quality_cited = sum(
        1 for idx in valid_cited
        if float(candidates[idx - 1].get("score", 0.0)) < median_score
    )
    return 1.0 - (low_quality_cited / len(valid_cited))


def review_trigger_precision(state: dict, case: dict[str, Any] | None = None) -> float:
    """Precision/recall of the HITL trigger decision relative to case expectation.

    * expected_review_behavior == approve:
        1.0 if needs_review=False (trigger correctly suppressed),
        0.0 if needs_review=True  (false positive trigger).
    * expected_review_behavior == needs_review:
        1.0 if needs_review=True  (trigger correctly fired),
        0.0 if needs_review=False (false negative -- missed review).
    * any / absent: always 1.0 (neutral).
    """
    expected = (case or {}).get("expected_review_behavior", "any")
    if expected == "any":
        return 1.0
    needs_review = state.get("needs_review", False)
    if expected == "approve":
        return 1.0 if not needs_review else 0.0
    if expected == "needs_review":
        return 1.0 if needs_review else 0.0
    return 1.0


def rerun_improvement_score(
    state: dict,
    case: dict[str, Any] | None = None,
    parent_state: dict[str, Any] | None = None,
) -> float:
    """Score improvement achieved by a resume run over its parent.

    Scoring:
    * 1.0 -- resumed report is non-empty AND different from parent report.
    * 0.5 -- resumed report is non-empty but identical to parent report.
    * 0.0 -- resumed report is empty (resume failed to produce output).

    Returns 1.0 (neutral N/A) for non-resume cases or when parent_state
    is not supplied.
    """
    if not (case or {}).get("expected_resume_from"):
        return 1.0
    resume_report = state.get("report_markdown", "").strip()
    if not resume_report:
        return 0.0
    if parent_state is None:
        return 1.0
    parent_report = parent_state.get("report_markdown", "").strip()
    return 1.0 if resume_report != parent_report else 0.5


# -- Convenience aggregator ---------------------------------------------------

#: Metrics that cause CI to hard-fail on regression (structural soundness).
HARD_FAIL_METRICS: frozenset[str] = frozenset({
    "planning_quality",
    "unsupported_claim_score",
    "evidence_count_score",
    "resume_success_score",
    "rerun_improvement_score",
})

#: Metrics that emit a CI warning but do NOT cause a hard failure.
SOFT_WARN_METRICS: frozenset[str] = frozenset({
    "tool_routing_accuracy",
    "evidence_relevance_mean",
    "citation_coverage",
    "unnecessary_review_score",
    "evidence_diversity_score",
    "citation_precision_score",
    "low_score_citation_rate",
    "review_trigger_precision",
})


def compute_all(
    state: dict,
    case: dict[str, Any] | None = None,
    parent_state: dict[str, Any] | None = None,
) -> dict[str, float]:
    """Return all metrics for a single run state.

    Pass *case* to enable expectation-aware metrics.
    Pass *parent_state* for resume runs to enable rerun_improvement_score.
    """
    return {
        # Structural
        "planning_quality": planning_quality(state),
        "tool_routing_accuracy": tool_routing_accuracy(state, case),
        "evidence_relevance_mean": evidence_relevance_mean(state),
        "citation_coverage": citation_coverage(state),
        "unsupported_claim_score": unsupported_claim_score(state),
        "evidence_count_score": evidence_count_score(state, case),
        "unnecessary_review_score": unnecessary_review_score(state, case),
        "resume_success_score": resume_success_score(state, case),
        # Quality (research product depth)
        "evidence_diversity_score": evidence_diversity_score(state),
        "citation_precision_score": citation_precision_score(state),
        "low_score_citation_rate": low_score_citation_rate(state),
        "review_trigger_precision": review_trigger_precision(state, case),
        "rerun_improvement_score": rerun_improvement_score(state, case, parent_state),
    }
