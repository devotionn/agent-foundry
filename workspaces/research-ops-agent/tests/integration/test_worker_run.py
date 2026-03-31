"""
Integration tests for the worker execution pipeline.

These tests exercise the full loop:
  API enqueue → worker claim → LangGraph execution → DB persistence

They bypass the HTTP layer after enqueuing and call worker internals
directly, using a real (file-based, NullPool) SQLite database.

Coverage:
  ✓ Worker claims a QUEUED job and drives run to SUCCEEDED
  ✓ Step records are written for each LangGraph node
  ✓ Steps are readable via GET /v1/runs/{id}/steps
  ✓ Task status transitions to COMPLETED after successful run
  ✓ Worker marks run and job FAILED when the workflow raises
  ✓ Job retry_count increments on failure; job returns to QUEUED if retryable
  ✓ Partial resume execution-path tests (different resume_from → different step statuses)
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import AsyncGenerator
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

import apps.api.database as _db_mod
from apps.api.deps import get_db
from apps.api.main import app
from apps.api.models.job import Job
from apps.api.models.research_run import ResearchRun
from apps.api.repositories.job_repo import JobRepository
from apps.api.repositories.run_repo import RunRepository
from apps.api.repositories.step_repo import StepRepository
from apps.api.repositories.task_repo import TaskRepository
from apps.worker.worker import _fail_job, _handle_job
from tests.conftest import _make_engine_and_factory


# ─────────────────────────────────────────────────────────────────────────────
# Fixtures
# ─────────────────────────────────────────────────────────────────────────────


@pytest.fixture()
def worker_env(tmp_path: Path):
    """Paired TestClient + raw db_factory for the same database file."""
    db_url = f"sqlite+aiosqlite:///{tmp_path}/worker_int.db"
    engine, factory = _make_engine_and_factory(db_url)

    original_engine = _db_mod._engine
    original_factory = _db_mod._session_factory
    _db_mod._engine = engine
    _db_mod._session_factory = factory

    async def _override_get_db():
        async with factory() as session:
            async with session.begin():
                yield session

    app.dependency_overrides[get_db] = _override_get_db

    with TestClient(app) as client:
        yield client, factory

    app.dependency_overrides.pop(get_db, None)
    _db_mod._engine = original_engine
    _db_mod._session_factory = original_factory
    asyncio.run(engine.dispose())


class _FakeSettings:
    worker_lease_seconds = 120
    worker_poll_interval = 1


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────


def _enqueue_run(client: TestClient) -> tuple[str, str]:
    """Create a task and enqueue a run. Returns (task_id, run_id)."""
    task_r = client.post(
        "/v1/tasks",
        json={
            "title": "Worker test",
            "brief": "Test the worker execution pipeline for cloud storage analysis.",
            "priority": "MEDIUM",
        },
    )
    assert task_r.status_code == 201, task_r.text
    task_id = task_r.json()["id"]

    run_r = client.post(f"/v1/tasks/{task_id}/runs")
    assert run_r.status_code == 202, run_r.text
    run_id = run_r.json()["id"]
    return task_id, run_id


async def _get_job_for_run(factory, run_id: str) -> Job | None:
    async with factory() as db:
        async with db.begin():
            repo = JobRepository(db)
            return await repo.get_by_payload_field("RESEARCH_RUN", "run_id", run_id)


# ─────────────────────────────────────────────────────────────────────────────
# Worker success path
# ─────────────────────────────────────────────────────────────────────────────


def test_worker_drives_run_to_succeeded(worker_env):
    client, factory = worker_env
    task_id, run_id = _enqueue_run(client)

    # Claim the job
    job: Job | None = asyncio.run(_get_job_for_run(factory, run_id))
    assert job is not None, "No job created for run"

    # Simulate worker handling (claim + execute)
    async def _claim_and_execute():
        async with factory() as db:
            async with db.begin():
                jrepo = JobRepository(db)
                claimed = await jrepo.claim_next("RESEARCH_RUN", 120)
        assert claimed is not None
        await _handle_job(claimed, factory, _FakeSettings())

    asyncio.run(_claim_and_execute())

    # Verify run reached a terminal (non-QUEUED/non-RUNNING) state
    r = client.get(f"/v1/runs/{run_id}")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] in ("SUCCEEDED", "NEEDS_REVIEW"), (
        f"Expected SUCCEEDED or NEEDS_REVIEW, got {body['status']}"
    )
    assert body["current_step"] == "done"
    assert body["finished_at"] is not None


def test_worker_writes_step_records(worker_env):
    client, factory = worker_env
    task_id, run_id = _enqueue_run(client)

    async def _run():
        async with factory() as db:
            async with db.begin():
                claimed = await JobRepository(db).claim_next("RESEARCH_RUN", 120)
        await _handle_job(claimed, factory, _FakeSettings())

    asyncio.run(_run())

    r = client.get(f"/v1/runs/{run_id}/steps")
    assert r.status_code == 200
    steps = r.json()
    step_names = {s["step_name"] for s in steps}

    # Phase 3 has 9 nodes
    for expected in (
        "ingest_brief", "plan_research", "route_tools",
        "gather_web_evidence", "gather_file_evidence", "merge_evidence",
        "synthesize_findings", "draft_report", "apply_human_review",
    ):
        assert expected in step_names, f"Missing step record: {expected}"

    # All completed steps should be SUCCEEDED
    for step in steps:
        assert step["status"] == "SUCCEEDED", f"Step {step['step_name']} not SUCCEEDED"


def test_worker_transitions_task_to_completed(worker_env):
    client, factory = worker_env
    task_id, run_id = _enqueue_run(client)

    async def _run():
        async with factory() as db:
            async with db.begin():
                claimed = await JobRepository(db).claim_next("RESEARCH_RUN", 120)
        await _handle_job(claimed, factory, _FakeSettings())

    asyncio.run(_run())

    run_resp = client.get(f"/v1/runs/{run_id}").json()
    run_status = run_resp["status"]

    task_resp = client.get(f"/v1/tasks/{task_id}").json()
    if run_status == "SUCCEEDED":
        assert task_resp["status"] == "COMPLETED"
    elif run_status == "NEEDS_REVIEW":
        # Task stays IN_PROGRESS while awaiting review
        assert task_resp["status"] in ("IN_PROGRESS", "COMPLETED")


# ─────────────────────────────────────────────────────────────────────────────
# Worker failure path
# ─────────────────────────────────────────────────────────────────────────────


def test_worker_marks_run_failed_on_error(worker_env):
    client, factory = worker_env
    task_id, run_id = _enqueue_run(client)

    async def _run():
        async with factory() as db:
            async with db.begin():
                claimed = await JobRepository(db).claim_next("RESEARCH_RUN", 120)

        # Patch the graph to raise an error
        with patch(
            "apps.worker.worker.build_graph",
            side_effect=RuntimeError("Simulated LLM failure"),
        ):
            try:
                await _handle_job(claimed, factory, _FakeSettings())
            except RuntimeError:
                # The worker loop catches this — simulate _fail_job directly
                payload = json.loads(claimed.payload_json)
                await _fail_job(
                    claimed,
                    payload["run_id"],
                    payload["task_id"],
                    "Simulated LLM failure",
                    factory,
                    _FakeSettings(),
                )

    asyncio.run(_run())

    r = client.get(f"/v1/runs/{run_id}")
    assert r.json()["status"] == "FAILED"


def test_worker_retries_job_on_failure(worker_env):
    client, factory = worker_env
    _task_id, run_id = _enqueue_run(client)

    job = asyncio.run(_get_job_for_run(factory, run_id))
    assert job is not None

    async def _fail_once():
        async with factory() as db:
            async with db.begin():
                claimed = await JobRepository(db).claim_next("RESEARCH_RUN", 120)
        payload = json.loads(claimed.payload_json)
        await _fail_job(claimed, payload["run_id"], payload["task_id"],
                        "transient error", factory, _FakeSettings())

    asyncio.run(_fail_once())

    # Job should be back in QUEUED with retry_count == 1
    async def _check():
        async with factory() as db:
            async with db.begin():
                j = await JobRepository(db).get(job.id)
                return j.status, j.retry_count

    status, retry_count = asyncio.run(_check())
    assert status == "QUEUED", f"Expected QUEUED, got {status}"
    assert retry_count == 1


# ─────────────────────────────────────────────────────────────────────────────
# Governance data persistence
# ─────────────────────────────────────────────────────────────────────────────


def test_worker_persists_tool_errors_json(worker_env):
    """tool_errors_json must be set on the run after worker completes (empty list when no errors)."""
    client, factory = worker_env
    task_id, run_id = _enqueue_run(client)

    async def _run():
        async with factory() as db:
            async with db.begin():
                claimed = await JobRepository(db).claim_next("RESEARCH_RUN", 120)
        await _handle_job(claimed, factory, _FakeSettings())

    asyncio.run(_run())

    async def _check():
        async with factory() as db:
            async with db.begin():
                run = await RunRepository(db).get(run_id)
                return run.tool_errors_json

    raw = asyncio.run(_check())
    assert raw is not None, "tool_errors_json must be set after worker run (at minimum '[]')"
    import json
    errors = json.loads(raw)
    assert isinstance(errors, list), "tool_errors_json must parse to a list"


def test_worker_persists_llm_calls(worker_env):
    """LLM call records must be persisted after a successful worker run."""
    from apps.api.repositories.llm_call_repo import LlmCallRepository

    client, factory = worker_env
    task_id, run_id = _enqueue_run(client)

    async def _run():
        async with factory() as db:
            async with db.begin():
                claimed = await JobRepository(db).claim_next("RESEARCH_RUN", 120)
        await _handle_job(claimed, factory, _FakeSettings())

    asyncio.run(_run())

    async def _check():
        async with factory() as db:
            async with db.begin():
                return await LlmCallRepository(db).list_for_run(run_id)

    calls = asyncio.run(_check())
    assert len(calls) >= 2, (
        f"Expected >= 2 LLM call records (plan_research + route_tools), got {len(calls)}"
    )
    node_names = {c.node_name for c in calls}
    assert "plan_research" in node_names, "plan_research must produce an LLM call record"
    assert "route_tools" in node_names, "route_tools must produce an LLM call record"


# ─────────────────────────────────────────────────────────────────────────────
# Partial resume execution-path tests
#
# These tests prove that different resume_from values produce genuinely
# different execution paths — not just different metadata fields.
# Evidence: step records in the DB carry status=SKIPPED for bypassed nodes.
# ─────────────────────────────────────────────────────────────────────────────


def _run_worker_for_run(factory, run_id: str) -> None:
    """Claim and execute the pending job for *run_id*."""
    async def _go():
        async with factory() as db:
            async with db.begin():
                job = await JobRepository(db).claim_next("RESEARCH_RUN", 120)
        assert job is not None, f"No job found for run {run_id}"
        await _handle_job(job, factory, _FakeSettings())
    asyncio.run(_go())


def _get_step_statuses(factory, run_id: str) -> dict[str, str]:
    """Return {step_name: status} for all steps of *run_id*."""
    async def _go():
        async with factory() as db:
            async with db.begin():
                repo = StepRepository(db)
                steps = await repo.list_for_run(run_id)
                return {s.step_name: s.status for s in steps}
    return asyncio.run(_go())


def _get_run_db(factory, run_id: str):
    """Return the ResearchRun ORM object for *run_id*."""
    async def _go():
        async with factory() as db:
            async with db.begin():
                return await RunRepository(db).get(run_id)
    return asyncio.run(_go())


def _force_status(factory, run_id: str, status: str) -> None:
    async def _go():
        async with factory() as db:
            async with db.begin():
                run = await RunRepository(db).get(run_id)
                await RunRepository(db).update(run, status=status)
    asyncio.run(_go())


def _create_run_with_resume(client: TestClient, task_id: str,
                             resume_from: str, parent_run_id: str) -> str:
    """Submit a request_rerun review and return the new run_id."""
    r = client.post(f"/v1/runs/{parent_run_id}/review", json={
        "action": "request_rerun",
        "reviewer": "test",
        "resume_from": resume_from,
    })
    assert r.status_code == 200, r.text
    return r.json()["new_run_id"]


class TestPartialResumeExecutionPaths:
    """Verify step records differ by checkpoint — actual execution path proof."""

    GATHER_NODES = {"gather_web_evidence", "gather_file_evidence", "merge_evidence"}
    PLAN_NODES = {"ingest_brief", "plan_research"}

    def _run_parent_to_completion(self, client, factory):
        """Create a task, enqueue a run, run the worker, return (task_id, run_id)."""
        task_id, run_id = _enqueue_run(client)
        _run_worker_for_run(factory, run_id)
        return task_id, run_id

    def test_full_run_has_all_steps_succeeded(self, worker_env):
        """Baseline: a full run has every step with status SUCCEEDED."""
        client, factory = worker_env
        _, run_id = self._run_parent_to_completion(client, factory)

        statuses = _get_step_statuses(factory, run_id)
        assert len(statuses) == 9, f"Expected 9 step records, got {statuses}"
        for name, status in statuses.items():
            assert status == "SUCCEEDED", f"Step {name!r} should be SUCCEEDED"

    def test_draft_report_resume_skips_gather_nodes(self, worker_env):
        """draft_report resume: gather + merge are SKIPPED; synthesize runs SUCCEEDED."""
        client, factory = worker_env
        task_id, parent_run_id = self._run_parent_to_completion(client, factory)
        _force_status(factory, parent_run_id, "NEEDS_REVIEW")

        new_run_id = _create_run_with_resume(
            client, task_id, "draft_report", parent_run_id
        )
        _run_worker_for_run(factory, new_run_id)

        statuses = _get_step_statuses(factory, new_run_id)

        # Gather nodes must be SKIPPED
        for node in self.GATHER_NODES:
            assert statuses.get(node) == "SKIPPED", (
                f"{node} should be SKIPPED for draft_report resume, got {statuses.get(node)!r}"
            )

        # synthesize_findings must re-run (SUCCEEDED) — draft_report needs fresh findings
        assert statuses.get("synthesize_findings") == "SUCCEEDED", (
            "synthesize_findings should SUCCEED for draft_report resume "
            "(re-synthesises from pre-populated evidence)"
        )
        assert statuses.get("draft_report") == "SUCCEEDED"
        assert statuses.get("apply_human_review") == "SUCCEEDED"

    def test_synthesize_findings_resume_also_skips_synthesize(self, worker_env):
        """synthesize_findings resume: synthesize is SKIPPED in addition to gather nodes."""
        client, factory = worker_env
        task_id, parent_run_id = self._run_parent_to_completion(client, factory)
        _force_status(factory, parent_run_id, "NEEDS_REVIEW")

        new_run_id = _create_run_with_resume(
            client, task_id, "synthesize_findings", parent_run_id
        )
        _run_worker_for_run(factory, new_run_id)

        statuses = _get_step_statuses(factory, new_run_id)

        # Both gather nodes AND synthesize_findings must be SKIPPED
        for node in self.GATHER_NODES | {"synthesize_findings"}:
            assert statuses.get(node) == "SKIPPED", (
                f"{node} should be SKIPPED for synthesize_findings resume, "
                f"got {statuses.get(node)!r}"
            )

        # Only draft_report and apply_human_review should run
        assert statuses.get("draft_report") == "SUCCEEDED"
        assert statuses.get("apply_human_review") == "SUCCEEDED"

    def test_route_tools_resume_skips_plan_only(self, worker_env):
        """route_tools resume: only ingest_brief + plan_research SKIPPED; gather runs."""
        client, factory = worker_env
        task_id, parent_run_id = self._run_parent_to_completion(client, factory)
        _force_status(factory, parent_run_id, "NEEDS_REVIEW")

        new_run_id = _create_run_with_resume(
            client, task_id, "route_tools", parent_run_id
        )
        _run_worker_for_run(factory, new_run_id)

        statuses = _get_step_statuses(factory, new_run_id)

        # Plan nodes skipped
        for node in self.PLAN_NODES:
            assert statuses.get(node) == "SKIPPED", (
                f"{node} should be SKIPPED for route_tools resume"
            )

        # Gather nodes must still RUN (not skipped)
        for node in self.GATHER_NODES:
            assert statuses.get(node) == "SUCCEEDED", (
                f"{node} should be SUCCEEDED for route_tools resume, "
                f"got {statuses.get(node)!r}"
            )

    def test_draft_report_resume_never_re_fetches_evidence(self, worker_env):
        """Parent evidence count equals new run evidence count after draft_report resume.

        Since gather nodes are skipped, the new run reuses parent evidence items.
        """
        from apps.api.repositories.evidence_repo import EvidenceRepository

        client, factory = worker_env
        task_id, parent_run_id = self._run_parent_to_completion(client, factory)

        async def _ev_count(run_id):
            async with factory() as db:
                async with db.begin():
                    items = await EvidenceRepository(db).list_for_run(run_id)
                    return len(items)

        parent_ev_count = asyncio.run(_ev_count(parent_run_id))
        _force_status(factory, parent_run_id, "NEEDS_REVIEW")

        new_run_id = _create_run_with_resume(
            client, task_id, "draft_report", parent_run_id
        )
        _run_worker_for_run(factory, new_run_id)

        new_ev_count = asyncio.run(_ev_count(new_run_id))
        assert new_ev_count == parent_ev_count, (
            f"draft_report resume should reuse parent evidence "
            f"({parent_ev_count} items), but new run has {new_ev_count}"
        )

    def test_reused_checkpoints_saved_to_db_after_resume(self, worker_env):
        """reused_checkpoints_json is populated after a partial resume run."""
        client, factory = worker_env
        task_id, parent_run_id = self._run_parent_to_completion(client, factory)
        _force_status(factory, parent_run_id, "NEEDS_REVIEW")

        new_run_id = _create_run_with_resume(
            client, task_id, "draft_report", parent_run_id
        )
        _run_worker_for_run(factory, new_run_id)

        run_db = _get_run_db(factory, new_run_id)
        assert run_db.reused_checkpoints_json is not None
        reused = json.loads(run_db.reused_checkpoints_json)
        assert isinstance(reused, list)
        assert len(reused) > 0, "reused_checkpoints should be non-empty after draft_report resume"
        # All gather nodes should be in the reused list
        for node in self.GATHER_NODES:
            assert node in reused, f"{node} should appear in reused_checkpoints"

    def test_reused_checkpoints_empty_for_full_run(self, worker_env):
        """Fresh runs have an empty reused_checkpoints_json list."""
        client, factory = worker_env
        _, run_id = self._run_parent_to_completion(client, factory)

        run_db = _get_run_db(factory, run_id)
        assert run_db.reused_checkpoints_json is not None
        reused = json.loads(run_db.reused_checkpoints_json)
        assert reused == [], f"Full run should have empty reused_checkpoints, got {reused}"

    def test_trace_exposes_reused_checkpoints(self, worker_env):
        """GET /v1/runs/{id}/trace returns reused_checkpoints after a resume."""
        client, factory = worker_env
        task_id, parent_run_id = self._run_parent_to_completion(client, factory)
        _force_status(factory, parent_run_id, "NEEDS_REVIEW")

        new_run_id = _create_run_with_resume(
            client, task_id, "draft_report", parent_run_id
        )
        _run_worker_for_run(factory, new_run_id)

        r = client.get(f"/v1/runs/{new_run_id}/trace")
        assert r.status_code == 200
        trace = r.json()
        assert "reused_checkpoints" in trace
        assert isinstance(trace["reused_checkpoints"], list)
        assert len(trace["reused_checkpoints"]) > 0

    def test_synthesize_findings_resume_inherits_findings_from_parent(self, worker_env):
        """synthesize_findings resume: parent findings_json is loaded into new run."""
        client, factory = worker_env
        task_id, parent_run_id = self._run_parent_to_completion(client, factory)

        # Verify parent has findings cached
        parent_db = _get_run_db(factory, parent_run_id)
        assert parent_db.findings_json is not None
        parent_findings = json.loads(parent_db.findings_json)
        assert parent_findings, "Parent run should have non-empty findings after completion"

        _force_status(factory, parent_run_id, "NEEDS_REVIEW")
        new_run_id = _create_run_with_resume(
            client, task_id, "synthesize_findings", parent_run_id
        )
        _run_worker_for_run(factory, new_run_id)

        # New run should have a report (draft_report ran successfully)
        r_report = client.get(f"/v1/runs/{new_run_id}/report")
        assert r_report.status_code == 200, "New run should have a report draft"
        assert r_report.json()["content_markdown"], "Report should be non-empty"

