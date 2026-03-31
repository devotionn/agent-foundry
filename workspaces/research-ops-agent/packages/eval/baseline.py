"""Baseline comparison utilities for the eval regression gate.

Baseline format
---------------
A baseline file stores metrics in one of two shapes:

  *Flat* (legacy)::

      {"metric_name": float, ...}

  *Per-case* (current)::

      {
          "aggregate":      {"metric_name": float, ...},
          "per_case":       {"case_id": {"metric_name": float, ...}, ...},
          "tag_aggregates": {"tag": {"metric_name": float, ...}, ...},
          "resume_metrics": {"metric_name": float, ...}
      }

Both shapes are understood by ``compare_to_baseline()`` so existing
baseline files continue to work.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def load_baseline(path: str | Path) -> dict[str, Any]:
    """Load a baseline JSON file.  Returns empty dict if the file does not exist."""
    p = Path(path)
    if not p.exists():
        return {}
    with p.open() as f:
        return json.load(f)


def save_baseline(
    metrics: dict[str, Any],
    path: str | Path,
    *,
    per_case: dict[str, dict[str, float]] | None = None,
    tag_aggregates: dict[str, dict[str, float]] | None = None,
    resume_metrics: dict[str, float] | None = None,
    standard_metrics: dict[str, float] | None = None,
) -> None:
    """Persist metrics as the new baseline.

    Parameters
    ----------
    metrics:
        Aggregate ``{metric: float}`` dict (all runs combined).
    path:
        Output file path.
    per_case:
        Per-case metric dict ``{case_id: {metric: float}}``.
    tag_aggregates:
        Tag-level aggregate metrics ``{tag: {metric: float}}``.
    resume_metrics:
        Average metrics computed only over resume runs.
    standard_metrics:
        Average metrics computed only over standard (non-resume) runs.
        Stored alongside ``resume_metrics`` so regressions in standard
        and resume halves can be compared separately.
    """
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    if per_case is not None:
        payload: dict[str, Any] = {"aggregate": metrics, "per_case": per_case}
        if tag_aggregates:
            payload["tag_aggregates"] = tag_aggregates
        if resume_metrics:
            payload["resume_metrics"] = resume_metrics
        if standard_metrics:
            payload["standard_metrics"] = standard_metrics
    else:
        payload = dict(metrics)
    with p.open("w") as f:
        json.dump(payload, f, indent=2)

def compare_to_baseline(
    current: dict[str, float],
    baseline: dict[str, Any],
    threshold: float = 0.1,
    *,
    case_id: str | None = None,
    metric_thresholds: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Compare *current* metrics against *baseline*.

    Supports both flat and per-case baseline formats.  When *case_id* is
    supplied and the baseline is in per-case format, the comparison uses the
    per-case sub-dict for that case.

    Parameters
    ----------
    current:
        ``{metric_name: float}`` dict for the current eval run.
    baseline:
        Loaded baseline (flat or per-case format).
    threshold:
        Global absolute regression threshold (e.g. 0.1 = 10 pp).
    case_id:
        When set, use the per-case baseline entry for this case.
    metric_thresholds:
        Per-metric overrides for *threshold*, e.g.
        ``{"citation_coverage": 0.15}``.  Takes precedence over *threshold*.

    Returns a report dict::

        {
            "passed":       bool,
            "regressions":  {metric: {"baseline": float, "current": float, "delta": float}},
            "improvements": {metric: {...}},
        }

    A regression is any metric that degraded by more than its effective
    threshold (absolute; e.g. 0.1 = 10 percentage points).
    """
    # Resolve the comparison target
    effective_baseline: dict[str, float]
    if "aggregate" in baseline and "per_case" in baseline:
        # Per-case format
        if case_id and case_id in baseline["per_case"]:
            effective_baseline = baseline["per_case"][case_id]
        else:
            effective_baseline = baseline["aggregate"]
    else:
        # Flat legacy format
        effective_baseline = baseline  # type: ignore[assignment]

    regressions: dict[str, dict] = {}
    improvements: dict[str, dict] = {}

    for name, current_val in current.items():
        baseline_val = effective_baseline.get(name)
        if baseline_val is None:
            continue  # new metric — skip comparison
        delta = current_val - baseline_val
        effective_threshold = (
            (metric_thresholds or {}).get(name, threshold)
        )
        entry = {
            "baseline": round(baseline_val, 4),
            "current": round(current_val, 4),
            "delta": round(delta, 4),
        }
        if delta < -effective_threshold:
            regressions[name] = entry
        elif delta > 0:
            improvements[name] = entry

    return {
        "passed": len(regressions) == 0,
        "regressions": regressions,
        "improvements": improvements,
    }


