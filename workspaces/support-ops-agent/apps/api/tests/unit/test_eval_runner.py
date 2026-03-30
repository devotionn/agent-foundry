"""Unit tests for EvalRunner and offline eval."""
import asyncio
import pathlib

import pytest

from eval.cases import EvalCase, load_cases
from eval.metrics import compute_metrics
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


@pytest.mark.asyncio
async def test_runner_category_filter():
    """run_category returns only results for the given category."""
    import os
    os.environ["TESTING"] = "1"
    runner = EvalRunner(FIXTURES)
    summary = await runner.run_category("route")
    assert summary["total"] == 3   # 3 route cases in fixtures
