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

    # Governance metrics derived from eval_signal in predicted state
    hitl_count = sum(
        1 for r in results
        if (r.get("predicted") or {}).get("next_step") == "HITL"
    )
    retrieval_good_count = sum(
        1 for r in results
        if (r.get("predicted") or {}).get("retrieval_quality") == "good"
    )
    retrieval_acceptable_count = sum(
        1 for r in results
        if (r.get("predicted") or {}).get("retrieval_quality") in ("good", "acceptable")
    )
    first_hit_good_count = sum(
        1 for r in results
        if (r.get("predicted") or {}).get("first_hit_quality") in ("good",)
    )
    first_hit_acceptable_count = sum(
        1 for r in results
        if (r.get("predicted") or {}).get("first_hit_quality") in ("good", "acceptable")
    )
    llm_draft_count = sum(
        1 for r in results
        if (r.get("predicted") or {}).get("draft_type") == "llm"
    )
    schema_err_total = sum(
        len([
            sl for sl in ((r.get("predicted") or {}).get("step_logs") or [])
            if getattr(sl, "error_type", None) == "schema_violation"
        ])
        for r in results
    )
    # Rerank-specific failure rates (from rerank_status on retrieved chunks)
    rerank_schema_fail_count = 0
    rerank_transport_fail_count = 0
    retrieval_cases = [r for r in results if "retrieval" in (r.get("case").tags or [])]
    for r in retrieval_cases:
        chunks = (r.get("predicted") or {}).get("retrieved_chunks") or []
        for c in chunks:
            status = getattr(c, "rerank_status", None)
            if status == "schema_failure":
                rerank_schema_fail_count += 1
                break   # count per-run, not per-chunk
            if status == "rerank_failure":
                rerank_transport_fail_count += 1
                break

    retrieval_total = max(len(retrieval_cases), 1)

    return {
        "total": total,
        "passed": passed,
        "pass_rate": round(passed / total, 4),
        "by_category": cat_pass_rates,
        "checks": check_pass_rates,
        # ── Pipeline quality rates ────────────────────────────────────────────
        "hitl_rate": round(hitl_count / total, 4),
        "retrieval_good_rate": round(retrieval_good_count / total, 4),
        "retrieval_acceptable_rate": round(retrieval_acceptable_count / total, 4),
        "first_hit_quality_rate": round(first_hit_good_count / total, 4),
        "first_hit_acceptable_rate": round(first_hit_acceptable_count / total, 4),
        "llm_draft_rate": round(llm_draft_count / total, 4),
        # ── Error / failure rates ─────────────────────────────────────────────
        "schema_error_rate": round(schema_err_total / max(total, 1), 4),
        "rerank_schema_fail_rate": round(rerank_schema_fail_count / retrieval_total, 4),
        "rerank_transport_fail_rate": round(rerank_transport_fail_count / retrieval_total, 4),
    }


# ── Baseline comparison ───────────────────────────────────────────────────────

def compare_to_baseline(
    current: dict[str, Any],
    baseline: dict[str, Any],
) -> dict[str, Any]:
    """Compute per-metric delta between current run and a saved baseline.

    Returns a dict with:
        deltas       — {metric: current_value - baseline_value}
        regressions  — list of metric names where the delta exceeds CI thresholds
        improved     — list of metric names where current is clearly better
    """
    SCALAR_METRICS = {
        "pass_rate", "hitl_rate", "retrieval_good_rate", "retrieval_acceptable_rate",
        "first_hit_quality_rate", "first_hit_acceptable_rate",
        "llm_draft_rate", "schema_error_rate",
        "rerank_schema_fail_rate", "rerank_transport_fail_rate",
    }

    deltas: dict[str, float | None] = {}
    for metric in SCALAR_METRICS:
        c = current.get(metric)
        b = baseline.get(metric)
        if c is not None and b is not None:
            deltas[metric] = round(float(c) - float(b), 4)
        else:
            deltas[metric] = None

    # Check-level deltas
    current_checks = current.get("checks") or {}
    baseline_checks = baseline.get("checks") or {}
    check_deltas: dict[str, float | None] = {}
    for k in set(current_checks) | set(baseline_checks):
        c = current_checks.get(k)
        b = baseline_checks.get(k)
        if c is not None and b is not None:
            check_deltas[k] = round(float(c) - float(b), 4)
        else:
            check_deltas[k] = None

    # Identify regressions using CI thresholds
    _, ci_failures = check_ci_thresholds(current, baseline)
    improved = [
        m for m, d in deltas.items()
        if d is not None and _is_improvement(m, d)
    ]

    return {
        "deltas": deltas,
        "check_deltas": check_deltas,
        "regressions": ci_failures,
        "improved": improved,
    }


