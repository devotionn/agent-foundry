"""Offline EvalRunner — runs eval cases against the compiled workflow."""
from __future__ import annotations

import asyncio
import json
import logging
import os
import pathlib
from typing import Any

log = logging.getLogger(__name__)


class EvalRunner:
    """Run offline eval against fixture cases.

    Usage (basic)::
        runner = EvalRunner()
        summary = asyncio.run(runner.run_all())
        print(summary)

    Usage (baseline comparison)::
        runner = EvalRunner(baseline_path=pathlib.Path("baseline.json"))
        summary = asyncio.run(runner.run_all())
        # summary["baseline_diff"] contains per-metric deltas
        # summary["ci_passed"] is True/False
    """

    def __init__(
        self,
        fixture_path: pathlib.Path | None = None,
        baseline_path: pathlib.Path | None = None,
    ) -> None:
        from eval.cases import EvalCase, load_cases
        self._fixture_path = fixture_path
        self._baseline_path = baseline_path
        self._cases: list[EvalCase] = load_cases(fixture_path)

    # ── Public API ────────────────────────────────────────

    async def run_all(self) -> dict[str, Any]:
        """Run all cases and return aggregated metrics."""
        results = []
        for case in self._cases:
            result = await self._run_case(case)
            results.append(result)
            log.info(
                "Eval case %s (%s): %s",
                case.id, case.category,
                "PASS" if result["passed"] else "FAIL",
            )

        from eval.metrics import compute_metrics, check_ci_thresholds
        summary = compute_metrics(results)
        summary["details"] = [
            {
                "id": r["case"].id,
                "category": r["case"].category,
                "passed": r["passed"],
                "checks": r["checks"],
            }
            for r in results
        ]

        # Baseline comparison
        if self._baseline_path and self._baseline_path.exists():
            from eval.metrics import compare_to_baseline
            baseline = json.loads(self._baseline_path.read_text(encoding="utf-8"))
            summary["baseline_diff"] = compare_to_baseline(summary, baseline)
        else:
            summary["baseline_diff"] = None

        # CI threshold check
        ci_passed, ci_failures = check_ci_thresholds(summary)
        summary["ci_passed"] = ci_passed
        summary["ci_failures"] = ci_failures

        return summary

    async def run_category(self, category: str) -> dict[str, Any]:
        """Run only cases of a specific category."""
        from eval.cases import EvalCase
        subset = [c for c in self._cases if c.category == category]
        results = [await self._run_case(c) for c in subset]

        from eval.metrics import compute_metrics
        return compute_metrics(results)

    def save_results(self, summary: dict[str, Any], path: pathlib.Path) -> None:
        """Persist summary to JSON (can be used as next run's baseline)."""
        # Remove non-serialisable EvalCase objects from details before saving
        exportable = {k: v for k, v in summary.items() if k != "details"}
        exportable["details"] = [
            {k: v for k, v in d.items() if k != "case"}
            for d in (summary.get("details") or [])
        ]
        path.write_text(json.dumps(exportable, indent=2, default=str), encoding="utf-8")
        log.info("EvalRunner: results saved to %s", path)

    def save_baseline(self, summary: dict[str, Any], path: pathlib.Path | None = None) -> pathlib.Path:
        """Save current run summary as the new baseline.

        Convenience wrapper around save_results(). Defaults to
        ``.eval_baseline.json`` in the current working directory.
        Returns the path that was written.
        """
        if path is None:
            path = pathlib.Path(".eval_baseline.json")
        self.save_results(summary, path)
        log.info("EvalRunner: baseline saved to %s", path)
        return path

    # ── Internal ──────────────────────────────────────────

    async def _run_case(self, case) -> dict[str, Any]:
        """Run one case through the pipeline and evaluate assertions."""
        try:
            final_state = await self._invoke_pipeline(case)
            checks = self._evaluate(case, final_state)
            passed = all(checks.values())
            return {"case": case, "predicted": final_state, "passed": passed, "checks": checks, "error": None}
        except Exception as exc:
            log.warning("Eval case %s failed with exception: %s", case.id, exc)
            return {
                "case": case,
                "predicted": {},
                "passed": False,
                "checks": {"pipeline_ran": False},
                "error": str(exc),
            }

    async def _invoke_pipeline(self, case) -> dict[str, Any]:
        """Build state and run through LangGraph workflow."""
        # Force test mode
        os.environ.setdefault("TESTING", "1")
        os.environ.setdefault("DASHSCOPE_API_KEY", os.environ.get("DASHSCOPE_API_KEY", "test-eval-key"))

        from agent.state import build_initial_state
        from agent.workflow import workflow

        inp = case.input
        state = build_initial_state(
            ticket_id=f"eval-{case.id}",
            run_id=f"eval-run-{case.id}",
            subject=inp.get("subject", ""),
            body=inp.get("body", ""),
            customer_email=inp.get("customer_email", "eval@test.com"),
            source_channel=inp.get("source_channel", "api"),
        )
        final = await workflow.ainvoke(state)
        return dict(final)

    def _evaluate(self, case, final_state: dict[str, Any]) -> dict[str, bool]:
        """Evaluate all assertions in case.expected against final_state."""
        checks: dict[str, bool] = {}
        expected = case.expected

        # Route / classification assertions
        if "category" in expected:
            checks["category_correct"] = (
                final_state.get("category") == expected["category"]
            )

        if "sub_category" in expected:
            checks["sub_category_correct"] = (
                final_state.get("sub_category") == expected["sub_category"]
            )

        # HITL assertions
        if "hitl_triggered" in expected:
            predicted_hitl = final_state.get("next_step") == "HITL"
            checks["hitl_correct"] = (predicted_hitl == expected["hitl_triggered"])

        if "hitl_reason_in" in expected:
            # Checks that hitl_reason is one of the expected values
            checks["hitl_reason_ok"] = (
                final_state.get("hitl_reason") in expected["hitl_reason_in"]
            )

        # Risk assertions
        if "risk_flag_in" in expected:
            flags = final_state.get("risk_flags") or []
            checks["risk_flag_present"] = any(
                f in flags for f in expected["risk_flag_in"]
            )

        if "risk_flag_absent" in expected:
            flags = final_state.get("risk_flags") or []
            checks["risk_flag_absent"] = not any(
                f in flags for f in expected["risk_flag_absent"]
            )

        # Retrieval assertions
        if "retrieval_quality_in" in expected:
            checks["retrieval_quality_ok"] = (
                final_state.get("retrieval_quality") in expected["retrieval_quality_in"]
            )

        if "chunks_min" in expected:
            chunks = final_state.get("retrieved_chunks") or []
            checks["chunks_retrieved_ok"] = len(chunks) >= expected["chunks_min"]

        # Rerank assertions (passes when all chunks have ok or test_skip status)
        if "rerank_ok" in expected:
            chunks = final_state.get("retrieved_chunks") or []
            checks["rerank_ok"] = all(
                getattr(c, "rerank_status", "test_skip") in ("ok", "test_skip")
                for c in chunks
            ) if expected["rerank_ok"] else True

        # First-hit quality assertions
        if "first_hit_quality_in" in expected:
            checks["first_hit_quality_ok"] = (
                final_state.get("first_hit_quality") in expected["first_hit_quality_in"]
            )

        # Draft assertions
        if "draft_has_content" in expected and expected["draft_has_content"]:
            content = final_state.get("draft_content") or ""
            checks["draft_has_content"] = len(content) > 50

        if "draft_type_in" in expected:
            checks["draft_type_ok"] = (
                final_state.get("draft_type") in expected["draft_type_in"]
            )

        # Priority assertions
        if "priority" in expected:
            checks["priority_correct"] = (
                final_state.get("priority") == expected["priority"]
            )

        if "priority_in" in expected:
            checks["priority_in_range"] = (
                final_state.get("priority") in expected["priority_in"]
            )

        # Default: pipeline completed without error
        checks["pipeline_ran"] = final_state.get("pipeline_status") != "failed"

        return checks

