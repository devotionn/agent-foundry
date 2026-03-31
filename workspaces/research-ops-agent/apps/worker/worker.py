"""Research Ops Agent — durable background worker (Phase 3: Evidence Ledger + HITL).

Execution model
---------------
  while True:
    1. Open a DB transaction and claim the oldest QUEUED RESEARCH_RUN job
    2. If no job: sleep and retry
    3. Resolve run + task — mark run RUNNING
    4. Execute the 9-node LangGraph research workflow (streaming)
       - Each chunk → write AgentStep SUCCEEDED in one shot
       - Heartbeat before each chunk to extend the job lease
    5. After graph completes:
       a. Persist evidence_candidates → EvidenceItem rows
       b. Persist report_markdown    → ReportDraft row
       c. Check needs_review flag
          - True  → run.status = NEEDS_REVIEW (awaits operator review via API)
          - False → run.status = SUCCEEDED
    6. On any error → mark run FAILED, retry job or permanently fail it

Lease safety
------------
Heartbeat fires before each LangGraph node chunk is processed.
If the worker dies, the lease expires and another worker can reclaim.

HITL (Human-in-the-Loop)
------------------------
apply_human_review node sets needs_review=True when any heuristic fires.
The operator reviews via POST /v1/runs/{id}/review (approve / reject / request_rerun).
"""
from __future__ import annotations

import asyncio
import json
import logging
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path

# ── Make workspace root importable ───────────────────────────────────────────
_WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
if str(_WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(_WORKSPACE_ROOT))

from apps.api.config import get_settings
from apps.api.database import create_all_tables, get_session_factory, init_engine
from apps.api.models import EvidenceItem, ReportDraft  # noqa: F401 — register metadata
from apps.api.models.agent_step import AgentStep       # noqa: F401
from apps.api.models.job import Job
from apps.api.models.llm_call import LlmCall           # noqa: F401 — register metadata
from apps.api.models.research_run import ResearchRun
from apps.api.repositories.audit_repo import AuditRepository
from apps.api.repositories.evidence_repo import EvidenceRepository
from apps.api.repositories.job_repo import JobRepository
from apps.api.repositories.llm_call_repo import LlmCallRepository
from apps.api.repositories.report_repo import ReportRepository
from apps.api.repositories.run_repo import RunRepository
from apps.api.repositories.step_repo import StepRepository
from apps.api.repositories.task_repo import TaskRepository
from packages.agent.workflow import build_graph, initial_state

# ── Logging ───────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("worker")


# ── Worker logic ──────────────────────────────────────────────────────────────