def _is_improvement(metric: str, delta: float) -> bool:
    """Return True when the delta direction is a clear improvement."""
    # Higher is better for these metrics
    higher_is_better = {
        "pass_rate", "retrieval_good_rate", "retrieval_acceptable_rate",
        "first_hit_quality_rate", "first_hit_acceptable_rate", "llm_draft_rate",
    }
    # Lower is better for these
    lower_is_better = {
        "hitl_rate", "schema_error_rate",
        "rerank_schema_fail_rate", "rerank_transport_fail_rate",
    }
    if metric in higher_is_better:
        return delta > 0.02  # >2pp improvement
    if metric in lower_is_better:
        return delta < -0.02  # >2pp reduction
    return False


# ── CI threshold rules ────────────────────────────────────────────────────────
#
# Rationale for each threshold:
#
#   pass_rate              ≥ 0.70  — hard floor; below this the pipeline is clearly broken
#                          max_regression 0.05  — 5pp drop from baseline is alarming
#
#   hitl_rate              ≤ 0.75  — tightened from 0.80; too many HITLs = pipeline not working
#                          max_regression 0.05  — sudden jump means something stopped resolving
#
#   retrieval_good_rate    min_absolute 0.10  — KB must surface good results occasionally
#                          max_regression 0.10  — 10pp drop means retrieval regressed
#
#   retrieval_acceptable_rate
#                          min_absolute 0.15  — sum of good+acceptable chunks
#                          max_regression 0.10
#
#   first_hit_quality_rate min_absolute 0.10  — sanity check: first returned chunk quality
#                          max_regression 0.08
#
#   schema_error_rate      ≤ 0.20  — tightened from 0.25; >20% schema errors = prompt broken
#                          max_regression 0.05
#
#   rerank_schema_fail_rate ≤ 0.10 — rerank prompt schema failures tolerated ≤10%
#                          max_regression 0.05
#
#   rerank_transport_fail_rate  tracked/not gated in CI (network issues)
#                          max_regression 0.10

_CI_THRESHOLDS: dict[str, dict[str, float]] = {
    "pass_rate": {
        "min_absolute": 0.70,
        "max_regression": 0.05,
    },
    "hitl_rate": {
        "max_absolute": 0.75,          # tightened from 0.80
        "max_regression": 0.05,
    },
    "retrieval_good_rate": {
        "min_absolute": 0.10,          # previously 0.0 (no floor); now gated
        "max_regression": 0.10,
    },
    "retrieval_acceptable_rate": {
        "min_absolute": 0.15,
        "max_regression": 0.10,
    },
    "first_hit_quality_rate": {
        "min_absolute": 0.10,          # NEW: first-chunk quality gated
        "max_regression": 0.08,
    },
    "llm_draft_rate": {
        "min_absolute": 0.0,
        "max_regression": 0.10,
    },
    "schema_error_rate": {
        "max_absolute": 0.20,          # tightened from 0.25
        "max_regression": 0.05,
    },
    "rerank_schema_fail_rate": {
        "max_absolute": 0.10,          # NEW: rerank schema failures gated
        "max_regression": 0.05,
    },
}


def check_ci_thresholds(
    current: dict[str, Any],
    baseline: dict[str, Any] | None = None,
) -> tuple[bool, list[str]]:
    """Check current metrics against CI rules.

    Returns (ci_passed, list_of_failure_messages).
    """
    failures: list[str] = []

    for metric, rules in _CI_THRESHOLDS.items():
        value = current.get(metric)
        if value is None:
            continue

        value = float(value)
        base_value = float(baseline.get(metric)) if (baseline and baseline.get(metric) is not None) else None

        # Absolute floor
        if "min_absolute" in rules and value < rules["min_absolute"]:
            failures.append(
                f"{metric}={value:.4f} below minimum {rules['min_absolute']:.4f}"
            )

        # Absolute ceiling
        if "max_absolute" in rules and value > rules["max_absolute"]:
            failures.append(
                f"{metric}={value:.4f} above maximum {rules['max_absolute']:.4f}"
            )

        # Regression vs baseline
        if base_value is not None:
            # For "lower is better" metrics, regression = increase
            if metric in ("hitl_rate", "schema_error_rate",
                          "rerank_schema_fail_rate", "rerank_transport_fail_rate"):
                delta = value - base_value
                if "max_regression" in rules and delta > rules["max_regression"]:
                    failures.append(
                        f"{metric} regressed by +{delta:.4f} (allowed: +{rules['max_regression']:.4f})"
                    )
            else:
                # For "higher is better" metrics, regression = decrease
                delta = base_value - value
                if "max_regression" in rules and delta > rules["max_regression"]:
                    failures.append(
                        f"{metric} regressed by -{delta:.4f} (allowed: -{rules['max_regression']:.4f})"
                    )

    ci_passed = len(failures) == 0
    return ci_passed, failures

