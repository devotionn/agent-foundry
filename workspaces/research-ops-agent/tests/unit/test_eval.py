"""Tests for eval metrics and baseline comparison."""
import pytest
from packages.eval.metrics import (
    planning_quality, tool_routing_accuracy, evidence_relevance_mean,
    citation_coverage, unsupported_claim_score,
    evidence_count_score, unnecessary_review_score, resume_success_score,
    evidence_diversity_score, citation_precision_score, low_score_citation_rate,
    review_trigger_precision, rerun_improvement_score,
    compute_all, HARD_FAIL_METRICS, SOFT_WARN_METRICS,
)
from packages.eval.baseline import compare_to_baseline, save_baseline, load_baseline


def _make_state(plan=None, tool_plan=None, evidence=None, report="",
                needs_review=False, reused_checkpoints=None):
    return {
        "plan": plan or [],
        "tool_plan": tool_plan or [],
        "evidence_candidates": evidence or [],
        "report_markdown": report,
        "needs_review": needs_review,
        "reused_checkpoints": reused_checkpoints or [],
    }


class TestPlanningQuality:
    def test_empty_plan_zero(self):
        assert planning_quality(_make_state()) == 0.0

    def test_five_questions_max(self):
        state = _make_state(plan=["q"] * 5)
        assert planning_quality(state) == 1.0

    def test_two_questions_partial(self):
        state = _make_state(plan=["q1", "q2"])
        assert planning_quality(state) == pytest.approx(0.4)

    def test_more_than_five_capped(self):
        state = _make_state(plan=["q"] * 10)
        assert planning_quality(state) == 1.0


class TestToolRoutingAccuracy:
    def test_no_plan_zero(self):
        assert tool_routing_accuracy(_make_state()) == 0.0

    def test_all_assigned(self):
        state = _make_state(
            plan=["q1"],
            tool_plan=[{"tool": "web_search", "query": "q1"}],
        )
        assert tool_routing_accuracy(state) == 1.0

    def test_partial_assignment(self):
        state = _make_state(
            plan=["q1", "q2"],
            tool_plan=[{"tool": "web_search", "query": "q1"}],
        )
        assert tool_routing_accuracy(state) == pytest.approx(0.5)

    def test_with_expected_tools_all_present(self):
        state = _make_state(
            plan=["q1"],
            tool_plan=[
                {"tool": "web_search", "query": "q1"},
                {"tool": "file_search", "query": "q1"},
            ],
        )
        case = {"expected_tools": ["web_search", "file_search"]}
        # assignment_fraction=1.0, tool_coverage=1.0 -> average 1.0
        assert tool_routing_accuracy(state, case) == 1.0

    def test_with_expected_tools_missing_one(self):
        state = _make_state(
            plan=["q1"],
            tool_plan=[{"tool": "web_search", "query": "q1"}],
        )
        case = {"expected_tools": ["web_search", "file_search"]}
        # assignment_fraction=1.0, tool_coverage=0.5 -> average 0.75
        assert tool_routing_accuracy(state, case) == pytest.approx(0.75)

    def test_with_expected_tools_superset_ok(self):
        # Having MORE tools than expected is fine (tool_coverage=1.0)
        state = _make_state(
            plan=["q1"],
            tool_plan=[
                {"tool": "web_search", "query": "q1"},
                {"tool": "file_search", "query": "q1"},
            ],
        )
        case = {"expected_tools": ["web_search"]}
        assert tool_routing_accuracy(state, case) == 1.0


class TestEvidenceRelevanceMean:
    def test_no_evidence_zero(self):
        assert evidence_relevance_mean(_make_state()) == 0.0

    def test_mean_score(self):
        ev = [{"score": 0.8}, {"score": 0.6}]
        assert evidence_relevance_mean(_make_state(evidence=ev)) == pytest.approx(0.7)


