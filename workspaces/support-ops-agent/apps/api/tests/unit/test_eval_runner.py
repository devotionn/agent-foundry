"""Unit tests for EvalRunner and offline eval."""
import asyncio
import pathlib
import json
import tempfile

import pytest

from eval.cases import EvalCase, load_cases
from eval.metrics import compute_metrics, compare_to_baseline, check_ci_thresholds
from eval.runner import EvalRunner

# Path to fixture cases
FIXTURES = pathlib.Path(__file__).parent.parent.parent.parent.parent / "packages" / "eval" / "fixtures" / "cases.jsonl"


# ── Case loading ──────────────────────────────────────────────

def test_load_cases_returns_list():
    cases = load_cases(FIXTURES)
    assert len(cases) > 0


def test_all_fixture_cases_have_required_fields():
    cases = load_cases(FIXTURES)
    for case in cases:
        assert case.id
        assert case.category in {"route", "risk", "retrieval", "draft", "hitl_required"}
        assert case.input
        assert case.expected


def test_fixture_covers_all_categories():
    cases = load_cases(FIXTURES)
    categories = {c.category for c in cases}
    assert categories == {"route", "risk", "retrieval", "draft", "hitl_required"}


# ── Metrics computation ───────────────────────────────────────

def test_metrics_empty_input():
    result = compute_metrics([])
    assert result["total"] == 0
    assert result["pass_rate"] == 0.0


def test_metrics_all_pass():
    case = EvalCase(id="x", category="route", input={}, expected={})
    results = [
        {"case": case, "predicted": {}, "passed": True, "checks": {"a": True}},
        {"case": case, "predicted": {}, "passed": True, "checks": {"a": True}},
    ]
    m = compute_metrics(results)
    assert m["total"] == 2
    assert m["passed"] == 2
    assert m["pass_rate"] == 1.0


def test_metrics_partial_pass():
    case = EvalCase(id="x", category="route", input={}, expected={})
    results = [
        {"case": case, "predicted": {}, "passed": True, "checks": {"a": True}},
        {"case": case, "predicted": {}, "passed": False, "checks": {"a": False}},
    ]
    m = compute_metrics(results)
    assert m["pass_rate"] == 0.5
    assert m["by_category"]["route"] == 0.5


def test_metrics_includes_governance_rates():
    """compute_metrics must emit hitl_rate, retrieval_good_rate, etc."""
    case = EvalCase(id="x", category="route", input={}, expected={})
    results = [
        {"case": case, "predicted": {"next_step": "HITL", "retrieval_quality": "good", "draft_type": "llm"}, "passed": True, "checks": {}},
        {"case": case, "predicted": {"next_step": "AUTO_DRAFT", "retrieval_quality": "poor", "draft_type": "template"}, "passed": True, "checks": {}},
    ]
    m = compute_metrics(results)
    assert "hitl_rate" in m
    assert m["hitl_rate"] == 0.5
    assert "retrieval_good_rate" in m
    assert m["retrieval_good_rate"] == 0.5
    assert "llm_draft_rate" in m
    assert m["llm_draft_rate"] == 0.5


# ── Baseline comparison ───────────────────────────────────────

def test_compare_to_baseline_no_regression():
    current = {"pass_rate": 0.9, "hitl_rate": 0.2, "retrieval_good_rate": 0.7, "llm_draft_rate": 0.6, "schema_error_rate": 0.0}
    baseline = {"pass_rate": 0.9, "hitl_rate": 0.2, "retrieval_good_rate": 0.7, "llm_draft_rate": 0.6, "schema_error_rate": 0.0}
    diff = compare_to_baseline(current, baseline)
    assert diff["regressions"] == []
    assert diff["deltas"]["pass_rate"] == 0.0


def test_compare_to_baseline_detects_regression():
    current  = {"pass_rate": 0.75, "hitl_rate": 0.4, "retrieval_good_rate": 0.5, "llm_draft_rate": 0.5, "schema_error_rate": 0.0}
    baseline = {"pass_rate": 0.90, "hitl_rate": 0.2, "retrieval_good_rate": 0.5, "llm_draft_rate": 0.5, "schema_error_rate": 0.0}
    diff = compare_to_baseline(current, baseline)
    assert any("pass_rate" in r for r in diff["regressions"])
    assert any("hitl_rate" in r for r in diff["regressions"])


# ── CI threshold checks ───────────────────────────────────────

def test_ci_thresholds_pass_on_good_metrics():
    good = {"pass_rate": 0.85, "hitl_rate": 0.3, "retrieval_good_rate": 0.7, "llm_draft_rate": 0.6, "schema_error_rate": 0.05}
    ci_passed, failures = check_ci_thresholds(good)
    assert ci_passed
    assert failures == []


def test_ci_thresholds_fail_on_low_pass_rate():
    bad = {"pass_rate": 0.60, "hitl_rate": 0.3, "retrieval_good_rate": 0.7, "llm_draft_rate": 0.6, "schema_error_rate": 0.0}
    ci_passed, failures = check_ci_thresholds(bad)
    assert not ci_passed
    assert any("pass_rate" in f for f in failures)


def test_ci_thresholds_fail_on_high_schema_error_rate():
    bad = {"pass_rate": 0.80, "hitl_rate": 0.3, "retrieval_good_rate": 0.7, "llm_draft_rate": 0.6, "schema_error_rate": 0.30}
    ci_passed, failures = check_ci_thresholds(bad)
    assert not ci_passed
    assert any("schema_error_rate" in f for f in failures)


# ── EvalRunner (offline) ──────────────────────────────────────

@pytest.mark.asyncio
async def test_runner_smoke_run_all():
    """EvalRunner must run all cases without raising."""
    import os
    os.environ["TESTING"] = "1"
    os.environ.setdefault("DASHSCOPE_API_KEY", "test-eval-key")

    runner = EvalRunner(FIXTURES)
    summary = await runner.run_all()
    assert summary["total"] == len(load_cases(FIXTURES))
    assert "pass_rate" in summary
    assert "details" in summary
    assert 0.0 <= summary["pass_rate"] <= 1.0
    # Governance fields
    assert "ci_passed" in summary
    assert "ci_failures" in summary
    assert "baseline_diff" in summary


@pytest.mark.asyncio
async def test_runner_category_filter():
    """run_category returns only results for the given category."""
    import os
    os.environ["TESTING"] = "1"
    runner = EvalRunner(FIXTURES)
    summary = await runner.run_category("route")
    assert summary["total"] == 3   # 3 route cases in fixtures


@pytest.mark.asyncio
async def test_runner_save_and_compare_baseline():
    """save_results + baseline_path round-trip works correctly."""
    import os
    os.environ["TESTING"] = "1"
    os.environ.setdefault("DASHSCOPE_API_KEY", "test-eval-key")

    with tempfile.TemporaryDirectory() as tmpdir:
        baseline_path = pathlib.Path(tmpdir) / "baseline.json"

        # First run — save as baseline
        runner1 = EvalRunner(FIXTURES)
        summary1 = await runner1.run_all()
        runner1.save_results(summary1, baseline_path)
        assert baseline_path.exists()

        # Second run — compare to baseline
        runner2 = EvalRunner(FIXTURES, baseline_path=baseline_path)
        summary2 = await runner2.run_all()
        assert summary2["baseline_diff"] is not None
        assert "deltas" in summary2["baseline_diff"]
        assert "regressions" in summary2["baseline_diff"]

