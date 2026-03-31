"""Eval runner -- execute the research workflow and aggregate metrics.

Design
------
Cases are loaded from ``tests/fixtures/eval_cases.json`` by default.  Each
case has the shape::

    {
        "id": str,
        "brief": str,
        "tags": list[str],
        "expected_tools": list[str],          # tool names agent must route to
        "expected_min_evidence": int,          # minimum evidence items expected
        "expected_citation_coverage": float,   # minimum fraction of evidence cited
        "expected_review_behavior": str,       # "approve" | "needs_review" | "any"
        "expected_resume_from": str | absent,  # if set, run a parent+resume pair
        "thresholds": dict[str, float],        # per-metric regression thresholds
    }

Resume cases (``expected_resume_from`` set) execute two runs:
  1. A full parent run driven to completion.
  2. A resume run bootstrapped from the parent state at the named checkpoint.

The ``resume_success_score`` metric is only meaningful for resume cases.

Each run is tagged with ``model_name`` and ``prompt_version`` so results
can be compared across experiments.

Return structure of ``run_eval()``::

    {
        "aggregate": {metric_name: float, ...},
        "per_case":  {case_id: {metric_name: float, ...}, ...},
        "runs": [
            {"case_id": str, "model_name": str, "prompt_version": str,
             "rep": int, "is_resume": bool,
             "metrics": {metric_name: float}, "state": dict},
            ...
        ],
    }
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from packages.agent.workflow import build_graph, initial_state
from packages.eval.metrics import compute_all

# Path resolved relative to this module so it works regardless of cwd.
_DEFAULT_FIXTURE = (
    Path(__file__).parent.parent.parent / "tests" / "fixtures" / "eval_cases.json"
)

# Legacy fallback briefs (used when fixture file is missing and no cases supplied).
_FALLBACK_BRIEFS = [
    "Analyse the impact of large language models on software development productivity.",
    "What are the main risks and benefits of autonomous vehicle adoption?",
    "Summarise current trends in renewable energy storage technology.",
]


def load_eval_cases(fixture_path: str | Path | None = None) -> list[dict[str, Any]]:
    """Load eval cases from a JSON fixture file.

    Falls back to three hardcoded briefs when the fixture file is absent.
    """
    path = Path(fixture_path) if fixture_path else _DEFAULT_FIXTURE
    if path.exists():
        with path.open() as f:
            return json.load(f)
    # Graceful fallback: wrap legacy briefs as minimal case dicts
    return [
        {"id": f"fallback_{i}", "brief": b, "tags": []}
        for i, b in enumerate(_FALLBACK_BRIEFS)
    ]


def _resolve_prompt_version(prompt_version: str | None) -> str:
    """Return *prompt_version* if set, else read from settings, else 'v0'."""
    if prompt_version is not None:
        return prompt_version
    try:
        from apps.api.config import get_settings
        return get_settings().default_prompt_version
    except Exception:
        return "v0"


async def run_single(
    brief: str,
    run_id: str = "eval-run",
    model_name: str = "mock",
    prompt_version: str | None = None,
) -> dict[str, Any]:
    """Execute the workflow on *brief* and return the final state dict.

    The ``model_name`` / ``prompt_version`` parameters are stored in the
    returned state dict so callers can tag results for comparison.
    """
    pv = _resolve_prompt_version(prompt_version)
    graph = build_graph()
    state = initial_state(task_id="eval-task", run_id=run_id, brief=brief, prompt_version=pv)
    # Inject model name so _model_name() helper in nodes can read it
    state["_model_name"] = model_name      # type: ignore[typeddict-unknown-key]
    async for chunk in graph.astream(state):
        for _, delta in chunk.items():
            state.update(delta)  # type: ignore[typeddict-item]
    result = dict(state)
    result["_model_name"] = model_name
    result["_prompt_version"] = pv
    return result


async def run_single_resume(
    brief: str,
    resume_from: str,
    parent_state: dict[str, Any],
    run_id: str = "eval-resume",
    model_name: str = "mock",
    prompt_version: str | None = None,
) -> dict[str, Any]:
    """Execute the workflow in resume mode, pre-populating from *parent_state*.

    The resume-from checkpoint determines which parent artefacts to forward:

    * ``plan_research``       — no pre-population
    * ``route_tools``         — plan
    * ``draft_report``        — plan, tool_plan, evidence_candidates
    * ``synthesize_findings`` — plan, tool_plan, evidence_candidates, findings
    """
    pv = _resolve_prompt_version(prompt_version)
    graph = build_graph()
    # Pre-populate according to the checkpoint being bypassed.
    kwargs: dict[str, Any] = {"resume_from": resume_from}
    if resume_from in ("route_tools", "draft_report", "synthesize_findings"):
        kwargs["plan"] = parent_state.get("plan")
    if resume_from in ("draft_report", "synthesize_findings"):
        kwargs["tool_plan"] = parent_state.get("tool_plan")
        kwargs["evidence_candidates"] = parent_state.get("evidence_candidates")
    if resume_from == "synthesize_findings":
        kwargs["findings"] = parent_state.get("findings")

    state = initial_state(task_id="eval-task", run_id=run_id, brief=brief, prompt_version=pv, **kwargs)
    # Inject model name so _model_name() helper in nodes can read it
    state["_model_name"] = model_name      # type: ignore[typeddict-unknown-key]
    async for chunk in graph.astream(state):
        for _, delta in chunk.items():
            state.update(delta)  # type: ignore[typeddict-item]
    result = dict(state)
    result["_model_name"] = model_name
    result["_prompt_version"] = pv
    return result


async def run_eval(
    cases: list[dict[str, Any]] | None = None,
    briefs: list[str] | None = None,  # legacy compat
    n_runs: int = 1,
    model_name: str = "mock",
    prompt_version: str | None = None,
    fixture_path: str | Path | None = None,
) -> dict[str, Any]:
    """Run the workflow on *cases* and return aggregate + per-case metrics.

    Parameters
    ----------
    cases:
        List of full case dicts (see module docstring).  Loaded from the
        fixture file when omitted.
    briefs:
        Legacy parameter: list of brief strings.  Wrapped as minimal case
        dicts when *cases* is None and *briefs* is provided.
    n_runs:
        Number of repetitions per case (useful for non-deterministic models).
    model_name:
        Model identifier forwarded to the workflow; ``"mock"`` for offline tests.
    prompt_version:
        Version tag forwarded to governance records and stored in results.
    fixture_path:
        Override path to the eval cases JSON fixture.
    """
    pv = _resolve_prompt_version(prompt_version)
    if cases is None:
        if briefs is not None:
            # Legacy caller supplied raw briefs
            cases = [{"id": f"brief_{i}", "brief": b, "tags": []} for i, b in enumerate(briefs)]
        else:
            cases = load_eval_cases(fixture_path)

    all_runs: list[dict[str, Any]] = []
    per_case: dict[str, list[dict[str, float]]] = {}

    for case in cases:
        case_id = case["id"]
        resume_from_checkpoint = case.get("expected_resume_from")
        per_case[case_id] = []

        for rep in range(n_runs):
            _parent_state: dict[str, Any] | None = None
            if resume_from_checkpoint:
                # Step 1: full parent run
                parent_run_id = f"eval-{case_id}-parent-{rep}"
                _parent_state = await run_single(
                    case["brief"],
                    run_id=parent_run_id,
                    model_name=model_name,
                    prompt_version=pv,
                )
                # Step 2: resume run from the declared checkpoint
                run_id = f"eval-{case_id}-resume-{rep}"
                state = await run_single_resume(
                    case["brief"],
                    resume_from=resume_from_checkpoint,
                    parent_state=_parent_state,
                    run_id=run_id,
                    model_name=model_name,
                    prompt_version=pv,
                )
                is_resume = True
            else:
                run_id = f"eval-{case_id}-{rep}"
                state = await run_single(
                    case["brief"],
                    run_id=run_id,
                    model_name=model_name,
                    prompt_version=pv,
                )
                is_resume = False

            metrics = compute_all(state, case, parent_state=_parent_state)
            all_runs.append({
                "case_id": case_id,
                "tags": case.get("tags", []),
                "model_name": model_name,
                "prompt_version": pv,
                "rep": rep,
                "is_resume": is_resume,
                "metrics": metrics,
                "state": state,
            })
            per_case[case_id].append(metrics)

    if not all_runs:
        return {"aggregate": {}, "per_case": {}, "runs": []}

    # Per-case averages (across repetitions)
    per_case_agg: dict[str, dict[str, float]] = {}
    for case_id, metric_list in per_case.items():
        keys = list(metric_list[0].keys())
        per_case_agg[case_id] = {
            k: sum(m[k] for m in metric_list) / len(metric_list)
            for k in keys
        }

    # Global averages across all runs
    all_metrics = [r["metrics"] for r in all_runs]
    keys = list(all_metrics[0].keys())
    aggregate = {
        k: sum(m[k] for m in all_metrics) / len(all_metrics)
        for k in keys
    }

    # Split by run type for separate aggregation
    resume_run_metrics = [r["metrics"] for r in all_runs if r["is_resume"]]
    standard_run_metrics = [r["metrics"] for r in all_runs if not r["is_resume"]]

    def _avg(metric_list: list[dict[str, float]]) -> dict[str, float]:
        if not metric_list:
            return {}
        ks = list(metric_list[0].keys())
        return {k: sum(m[k] for m in metric_list) / len(metric_list) for k in ks}

    resume_metrics = _avg(resume_run_metrics)
    standard_metrics = _avg(standard_run_metrics)

    # Tag-level aggregation: group per-run metrics by each tag, then average
    tag_bucket: dict[str, list[dict[str, float]]] = {}
    for run in all_runs:
        for tag in run.get("tags", []):
            tag_bucket.setdefault(tag, []).append(run["metrics"])
    tag_aggregates: dict[str, dict[str, float]] = {
        tag: _avg(metric_list) for tag, metric_list in tag_bucket.items()
    }

    return {
        "aggregate": aggregate,
        "standard_metrics": standard_metrics,
        "resume_metrics": resume_metrics,
        "per_case": per_case_agg,
        "tag_aggregates": tag_aggregates,
        "runs": all_runs,
    }


def run_eval_sync(
    cases: list[dict[str, Any]] | None = None,
    briefs: list[str] | None = None,
    n_runs: int = 1,
    model_name: str = "mock",
    prompt_version: str = "v1",
    fixture_path: str | Path | None = None,
) -> dict[str, Any]:
    """Synchronous wrapper around :func:`run_eval`."""
    return asyncio.run(run_eval(
        cases=cases,
        briefs=briefs,
        n_runs=n_runs,
        model_name=model_name,
        prompt_version=prompt_version,
        fixture_path=fixture_path,
    ))