class TestCitationCoverage:
    def test_no_evidence_zero(self):
        assert citation_coverage(_make_state()) == 0.0

    def test_all_cited(self):
        ev = [{"score": 0.9}] * 3
        report = "See [1] and [2] and [3]."
        state = _make_state(evidence=ev, report=report)
        assert citation_coverage(state) == 1.0

    def test_partial_citation(self):
        ev = [{"score": 0.9}] * 4
        report = "[1] [2]"
        state = _make_state(evidence=ev, report=report)
        assert citation_coverage(state) == pytest.approx(0.5)


class TestUnsupportedClaimScore:
    def test_no_citations_perfect(self):
        assert unsupported_claim_score(_make_state()) == 1.0

    def test_all_valid_citations(self):
        ev = [{"score": 0.9}] * 3
        report = "[1] [2] [3]"
        state = _make_state(evidence=ev, report=report)
        assert unsupported_claim_score(state) == 1.0

    def test_invalid_citation_lowers_score(self):
        ev = [{"score": 0.9}]  # only 1 evidence item
        report = "[1] [5]"     # [5] is invalid
        state = _make_state(evidence=ev, report=report)
        score = unsupported_claim_score(state)
        assert score < 1.0


class TestEvidenceCountScore:
    def test_no_expectation_returns_one(self):
        assert evidence_count_score(_make_state()) == 1.0

    def test_meets_minimum(self):
        ev = [{}] * 5
        case = {"expected_min_evidence": 3}
        assert evidence_count_score(_make_state(evidence=ev), case) == 1.0

    def test_below_minimum(self):
        ev = [{}] * 1
        case = {"expected_min_evidence": 4}
        assert evidence_count_score(_make_state(evidence=ev), case) == pytest.approx(0.25)

    def test_zero_expected_returns_one(self):
        case = {"expected_min_evidence": 0}
        assert evidence_count_score(_make_state(), case) == 1.0


class TestUnnecessaryReviewScore:
    def test_no_expectation_returns_one(self):
        assert unnecessary_review_score(_make_state()) == 1.0

    def test_approve_expected_and_not_reviewing(self):
        case = {"expected_review_behavior": "approve"}
        assert unnecessary_review_score(_make_state(needs_review=False), case) == 1.0

    def test_approve_expected_but_reviewing(self):
        case = {"expected_review_behavior": "approve"}
        assert unnecessary_review_score(_make_state(needs_review=True), case) == 0.0

    def test_needs_review_expected_and_reviewing(self):
        case = {"expected_review_behavior": "needs_review"}
        assert unnecessary_review_score(_make_state(needs_review=True), case) == 1.0

    def test_needs_review_expected_but_not_reviewing(self):
        case = {"expected_review_behavior": "needs_review"}
        assert unnecessary_review_score(_make_state(needs_review=False), case) == 0.0

    def test_any_always_passes(self):
        case = {"expected_review_behavior": "any"}
        assert unnecessary_review_score(_make_state(needs_review=True), case) == 1.0
        assert unnecessary_review_score(_make_state(needs_review=False), case) == 1.0


class TestResumeSuccessScore:
    def test_no_resume_expectation_returns_one(self):
        assert resume_success_score(_make_state()) == 1.0

    def test_resume_expected_and_succeeded(self):
        case = {"expected_resume_from": "synthesize_findings"}
        state = _make_state(
            reused_checkpoints=["ingest_brief", "plan_research"],
            report="# Report\n\nContent [1]",
        )
        assert resume_success_score(state, case) == 1.0

    def test_resume_expected_but_no_reused_checkpoints(self):
        case = {"expected_resume_from": "synthesize_findings"}
        state = _make_state(reused_checkpoints=[], report="# Report\n\nContent")
        assert resume_success_score(state, case) == 0.0

    def test_resume_expected_but_no_report(self):
        case = {"expected_resume_from": "synthesize_findings"}
        state = _make_state(reused_checkpoints=["ingest_brief"], report="")
        assert resume_success_score(state, case) == 0.0