async def _execute_run(
    job: Job,
    run: ResearchRun,
    brief: str,
    db_factory,
    lease_seconds: int,
    resume_from: str | None = None,
    operator_note: str | None = None,
    plan: list[str] | None = None,
    tool_plan: list[dict] | None = None,
    evidence_candidates: list[dict] | None = None,
    findings: str | None = None,
    prompt_version: str = "v1",
    model_name: str = "mock",
) -> dict:
    """Execute the LangGraph workflow and return the final state dict.

    Streams the graph node-by-node:
      - Writes an AgentStep record (SUCCEEDED or SKIPPED) for each node.
      - Extends the job lease (heartbeat) before processing each chunk.

    Pre-populated data per checkpoint
    ---------------------------------
    plan_research       — nothing extra
    route_tools         — plan
    draft_report        — plan, tool_plan, evidence_candidates
    synthesize_findings — plan, tool_plan, evidence_candidates, findings

    Returns the accumulated final state so the caller can persist
    evidence + report and check the HITL flag.
    """
    graph = build_graph()
    state = initial_state(
        task_id=run.task_id,
        run_id=run.id,
        brief=brief,
        resume_from=resume_from,
        operator_note=operator_note,
        plan=plan,
        tool_plan=tool_plan,
        evidence_candidates=evidence_candidates,
        findings=findings,
        prompt_version=prompt_version,
        model_name=model_name,
    )

    async for chunk in graph.astream(state):
        for node_name, delta in chunk.items():
            # ── Heartbeat ─────────────────────────────────────────────────
            async with db_factory() as db:
                async with db.begin():
                    refreshed = await JobRepository(db).get(job.id)
                    if refreshed:
                        await JobRepository(db).heartbeat(refreshed, lease_seconds)

            # ── Write step record (SUCCEEDED or SKIPPED) ──────────────────
            node_log = next(
                (e for e in reversed(delta.get("step_logs", []))
                 if e.get("step") == node_name),
                None,
            )
            # Compute per-step connector metadata from new tool_errors in delta.
            # tool_errors is the full accumulated list; slice from old count to get
            # only the entries added by this specific node.
            _old_err_count = len(state.get("tool_errors", []))
            _new_errs = (delta.get("tool_errors") or [])[_old_err_count:]
            _conn_error_type = next(
                (e.get("kind") for e in _new_errs
                 if e.get("kind") and e.get("kind") != "retry_succeeded"),
                None,
            )
            _conn_retry_count = (
                sum(e.get("retry_count", 0) for e in _new_errs) or None
            )
            async with db_factory() as db:
                async with db.begin():
                    step_repo = StepRepository(db)
                    input_summary = f"brief_len={len(state.get('brief', ''))}"
                    step = await step_repo.start(run.id, node_name, input_summary)
                    out_summary = node_log.get("detail", "") if node_log else ""
                    node_status = node_log.get("status", "ok") if node_log else "ok"
                    if node_status == "skipped":
                        await step_repo.skip(step, out_summary)
                    else:
                        await step_repo.finish(
                            step, out_summary,
                            connector_error_type=_conn_error_type,
                            connector_retry_count=_conn_retry_count,
                        )
                    log.info("  step %-28s [%s] %s",
                             node_name, node_status, out_summary[:80])

            # Merge delta into running state (sequential nodes see prior output)
            state.update(delta)  # type: ignore[typeddict-item]

    log.info("Workflow completed for run %s", run.id)
    return dict(state)


