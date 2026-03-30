"""Metric computation for eval results."""
from __future__ import annotations

from typing import Any


def compute_metrics(results: list[dict[str, Any]]) -> dict[str, Any]:
    """Given a list of result dicts (each has 'case', 'predicted', 'passed'),
    return aggregated metric scores.

    Each result dict:
        case       EvalCase
        predicted  dict from pipeline final_state
        passed     bool (overall pass for this case)
        checks     dict[str, bool] (per-assertion results)
    """
    if not results:
        return {"total": 0, "pass_rate": 0.0}

    total = len(results)
    passed = sum(1 for r in results if r.get("passed", False))

    # Per-category breakdown
    by_category: dict[str, dict] = {}
    for r in results:
        cat = r["case"].category
        if cat not in by_category:
            by_category[cat] = {"total": 0, "passed": 0}
        by_category[cat]["total"] += 1
        if r.get("passed"):
            by_category[cat]["passed"] += 1

    cat_pass_rates = {
        cat: round(v["passed"] / v["total"], 4)
        for cat, v in by_category.items()
    }

    # Assertion-level stats
    all_checks: dict[str, list[bool]] = {}
    for r in results:
        for k, v in r.get("checks", {}).items():
            all_checks.setdefault(k, []).append(bool(v))

    check_pass_rates = {
        k: round(sum(v) / len(v), 4)
        for k, v in all_checks.items()
        if v
    }

    return {
        "total": total,
        "passed": passed,
        "pass_rate": round(passed / total, 4),
        "by_category": cat_pass_rates,
        "checks": check_pass_rates,
    }