class TestComputeAll:
    def test_returns_all_metrics(self):
        state = _make_state(plan=["q1"])
        result = compute_all(state)
        for key in [
            "planning_quality", "tool_routing_accuracy",
            "evidence_relevance_mean", "citation_coverage",
            "unsupported_claim_score",
            "evidence_count_score", "unnecessary_review_score", "resume_success_score",
        ]:
            assert key in result
            assert 0.0 <= result[key] <= 1.0

    def test_case_aware_metrics_differ_without_case(self):
        # Without a case, evidence_count_score and review scores are neutral
        state = _make_state(plan=["q1"])
        result = compute_all(state)
        assert result["evidence_count_score"] == 1.0
        assert result["unnecessary_review_score"] == 1.0
        assert result["resume_success_score"] == 1.0

    def test_case_aware_metrics_with_failing_case(self):
        # With a case that has strict expectations, failing state scores low
        state = _make_state(plan=["q1"], needs_review=True)
        case = {
            "expected_review_behavior": "approve",
            "expected_min_evidence": 10,
        }
        result = compute_all(state, case)
        assert result["unnecessary_review_score"] == 0.0
        assert result["evidence_count_score"] == 0.0  # 0 evidence vs 10 expected


# ── Eval runner version governance ───────────────────────────────────────────

class TestEvalRunnerVersionGovernance:
    """run_single / run_eval must propagate prompt_version from settings, not hardcode 'v1'."""

    def test_run_single_default_prompt_version_comes_from_settings(self):
        import asyncio
        from apps.api.config import get_settings
        from packages.eval.runner import run_single

        state = asyncio.run(run_single(brief="What is AI?"))
        expected = get_settings().default_prompt_version
        assert state["prompt_version"] == expected, (
            f"run_single default prompt_version should be {expected!r}, got {state['prompt_version']!r}"
        )

    def test_run_single_explicit_prompt_version_propagates_to_llm_calls(self):
        import asyncio
        from packages.eval.runner import run_single

        state = asyncio.run(run_single(brief="What is AI?", prompt_version="v99-eval"))
        assert state["prompt_version"] == "v99-eval"
        for rec in state.get("llm_calls", []):
            assert rec["prompt_version"] == "v99-eval", (
                f"llm_call on '{rec['node_name']}' has prompt_version={rec['prompt_version']!r}, expected 'v99-eval'"
            )

    def test_run_eval_default_prompt_version_comes_from_settings(self):
        import asyncio
        from apps.api.config import get_settings
        from packages.eval.runner import run_eval

        result = asyncio.run(run_eval(briefs=["What is AI?"]))
        expected = get_settings().default_prompt_version
        for run in result["runs"]:
            assert run["prompt_version"] == expected


class TestBaselineComparison:
    def test_no_regression_passes(self):
        current  = {"planning_quality": 1.0, "evidence_relevance_mean": 0.9}
        baseline = {"planning_quality": 1.0, "evidence_relevance_mean": 0.85}
        report = compare_to_baseline(current, baseline, threshold=0.1)
        assert report["passed"] is True

    def test_regression_fails(self):
        current  = {"planning_quality": 0.5}
        baseline = {"planning_quality": 1.0}
        report = compare_to_baseline(current, baseline, threshold=0.1)
        assert report["passed"] is False
        assert "planning_quality" in report["regressions"]

    def test_new_metric_not_compared(self):
        current  = {"new_metric": 0.8, "planning_quality": 1.0}
        baseline = {"planning_quality": 1.0}
        report = compare_to_baseline(current, baseline)
        assert report["passed"] is True

    def test_per_metric_threshold_override(self):
        # With a relaxed threshold for citation_coverage, a 0.12pp drop passes
        current  = {"citation_coverage": 0.88}
        baseline = {"citation_coverage": 1.0}
        # Global threshold 0.1 would flag this; per-metric 0.15 should not
        report = compare_to_baseline(
            current, baseline,
            threshold=0.1,
            metric_thresholds={"citation_coverage": 0.15},
        )
        assert report["passed"] is True

    def test_per_metric_threshold_still_fails_large_regression(self):
        current  = {"citation_coverage": 0.5}
        baseline = {"citation_coverage": 1.0}
        report = compare_to_baseline(
            current, baseline,
            threshold=0.1,
            metric_thresholds={"citation_coverage": 0.15},
        )
        assert report["passed"] is False

    def test_per_case_baseline_lookup(self):
        current  = {"planning_quality": 0.5}
        baseline = {
            "aggregate": {"planning_quality": 1.0},
            "per_case": {"my_case": {"planning_quality": 0.6}},
        }
        # Using per-case sub-dict: 0.5 vs 0.6 = -0.1, at threshold=0.1 it's borderline
        report = compare_to_baseline(current, baseline, threshold=0.1, case_id="my_case")
        # delta == -0.1, threshold == 0.1 -> strict less-than: -0.1 < -0.1 is False -> passed