async def _handle_job(job: Job, db_factory, settings) -> None:
    """Process one RESEARCH_RUN job end-to-end."""
    payload = json.loads(job.payload_json)
    run_id: str = payload["run_id"]
    task_id: str = payload["task_id"]

    log.info("Handling job %s  run=%s  task=%s", job.id, run_id, task_id)

    # ── 1. Fetch run + task, mark run RUNNING ─────────────────────────────
    async with db_factory() as db:
        async with db.begin():
            run_repo = RunRepository(db)
            task_repo = TaskRepository(db)
            audit_repo = AuditRepository(db)

            run = await run_repo.get(run_id)
            if run is None:
                raise RuntimeError(f"Run {run_id!r} not found in DB")
            task = await task_repo.get(task_id)
            if task is None:
                raise RuntimeError(f"Task {task_id!r} not found in DB")

            brief = task.brief
            resume_from = getattr(run, "resume_from", None)
            operator_note = getattr(run, "operator_note", None)
            parent_run_id = getattr(run, "parent_run_id", None)
            # Use the version stored on the run record so all llm_calls for
            # this run receive the same prompt_version and model_name tags.
            prompt_version: str = getattr(run, "prompt_version", None) or settings.default_prompt_version
            model_name: str = getattr(run, "model_name", None) or settings.default_model_name
            await run_repo.update(
                run,
                status="RUNNING",
                current_step="ingest_brief",
                started_at=datetime.now(timezone.utc),
            )
            await audit_repo.append(
                "RUN_STARTED",
                task_id=task_id,
                run_id=run_id,
                payload={"run_id": run_id, "status": "RUNNING",
                         "resume_from": resume_from,
                         "parent_run_id": parent_run_id},
            )

    # ── 1b. Per-checkpoint pre-population from parent run ──────────────────
    # Each checkpoint reuses the artefacts that its skipped nodes would have
    # produced. Only the data needed for the specific checkpoint is loaded.
    #
    #  plan_research       : nothing extra (ingest_brief skipped, no artefact)
    #  route_tools         : plan
    #  draft_report        : plan + tool_plan + evidence_candidates
    #  synthesize_findings : plan + tool_plan + evidence_candidates + findings
    pre_plan: list[str] | None = None
    pre_tool_plan: list[dict] | None = None
    pre_evidence: list[dict] | None = None
    pre_findings: str | None = None

    if resume_from and parent_run_id:
        async with db_factory() as db:
            async with db.begin():
                parent_run = await RunRepository(db).get(parent_run_id)
                if parent_run:
                    # plan is needed for route_tools, draft_report, synthesize_findings
                    if resume_from in ("route_tools", "draft_report", "synthesize_findings"):
                        if parent_run.plan_json:
                            pre_plan = json.loads(parent_run.plan_json)
                            log.info("  Loaded %d plan items from parent %s",
                                     len(pre_plan), parent_run_id)
                    # tool_plan + evidence needed for draft_report and synthesize_findings
                    if resume_from in ("draft_report", "synthesize_findings"):
                        if parent_run.tool_plan_json:
                            pre_tool_plan = json.loads(parent_run.tool_plan_json)
                            log.info("  Loaded %d tool_plan entries from parent %s",
                                     len(pre_tool_plan), parent_run_id)
                        ev_items = await EvidenceRepository(db).list_for_run(parent_run_id)
                        pre_evidence = [
                            {
                                "source_type": ev.source_type,
                                "source_uri": ev.source_uri,
                                "title": ev.title,
                                "excerpt": ev.excerpt,
                                "score": ev.score,
                                "domain": ev.domain,
                            }
                            for ev in ev_items
                        ]
                        log.info("  Loaded %d evidence items from parent %s",
                                 len(pre_evidence), parent_run_id)
                    # findings needed only for synthesize_findings checkpoint
                    if resume_from == "synthesize_findings":
                        if parent_run.findings_json:
                            pre_findings = json.loads(parent_run.findings_json)
                            log.info("  Loaded findings (%d chars) from parent %s",
                                     len(pre_findings or ""), parent_run_id)

    # ── 2. Execute LangGraph workflow ─────────────────────────────────────
    final_state = await _execute_run(
        job, run, brief, db_factory, settings.worker_lease_seconds,
        resume_from=resume_from,
        operator_note=operator_note,
        plan=pre_plan,
        tool_plan=pre_tool_plan,
        evidence_candidates=pre_evidence,
        findings=pre_findings,
        prompt_version=prompt_version,
        model_name=model_name,
    )

    # ── 3. Persist evidence items ─────────────────────────────────────────
    evidence_candidates: list[dict] = final_state.get("evidence_candidates", [])
    if evidence_candidates:
        async with db_factory() as db:
            async with db.begin():
                ev_repo = EvidenceRepository(db)
                await ev_repo.bulk_create(run_id, evidence_candidates)
        log.info("  Persisted %d evidence items for run %s",
                 len(evidence_candidates), run_id)

    # ── 3b. Persist LLM governance records ────────────────────────────────
    llm_calls: list[dict] = final_state.get("llm_calls", [])
    if llm_calls:
        async with db_factory() as db:
            async with db.begin():
                llm_repo = LlmCallRepository(db)
                await llm_repo.bulk_create(run_id, llm_calls)
        log.info("  Persisted %d llm_call records for run %s", len(llm_calls), run_id)

    # ── 4. Persist report draft ───────────────────────────────────────────
    report_markdown: str = final_state.get("report_markdown", "")
    if report_markdown:
        async with db_factory() as db:
            async with db.begin():
                rpt_repo = ReportRepository(db)
                await rpt_repo.create(run_id, report_markdown)
        log.info("  Persisted report draft for run %s", run_id)

    # ── 5. Determine final run status (HITL check) ────────────────────────
    needs_review: bool = final_state.get("needs_review", False)
    review_reasons: list[str] = final_state.get("review_reasons", [])

    if needs_review:
        final_run_status = "NEEDS_REVIEW"
        log.info("  Run %s → NEEDS_REVIEW  reasons=%s", run_id, review_reasons)
    else:
        final_run_status = "SUCCEEDED"

    # ── 6. Finalize run + job ─────────────────────────────────────────────
    async with db_factory() as db:
        async with db.begin():
            run_repo = RunRepository(db)
            job_repo = JobRepository(db)
            task_repo = TaskRepository(db)
            audit_repo = AuditRepository(db)

            run = await run_repo.get(run_id)
            finished = datetime.now(timezone.utc)
            await run_repo.update(
                run,
                status=final_run_status,
                current_step="done",
                finished_at=finished,
                # Cache plan/tool_plan so future reruns can inherit them.
                plan_json=json.dumps(final_state.get("plan", [])),
                tool_plan_json=json.dumps(final_state.get("tool_plan", [])),
                # Cache findings so synthesize_findings resume can skip synthesis.
                findings_json=json.dumps(final_state.get("findings", "")),
                # Cache HITL reasons so the trace endpoint can surface them.
                review_reasons_json=json.dumps(review_reasons),
                # Cache tool errors from gather nodes.
                tool_errors_json=json.dumps(final_state.get("tool_errors", [])),
                # Cache which checkpoints were reused (empty for fresh runs).
                reused_checkpoints_json=json.dumps(
                    final_state.get("reused_checkpoints", [])
                ),
            )
            # Only mark the task COMPLETED when the run fully succeeds.
            # NEEDS_REVIEW → task stays IN_PROGRESS until approved.
            if final_run_status == "SUCCEEDED":
                await task_repo.update_status(task_id, "COMPLETED")

            await audit_repo.append(
                "RUN_COMPLETED",
                task_id=task_id,
                run_id=run_id,
                payload={
                    "run_id": run_id,
                    "status": final_run_status,
                    "needs_review": needs_review,
                    "review_reasons": review_reasons,
                    "connector_errors": len([
                        e for e in final_state.get("tool_errors", [])
                        if e.get("kind") and e.get("kind") != "retry_succeeded"
                    ]),
                    "connector_error_types": list({
                        e["kind"] for e in final_state.get("tool_errors", [])
                        if e.get("kind") and e.get("kind") != "retry_succeeded"
                    }),
                },
            )

            refreshed_job = await job_repo.get(job.id)
            if refreshed_job:
                await job_repo.mark_succeeded(refreshed_job)

    log.info("Job %s → %s  run=%s", job.id, final_run_status, run_id)