def compare_by_tag(
    current_tags: dict[str, dict[str, float]],
    baseline: dict[str, Any],
    threshold: float = 0.1,
    metric_thresholds: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Compare tag-level aggregates against baseline tag aggregates.

    Parameters
    ----------
    current_tags:
        ``{tag: {metric: float}}`` from the current eval run
        (i.e. ``result["tag_aggregates"]``).
    baseline:
        Loaded baseline dict (must be per-case format with ``tag_aggregates``).
    threshold:
        Global absolute regression threshold.
    metric_thresholds:
        Per-metric overrides for *threshold*.

    Returns
    -------
    dict with keys:
        ``passed``  -- True when no tag has a hard regression.
        ``by_tag``  -- ``{tag: compare_report}`` (same shape as
                       :func:`compare_to_baseline` output).
    """
    baseline_tags: dict[str, dict[str, float]] = baseline.get("tag_aggregates", {})
    by_tag: dict[str, dict] = {}
    all_passed = True
    for tag, current_metrics in current_tags.items():
        baseline_tag_metrics = baseline_tags.get(tag, {})
        report = compare_to_baseline(
            current_metrics,
            baseline_tag_metrics,  # flat dict -- compare_to_baseline handles both
            threshold,
            metric_thresholds=metric_thresholds,
        )
        by_tag[tag] = report
        if not report["passed"]:
            all_passed = False
    return {"passed": all_passed, "by_tag": by_tag}


def compare_runs(
    run_a: dict[str, Any],
    run_b: dict[str, Any],
    threshold: float = 0.05,
) -> dict[str, Any]:
    """Compare two eval run result dicts of the form returned by ``run_eval()``.

    Returns ``{"passed": bool, "per_case": {case_id: report}, "aggregate": report}``.

    *run_a* is treated as the baseline; *run_b* is treated as current.
    """
    def _compare(a_metrics: dict[str, float], b_metrics: dict[str, float]) -> dict:
        regressions: dict[str, dict] = {}
        improvements: dict[str, dict] = {}
        for k, b_val in b_metrics.items():
            a_val = a_metrics.get(k)
            if a_val is None:
                continue
            delta = b_val - a_val
            entry = {
                "baseline": round(a_val, 4),
                "current": round(b_val, 4),
                "delta": round(delta, 4),
            }
            if delta < -threshold:
                regressions[k] = entry
            elif delta > 0:
                improvements[k] = entry
        return {"passed": not regressions, "regressions": regressions, "improvements": improvements}

    aggregate = _compare(
        run_a.get("aggregate", {}),
        run_b.get("aggregate", {}),
    )
    per_case_report: dict[str, dict] = {}
    for case_id, b_case_metrics in run_b.get("per_case", {}).items():
        a_case_metrics = run_a.get("per_case", {}).get(case_id, {})
        per_case_report[case_id] = _compare(a_case_metrics, b_case_metrics)

    all_passed = aggregate["passed"] and all(r["passed"] for r in per_case_report.values())
    return {
        "passed": all_passed,
        "aggregate": aggregate,
        "per_case": per_case_report,
    }