# ── Quality metrics ──────────────────────────────────────────────────────────

class TestEvidenceDiversityScore:
    def test_no_evidence_returns_one(self):
        assert evidence_diversity_score(_make_state()) == 1.0

    def test_all_same_source_and_domain(self):
        ev = [{"source_type": "web", "domain": "example.com"}] * 4
        # 1 unique pair out of 4 candidates → 0.25
        assert evidence_diversity_score(_make_state(evidence=ev)) == pytest.approx(0.25)

    def test_all_unique_pairs_max(self):
        ev = [
            {"source_type": "web", "domain": "a.com"},
            {"source_type": "file", "domain": "b.com"},
            {"source_type": "web", "domain": "c.com"},
        ]
        assert evidence_diversity_score(_make_state(evidence=ev)) == pytest.approx(1.0)

    def test_partial_diversity(self):
        ev = [
            {"source_type": "web", "domain": "a.com"},
            {"source_type": "web", "domain": "a.com"},  # duplicate
            {"source_type": "file", "domain": "b.com"},
        ]
        # 2 unique pairs, 3 items → 2/3
        assert evidence_diversity_score(_make_state(evidence=ev)) == pytest.approx(2 / 3)


class TestCitationPrecisionScore:
    def test_no_evidence_returns_one(self):
        assert citation_precision_score(_make_state()) == 1.0

    def test_no_citations_returns_one(self):
        ev = [{"score": 0.9}, {"score": 0.3}]
        assert citation_precision_score(_make_state(evidence=ev, report="No refs.")) == 1.0

    def test_only_high_quality_cited(self):
        # evidence scores: [0.9, 0.3] — median = 0.3 (index 1 of sorted [0.3, 0.9])
        # citation [1] is score 0.9 >= 0.3 → precision 1.0
        ev = [{"score": 0.9}, {"score": 0.3}]
        report = "Finding [1]."
        assert citation_precision_score(_make_state(evidence=ev, report=report)) == 1.0

    def test_only_low_quality_cited(self):
        # scores: [0.9, 0.3], median = 0.3 — cite [2] (score 0.3, NOT >= median 0.9 for upper half)
        # Wait: median of [0.3, 0.9] at index 1 = 0.9; 0.3 < 0.9 → not high quality
        ev = [{"score": 0.9}, {"score": 0.3}]
        report = "Finding [2]."  # 0.3 score
        # median = sorted([0.9, 0.3])[1] = 0.9; cited item score 0.3 < 0.9 → 0/1 high quality
        assert citation_precision_score(_make_state(evidence=ev, report=report)) == 0.0


class TestLowScoreCitationRate:
    def test_no_evidence_returns_one(self):
        assert low_score_citation_rate(_make_state()) == 1.0

    def test_no_citations_returns_one(self):
        ev = [{"score": 0.9}]
        assert low_score_citation_rate(_make_state(evidence=ev, report="")) == 1.0

    def test_all_low_quality_cited(self):
        # scores: [0.9, 0.1] — sorted median at index 1 = 0.9; cite [2] (0.1 < 0.9) → low
        ev = [{"score": 0.9}, {"score": 0.1}]
        report = "[2]"
        # 1 / 1 cited are below median → 1 - 1.0 = 0.0
        assert low_score_citation_rate(_make_state(evidence=ev, report=report)) == 0.0

    def test_all_high_quality_cited(self):
        ev = [{"score": 0.9}, {"score": 0.1}]
        report = "[1]"  # score 0.9 >= median 0.9 → not below median
        assert low_score_citation_rate(_make_state(evidence=ev, report=report)) == 1.0