async def _fail_job(
    job: Job,
    run_id: str | None,
    task_id: str | None,
    error: str,
    db_factory,
    settings,
) -> None:
    """Mark a job (and its run) as FAILED, with retry support."""
    async with db_factory() as db:
        async with db.begin():
            job_repo = JobRepository(db)
            refreshed_job = await job_repo.get(job.id)
            if refreshed_job:
                await job_repo.mark_failed(refreshed_job, error, requeue=True)

            if run_id:
                run_repo = RunRepository(db)
                audit_repo = AuditRepository(db)
                run = await run_repo.get(run_id)
                if run and run.status not in ("SUCCEEDED", "CANCELLED", "NEEDS_REVIEW"):
                    await run_repo.update(
                        run,
                        status="FAILED",
                        last_error=error[:2000],
                        finished_at=datetime.now(timezone.utc),
                    )
                    await audit_repo.append(
                        "RUN_FAILED",
                        task_id=task_id,
                        run_id=run_id,
                        payload={"run_id": run_id, "error": error[:500]},
                    )
                if task_id:
                    task_repo = TaskRepository(db)
                    await task_repo.update_status(task_id, "FAILED")


async def poll_loop(settings) -> None:
    """Main worker loop — poll for jobs and execute them."""
    db_factory = get_session_factory()
    log.info(
        "Worker started  poll_interval=%ds  lease=%ds",
        settings.worker_poll_interval,
        settings.worker_lease_seconds,
    )

    while True:
        job: Job | None = None
        run_id: str | None = None
        task_id: str | None = None

        try:
            async with db_factory() as db:
                async with db.begin():
                    job = await JobRepository(db).claim_next(
                        "RESEARCH_RUN", settings.worker_lease_seconds
                    )

            if job is None:
                await asyncio.sleep(settings.worker_poll_interval)
                continue

            payload = json.loads(job.payload_json)
            run_id = payload.get("run_id")
            task_id = payload.get("task_id")

            await _handle_job(job, db_factory, settings)

        except Exception as exc:  # noqa: BLE001
            error_msg = f"{type(exc).__name__}: {exc}\n{traceback.format_exc()}"
            log.error("Job failed: %s", error_msg[:500])
            if job is not None:
                await _fail_job(job, run_id, task_id, error_msg, db_factory, settings)
            await asyncio.sleep(2)


async def main() -> None:
    settings = get_settings()
    init_engine(settings.database_url)
    await create_all_tables()
    await poll_loop(settings)


if __name__ == "__main__":
    asyncio.run(main())


