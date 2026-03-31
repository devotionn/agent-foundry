#!/usr/bin/env python
"""CLI: run the offline eval suite and optionally compare against baseline.

Usage
-----
    # Print per-case metrics
    python scripts/run_eval.py

    # Compare against baseline (exit code 1 on any regression)
    python scripts/run_eval.py --compare

    # Update baseline with current metrics
    python scripts/run_eval.py --update-baseline

    # Use a custom fixture or baseline path
    python scripts/run_eval.py --fixture tests/fixtures/eval_cases.json \
                               --baseline tests/fixtures/eval_baseline.json

    # Run multiple repetitions per case (useful with real models)
    python scripts/run_eval.py --n-runs 3
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Make workspace-root importable when run as a script.
_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from apps.api.config import get_settings
from packages.eval.baseline import (
    compare_by_tag,
    compare_to_baseline,
    load_baseline,
    save_baseline,
)
from packages.eval.metrics import HARD_FAIL_METRICS, SOFT_WARN_METRICS
from packages.eval.runner import load_eval_cases, run_eval_sync

# Minimum acceptable scores per metric (for the [OK/LOW] display column)
_METRIC_TARGETS: dict[str, float] = {
    # Structural
    "planning_quality": 0.8,
    "tool_routing_accuracy": 0.9,
    "evidence_relevance_mean": 0.7,
    "citation_coverage": 0.9,
    "unsupported_claim_score": 0.95,
    "evidence_count_score": 0.9,
    "unnecessary_review_score": 1.0,
    "resume_success_score": 1.0,
    # Quality
    "evidence_diversity_score": 0.5,
    "citation_precision_score": 0.7,
    "low_score_citation_rate": 0.7,
    "review_trigger_precision": 1.0,
    "rerun_improvement_score": 1.0,
}


def _fmt_score(val: float) -> str:
    pct = val * 100
    return f"{pct:5.1f}%"


def _fmt_delta(delta: float) -> str:
    sign = "+" if delta >= 0 else ""
    return f"{sign}{delta * 100:.1f}pp"


def _print_per_case_table(per_case: dict) -> None:
    """Print a compact per-case metrics table to stdout."""
    if not per_case:
        print("  (no results)")
        return

    metrics = list(next(iter(per_case.values())).keys())
    col_w = 9
    id_w = max(len(cid) for cid in per_case) + 2

    header = f"  {'Case':<{id_w}}" + "".join(f"{m[:col_w-1]:>{col_w}}" for m in metrics)
    print(header)
    print("  " + "-" * (id_w + col_w * len(metrics)))

    for case_id, m in per_case.items():
        row = f"  {case_id:<{id_w}}"
        for metric in metrics:
            val = m.get(metric, float("nan"))
            row += f"{_fmt_score(val):>{col_w}}"
        print(row)


def _print_tag_table(tag_aggregates: dict[str, dict[str, float]]) -> None:
    """Print a compact tag-aggregate metrics table to stdout."""
    if not tag_aggregates:
        print("  (no tag data)")
        return

    metrics = list(next(iter(tag_aggregates.values())).keys())
    col_w = 9
    id_w = max(len(t) for t in tag_aggregates) + 2

    header = f"  {'Tag':<{id_w}}" + "".join(f"{m[:col_w-1]:>{col_w}}" for m in metrics)
    print(header)
    print("  " + "-" * (id_w + col_w * len(metrics)))

    for tag, m in sorted(tag_aggregates.items()):
        row = f"  {tag:<{id_w}}"
        for metric in metrics:
            val = m.get(metric, float("nan"))
            row += f"{_fmt_score(val):>{col_w}}"
        print(row)


def _metric_tier(metric: str) -> str:
    """Return 'HARD' for hard-fail metrics, 'SOFT' for soft-warn metrics."""
    if metric in HARD_FAIL_METRICS:
        return "HARD"
    if metric in SOFT_WARN_METRICS:
        return "SOFT"
    return "SOFT"  # default for any future metrics not yet classified


def _print_regression_report(
    per_case_reports: dict,
    agg_report: dict,
    *,
    hard_only: bool = False,
    soft_only: bool = False,
    ci_annotate: bool = False,
) -> bool:
    """Print a structured regression/improvement report. Returns True if any regression.

    Parameters
    ----------
    hard_only:  Only print regressions for HARD_FAIL_METRICS.
    soft_only:  Only print regressions for SOFT_WARN_METRICS.
    ci_annotate:
        Emit GitHub Actions ``::warning::`` / ``::error::`` annotation lines
        in addition to normal output so CI surfaces regressions inline.
    """
    any_regression = False

    def _should_show(metric: str) -> bool:
        if hard_only:
            return metric in HARD_FAIL_METRICS
        if soft_only:
            return metric in SOFT_WARN_METRICS
        return True

    def _emit_regression(metric: str, entry: dict, context: str) -> None:
        tier = _metric_tier(metric)
        print(
            f"    [{tier}] {metric:<32} "
            f"baseline={entry['baseline']:.4f}  "
            f"current={entry['current']:.4f}  "
            f"({_fmt_delta(entry['delta'])})"
        )
        if ci_annotate:
            level = "error" if tier == "HARD" else "warning"
            msg = (
                f"{context}: {metric} regressed "
                f"{entry['baseline']:.4f}→{entry['current']:.4f} "
                f"({_fmt_delta(entry['delta'])})"
            )
            print(f"::{level}::{msg}")

    for case_id, report in per_case_reports.items():
        visible = {m: e for m, e in report["regressions"].items() if _should_show(m)}
        if visible:
            any_regression = True
            print(f"\n  REGRESSION  case='{case_id}'")
            for metric, entry in visible.items():
                _emit_regression(metric, entry, f"case={case_id}")
        improvements = {m: e for m, e in report["improvements"].items() if _should_show(m)}
        if improvements and not soft_only and not hard_only:
            print(f"\n  improvement case='{case_id}'")
            for metric, entry in improvements.items():
                tier = _metric_tier(metric)
                print(
                    f"    [{tier}] {metric:<32} "
                    f"baseline={entry['baseline']:.4f}  "
                    f"current={entry['current']:.4f}  "
                    f"({_fmt_delta(entry['delta'])})"
                )

    visible_agg = {m: e for m, e in agg_report["regressions"].items() if _should_show(m)}
    if visible_agg:
        any_regression = True
        print("\n  REGRESSION  aggregate")
        for metric, entry in visible_agg.items():
            _emit_regression(metric, entry, "aggregate")
    improvements_agg = {m: e for m, e in agg_report["improvements"].items() if _should_show(m)}
    if improvements_agg and not soft_only and not hard_only:
        print("\n  improvement aggregate")
        for metric, entry in improvements_agg.items():
            tier = _metric_tier(metric)
            print(
                f"    [{tier}] {metric:<32} "
                f"baseline={entry['baseline']:.4f}  "
                f"current={entry['current']:.4f}  "
                f"({_fmt_delta(entry['delta'])})"
            )

    return any_regression


def main() -> None:
    parser = argparse.ArgumentParser(description="Research-Ops offline eval runner")
    parser.add_argument("--compare", action="store_true",
                        help="Compare against baseline; exit 1 on regression")
    parser.add_argument("--hard-fail-only", action="store_true",
                        help="With --compare: only fail on HARD_FAIL_METRICS regressions")
    parser.add_argument("--soft-warn-only", action="store_true",
                        help="With --compare: show only SOFT_WARN_METRICS regressions (never exits 1)")
    parser.add_argument("--ci-annotate", action="store_true",
                        help="Emit GitHub Actions ::warning:: / ::error:: annotation lines for regressions")
    parser.add_argument("--update-baseline", action="store_true",
                        help="Save current metrics as the new baseline")
    parser.add_argument("--baseline", default=None,
                        help="Path to baseline JSON file (overrides config)")
    parser.add_argument("--fixture", default=None,
                        help="Path to eval cases JSON fixture (overrides default)")
    parser.add_argument("--n-runs", type=int, default=1,
                        help="Repetitions per case (default: 1)")
    parser.add_argument("--by-tag", metavar="TAG", action="append", dest="tags",
                        help="Filter cases to those matching any provided tag (repeatable)")
    parser.add_argument("--resume-only", action="store_true",
                        help="Show/compare only resume-case results")
    parser.add_argument("--json", dest="emit_json", action="store_true",
                        help="Emit raw JSON result and skip the human-readable table")
    args = parser.parse_args()

    settings = get_settings()
    baseline_path = args.baseline or settings.eval_baseline_path

    # Load cases so we can apply tag / resume filters before running
    all_cases = load_eval_cases(args.fixture)
    cases = all_cases
    if args.tags:
        tag_set = set(args.tags)
        cases = [c for c in cases if tag_set.intersection(c.get("tags", []))]
    if args.resume_only:
        cases = [c for c in cases if c.get("expected_resume_from")]

    print("Running eval...")
    result = run_eval_sync(cases=cases, n_runs=args.n_runs)

    # Mark resume case IDs with (R) so the per-case table is self-explanatory.
    resume_case_ids = {c["id"] for c in cases if c.get("expected_resume_from")}
    per_case_display = {
        (f"{cid}(R)" if cid in resume_case_ids else cid): m
        for cid, m in result["per_case"].items()
    }

    if args.emit_json:
        slim = {
            "aggregate": result["aggregate"],
            "standard_metrics": result.get("standard_metrics", {}),
            "resume_metrics": result.get("resume_metrics", {}),
            "per_case": result["per_case"],
            "tag_aggregates": result.get("tag_aggregates", {}),
        }
        print(json.dumps(slim, indent=2))
    else:
        n_cases = len(result["per_case"])
        n_runs = len(result["runs"])
        n_resume = sum(1 for r in result["runs"] if r["is_resume"])
        n_std = n_runs - n_resume
        print(
            f"\n=== Eval results  ({n_cases} cases, {n_runs} runs: "
            f"{n_std} standard + {n_resume} resume) ===\n"
        )
        print("Per-case metrics:  (R) = resume case")
        _print_per_case_table(per_case_display)

        tag_agg = result.get("tag_aggregates", {})
        if tag_agg:
            print("\nTag aggregates:")
            _print_tag_table(tag_agg)

        std_m = result.get("standard_metrics", {})
        if std_m:
            print("\nStandard-run metrics (non-resume only):")
            for metric, val in std_m.items():
                target = _METRIC_TARGETS.get(metric, 0.8)
                tier = "HARD" if metric in HARD_FAIL_METRICS else "SOFT"
                status = "OK " if val >= target else "LOW"
                print(f"  [{tier}] {metric:<32} {_fmt_score(val)}  [{status}]")

        resume_m = result.get("resume_metrics", {})
        if resume_m:
            print("\nResume-only metrics:")
            for metric, val in resume_m.items():
                target = _METRIC_TARGETS.get(metric, 0.8)
                tier = "HARD" if metric in HARD_FAIL_METRICS else "SOFT"
                status = "OK " if val >= target else "LOW"
                print(f"  [{tier}] {metric:<32} {_fmt_score(val)}  [{status}]")

        print("\nAggregate (all runs):")
        for metric, val in result["aggregate"].items():
            target = _METRIC_TARGETS.get(metric, 0.8)
            tier = "HARD" if metric in HARD_FAIL_METRICS else "SOFT"
            status = "OK " if val >= target else "LOW"
            print(f"  [{tier}] {metric:<32} {_fmt_score(val)}  [{status}]")

    if args.update_baseline:
        save_baseline(
            result["aggregate"],
            baseline_path,
            per_case=result["per_case"],
            tag_aggregates=result.get("tag_aggregates"),
            resume_metrics=result.get("resume_metrics"),
            standard_metrics=result.get("standard_metrics"),
        )
        print(f"\nBaseline updated at {baseline_path}")
        return

    if args.compare:
        baseline = load_baseline(baseline_path)
        if not baseline:
            print(f"\nNo baseline found at {baseline_path} -- skipping comparison")
            return

        # Load case-level regression thresholds from the fixture
        case_thresholds: dict[str, dict[str, float]] = {
            c["id"]: c.get("thresholds", {}) for c in all_cases
        }
        global_threshold = settings.eval_regression_threshold

        per_case_reports: dict[str, dict] = {}
        for case_id, case_metrics in result["per_case"].items():
            per_case_reports[case_id] = compare_to_baseline(
                case_metrics,
                baseline,
                threshold=global_threshold,
                case_id=case_id,
                metric_thresholds=case_thresholds.get(case_id),
            )

        agg_report = compare_to_baseline(
            result["aggregate"],
            baseline,
            threshold=global_threshold,
        )

        # Tag-level comparison (informational, printed but not blocking)
        tag_agg = result.get("tag_aggregates", {})
        if tag_agg:
            tag_comparison = compare_by_tag(
                tag_agg, baseline, threshold=global_threshold
            )
            print("\n=== Tag-level comparison ===")
            for tag, tag_report in sorted(tag_comparison["by_tag"].items()):
                status = "PASS" if tag_report["passed"] else "WARN"
                print(f"  [{status}] tag={tag!r}")
                for metric, entry in tag_report.get("regressions", {}).items():
                    tier = _metric_tier(metric)
                    print(
                        f"    [{tier}] {metric:<32} "
                        f"baseline={entry['baseline']:.4f}  "
                        f"current={entry['current']:.4f}  "
                        f"({_fmt_delta(entry['delta'])})"
                    )
                    if getattr(args, "ci_annotate", False):
                        msg = (
                            f"tag={tag!r}: {metric} regressed "
                            f"{entry['baseline']:.4f}\u2192{entry['current']:.4f} "
                            f"({_fmt_delta(entry['delta'])})"
                        )
                        print(f"::warning::{msg}")

        # Standard-metrics comparison (informational, never blocks)
        std_m = result.get("standard_metrics", {})
        std_baseline = baseline.get("standard_metrics", {}) if isinstance(baseline, dict) else {}
        if std_m and std_baseline:
            std_report = compare_to_baseline(
                std_m, std_baseline, threshold=global_threshold
            )
            print("\n=== Standard-run metrics comparison (informational) ===")
            _print_regression_report(
                {},
                std_report,
                ci_annotate=getattr(args, "ci_annotate", False),
            )

        # Resume-metrics comparison (informational, never blocks)
        res_m = result.get("resume_metrics", {})
        res_baseline = baseline.get("resume_metrics", {}) if isinstance(baseline, dict) else {}
        if res_m and res_baseline:
            res_report = compare_to_baseline(
                res_m, res_baseline, threshold=global_threshold
            )
            print("\n=== Resume-metrics comparison (informational) ===")
            _print_regression_report(
                {},
                res_report,
                ci_annotate=getattr(args, "ci_annotate", False),
            )

        print("\n=== Baseline comparison ===")
        _print_regression_report(
            per_case_reports,
            agg_report,
            hard_only=args.hard_fail_only,
            soft_only=getattr(args, "soft_warn_only", False),
            ci_annotate=getattr(args, "ci_annotate", False),
        )

        if getattr(args, "soft_warn_only", False):
            # Soft-warn-only: always exit 0 (informational only)
            print("\nINFO: soft-warn metric report complete (no build gate)")
            return

        if args.hard_fail_only:
            # Exit 1 only when a HARD_FAIL_METRICS metric regressed
            hard_regression = False
            for report in per_case_reports.values():
                if any(m in HARD_FAIL_METRICS for m in report["regressions"]):
                    hard_regression = True
                    break
            if not hard_regression:
                hard_regression = any(m in HARD_FAIL_METRICS for m in agg_report["regressions"])

            if hard_regression:
                print("\nFAILED: hard-fail metric regressions detected (see above)")
                print(f"Hard-fail metrics: {', '.join(sorted(HARD_FAIL_METRICS))}")
                sys.exit(1)
            print("\nPASSED: no hard-fail metric regressions")
        else:
            overall_passed = (
                all(r["passed"] for r in per_case_reports.values())
                and agg_report["passed"]
            )
            if not overall_passed:
                print("\nFAILED: metric regressions detected (see above)")
                sys.exit(1)
            print("\nPASSED: no regressions")


if __name__ == "__main__":
    main()