class TestReviewTriggerPrecision:
    def test_no_case_or_any_returns_one(self):
        assert review_trigger_precision(_make_state()) == 1.0

    def test_approve_expected_trigger_suppressed(self):
        case = {"expected_review_behavior": "approve"}
        assert review_trigger_precision(_make_state(needs_review=False), case) == 1.0

    def test_approve_expected_false_positive(self):
        case = {"expected_review_behavior": "approve"}
        assert review_trigger_precision(_make_state(needs_review=True), case) == 0.0

    def test_needs_review_expected_correctly_triggered(self):
        case = {"expected_review_behavior": "needs_review"}
        assert review_trigger_precision(_make_state(needs_review=True), case) == 1.0

    def test_needs_review_expected_false_negative(self):
        case = {"expected_review_behavior": "needs_review"}
        assert review_trigger_precision(_make_state(needs_review=False), case) == 0.0


class TestRerunImprovementScore:
    def test_non_resume_case_returns_one(self):
        assert rerun_improvement_score(_make_state()) == 1.0

    def test_resume_case_empty_report_zero(self):
        case = {"expected_resume_from": "draft_report"}
        assert rerun_improvement_score(_make_state(report=""), case) == 0.0

    def test_resume_case_improved_report(self):
        case = {"expected_resume_from": "draft_report"}
        state = _make_state(report="New improved report content.")
        parent = _make_state(report="Old report content.")
        assert rerun_improvement_score(state, case, parent_state=parent) == 1.0

    def test_resume_case_identical_report(self):
        case = {"expected_resume_from": "draft_report"}
        state = _make_state(report="Same report.")
        parent = _make_state(report="Same report.")
        assert rerun_improvement_score(state, case, parent_state=parent) == 0.5

    def test_resume_case_no_parent_state_neutral(self):
        case = {"expected_resume_from": "draft_report"}
        state = _make_state(report="Some report.")
        assert rerun_improvement_score(state, case, parent_state=None) == 1.0


class TestMetricTiers:
    def test_hard_fail_metrics_are_structural(self):
        expected_hard = {
            "planning_quality",
            "unsupported_claim_score",
            "evidence_count_score",
            "resume_success_score",
            "rerun_improvement_score",
        }
        assert HARD_FAIL_METRICS == expected_hard

    def test_soft_warn_metrics_include_all_quality_metrics(self):
        quality_metrics = {
            "evidence_diversity_score",
            "citation_precision_score",
            "low_score_citation_rate",
            "review_trigger_precision",
        }
        assert quality_metrics.issubset(SOFT_WARN_METRICS)

    def test_no_metric_in_both_tiers(self):
        assert HARD_FAIL_METRICS.isdisjoint(SOFT_WARN_METRICS)

    def test_compute_all_covers_both_tiers(self):
        result = compute_all(_make_state(plan=["q1"]))
        all_defined = HARD_FAIL_METRICS | SOFT_WARN_METRICS
        for m in all_defined:
            assert m in result, f"metric {m!r} missing from compute_all output"


class TestSaveBaselineWritesToDisk:
    def test_saves_and_reloads_flat(self, tmp_path):
        path = tmp_path / "baseline.json"
        metrics = {"planning_quality": 1.0, "evidence_count_score": 0.9}
        save_baseline(metrics, path)
        loaded = load_baseline(path)
        assert loaded == metrics

    def test_saves_and_reloads_per_case(self, tmp_path):
        path = tmp_path / "baseline.json"
        metrics = {"planning_quality": 1.0}
        per_case = {"case_a": {"planning_quality": 0.8}}
        save_baseline(metrics, path, per_case=per_case)
        loaded = load_baseline(path)
        assert loaded["aggregate"] == metrics
        assert loaded["per_case"] == per_case

    def test_saves_tag_aggregates(self, tmp_path):
        path = tmp_path / "baseline.json"
        metrics = {"planning_quality": 1.0}
        per_case = {"case_a": {"planning_quality": 0.8}}
        tag_agg = {"ai": {"planning_quality": 0.9}}
        save_baseline(metrics, path, per_case=per_case, tag_aggregates=tag_agg)
        loaded = load_baseline(path)
        assert loaded["tag_aggregates"] == tag_agg

    def test_saves_resume_metrics(self, tmp_path):
        path = tmp_path / "baseline.json"
        metrics = {"planning_quality": 1.0}
        per_case = {"case_a": {"planning_quality": 0.8}}
        resume_m = {"resume_success_score": 1.0, "rerun_improvement_score": 0.9}
        save_baseline(metrics, path, per_case=per_case, resume_metrics=resume_m)
        loaded = load_baseline(path)
        assert loaded["resume_metrics"] == resume_m

    def test_creates_parent_directory(self, tmp_path):
        path = tmp_path / "nested" / "dir" / "baseline.json"
        save_baseline({"planning_quality": 1.0}, path)
        assert path.exists()

    def test_saves_standard_metrics(self, tmp_path):
        path = tmp_path / "baseline.json"
        metrics = {"planning_quality": 1.0}
        per_case = {"case_a": {"planning_quality": 0.8}}
        std_m = {"planning_quality": 1.0, "rerun_improvement_score": 1.0}
        save_baseline(metrics, path, per_case=per_case, standard_metrics=std_m)
        loaded = load_baseline(path)
        assert loaded["standard_metrics"] == std_m


# ── Runner standard/resume split ─────────────────────────────────────────────

class TestRunnerSplit:
    """run_eval() must split metrics into standard_metrics and resume_metrics."""

    def test_standard_only_cases_produce_no_resume_metrics(self):
        """When no resume cases are present, resume_metrics is empty."""
        import asyncio
        from packages.eval.runner import run_eval

        result = asyncio.run(run_eval(briefs=["Analyse AI safety research."]))
        assert result["standard_metrics"]                  # non-empty
        assert result["resume_metrics"] == {}             # no resume runs

    def test_standard_metrics_equals_aggregate_without_resume_cases(self):
        """With only standard cases, standard_metrics == aggregate."""
        import asyncio
        from packages.eval.runner import run_eval

        result = asyncio.run(run_eval(briefs=["Analyse cloud storage trends."]))
        assert result["standard_metrics"] == result["aggregate"]

    def test_resume_case_populates_resume_metrics(self):
        """A resume case produces non-empty resume_metrics."""
        import asyncio
        from packages.eval.runner import run_eval

        cases = [{
            "id": "res_test",
            "brief": "Analyse AI safety.",
            "tags": [],
            "expected_resume_from": "synthesize_findings",
        }]
        result = asyncio.run(run_eval(cases=cases))
        assert result["resume_metrics"]                   # non-empty
        # Only the resume run (not the parent prep run) is in standard? No:
        # parent runs are excluded from all_runs entirely; only resume entries land there.
        # standard_metrics should be empty (no standard entries).
        assert result["standard_metrics"] == {}

    def test_mixed_cases_split_correctly(self):
        """Mix of standard and resume cases: both halves independent."""
        import asyncio
        from packages.eval.runner import run_eval

        cases = [
            {"id": "std",  "brief": "Analyse cloud.", "tags": []},
            {"id": "res",  "brief": "Analyse AI.",   "tags": [],
             "expected_resume_from": "synthesize_findings"},
        ]
        result = asyncio.run(run_eval(cases=cases))
        assert result["standard_metrics"]
        assert result["resume_metrics"]
        # Standard cases have rerun_improvement_score=1.0 (non-resume → neutral)
        assert result["standard_metrics"]["rerun_improvement_score"] == 1.0
        # Resume cases in mock mode produce identical reports → 0.5
        assert result["resume_metrics"]["rerun_improvement_score"] == pytest.approx(0.5)

    def test_all_runs_have_is_resume_flag(self):
        """Every run entry in result['runs'] must have an is_resume bool."""
        import asyncio
        from packages.eval.runner import run_eval

        cases = [
            {"id": "s", "brief": "AI safety.", "tags": []},
            {"id": "r", "brief": "AI safety.", "tags": [],
             "expected_resume_from": "draft_report"},
        ]
        result = asyncio.run(run_eval(cases=cases))
        for run in result["runs"]:
            assert "is_resume" in run
            assert isinstance(run["is_resume"], bool)


# ── compare_by_tag ────────────────────────────────────────────────────────────

class TestCompareByTag:
    def test_no_regression_passes(self):
        from packages.eval.baseline import compare_by_tag

        current = {"ai": {"planning_quality": 1.0, "evidence_relevance_mean": 0.85}}
        baseline = {"tag_aggregates": {"ai": {"planning_quality": 1.0, "evidence_relevance_mean": 0.80}}}
        result = compare_by_tag(current, baseline, threshold=0.1)
        assert result["passed"] is True
        assert result["by_tag"]["ai"]["passed"] is True

    def test_regression_in_one_tag_detected(self):
        from packages.eval.baseline import compare_by_tag

        current = {"ai": {"planning_quality": 0.5}}   # large drop
        baseline = {"tag_aggregates": {"ai": {"planning_quality": 1.0}}}
        result = compare_by_tag(current, baseline, threshold=0.1)
        assert result["passed"] is False
        assert "planning_quality" in result["by_tag"]["ai"]["regressions"]

    def test_tag_not_in_baseline_skipped(self):
        """A new tag that has no baseline entry is ignored (no false regression)."""
        from packages.eval.baseline import compare_by_tag

        current = {"new_tag": {"planning_quality": 0.6}}
        baseline = {"tag_aggregates": {}}
        result = compare_by_tag(current, baseline, threshold=0.1)
        # No baseline entry → nothing to compare; tag passes trivially
        assert result["by_tag"]["new_tag"]["passed"] is True

    def test_improvement_recorded(self):
        from packages.eval.baseline import compare_by_tag

        current = {"ai": {"planning_quality": 1.0}}
        baseline = {"tag_aggregates": {"ai": {"planning_quality": 0.8}}}
        result = compare_by_tag(current, baseline, threshold=0.1)
        assert result["passed"] is True
        assert "planning_quality" in result["by_tag"]["ai"]["improvements"]


# ── compare_runs ─────────────────────────────────────────────────────────────

class TestCompareRuns:
    def _make_result(self, agg: dict, per_case: dict) -> dict:
        return {"aggregate": agg, "per_case": per_case}

    def test_identical_runs_no_regression(self):
        from packages.eval.baseline import compare_runs

        m = {"planning_quality": 1.0}
        run_a = self._make_result(m, {"c": m})
        run_b = self._make_result(m, {"c": m})
        result = compare_runs(run_a, run_b, threshold=0.05)
        assert result["passed"] is True

    def test_regression_detected_in_per_case(self):
        from packages.eval.baseline import compare_runs

        run_a = self._make_result({"planning_quality": 1.0}, {"c": {"planning_quality": 1.0}})
        run_b = self._make_result({"planning_quality": 0.5}, {"c": {"planning_quality": 0.5}})
        result = compare_runs(run_a, run_b, threshold=0.05)
        assert result["passed"] is False
        assert "planning_quality" in result["per_case"]["c"]["regressions"]

    def test_improvement_recorded_in_aggregate(self):
        from packages.eval.baseline import compare_runs

        run_a = self._make_result({"citation_coverage": 0.7}, {"c": {}})
        run_b = self._make_result({"citation_coverage": 1.0}, {"c": {}})
        result = compare_runs(run_a, run_b, threshold=0.05)
        assert result["passed"] is True
        assert "citation_coverage" in result["aggregate"]["improvements"]

    def test_missing_metric_in_run_a_skipped(self):
        """Metrics absent from run_a are not compared (new metric in run_b)."""
        from packages.eval.baseline import compare_runs

        run_a = self._make_result({}, {"c": {}})
        run_b = self._make_result({"new_metric": 0.7}, {"c": {}})
        result = compare_runs(run_a, run_b, threshold=0.05)
        assert result["passed"] is True

