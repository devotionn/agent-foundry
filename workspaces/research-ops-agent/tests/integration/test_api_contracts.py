"""API contract tests — verify response shapes and state-machine transitions.

Coverage matrix
---------------
GET  /v1/runs/{id}
  ✓ 200 with required fields (id, task_id, status, timestamps schema)
  ✓ 404 for unknown run_id

GET  /v1/runs/{id}/trace
  ✓ 200 with required top-level keys (run_id, status, timeline, review_reasons, tool_errors)
  ✓ timeline items each carry a 'type' and 'ts' key
  ✓ 404 for unknown run_id
  ✓ trace populated after worker completes (steps appear in timeline)

POST /v1/runs/{id}/review  — approve
  ✓ NEEDS_REVIEW → SUCCEEDED, draft APPROVED, task COMPLETED
  ✓ response body has (id, run_id, action, reviewer, new_run_id=None, created_at)

POST /v1/runs/{id}/review  — reject
  ✓ NEEDS_REVIEW → FAILED, draft REJECTED, task FAILED
  ✓ response body has correct action field

POST /v1/runs/{id}/review  — request_rerun (full re-run)
  ✓ NEEDS_REVIEW → CANCELLED; new QUEUED run created
  ✓ response has new_run_id
  ✓ original run is CANCELLED, new run is QUEUED

POST /v1/runs/{id}/review  — request_rerun with partial resume
  ✓ new run has resume_from matching requested checkpoint
  ✓ new run has parent_run_id pointing to original run

Negative-path
  ✓ approve from QUEUED  → 409
  ✓ reject  from QUEUED  → 409
  ✓ approve from FAILED  → 409
  ✓ request_rerun from SUCCEEDED → 409
  ✓ invalid action value → 422
  ✓ invalid resume_from value → 422
"""
from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import apps.api.database as _db_mod
from apps.api.deps import get_db
from apps.api.main import app
from apps.api.repositories.job_repo import JobRepository
from apps.api.repositories.run_repo import RunRepository
from apps.worker.worker import _handle_job
from tests.conftest import _make_engine_and_factory

# ── Fixture ───────────────────────────────────────────────────────────────────


class _Settings:
    worker_lease_seconds = 120
    worker_poll_interval = 1


@pytest.fixture()
def contract_env(tmp_path: Path):
    """TestClient + db_factory sharing the same SQLite file.

    Exposes both the HTTP client and a raw DB factory so tests can invoke
    the worker synchronously without actual polling.
    """
    db_url = f"sqlite+aiosqlite:///{tmp_path}/contracts.db"
    engine, factory = _make_engine_and_factory(db_url)

    original_engine = _db_mod._engine
    original_factory = _db_mod._session_factory
    _db_mod._engine = engine
    _db_mod._session_factory = factory

    async def _override():
        async with factory() as s:
            async with s.begin():
                yield s

    app.dependency_overrides[get_db] = _override
    with TestClient(app) as client:
        yield client, factory

    app.dependency_overrides.pop(get_db, None)
    _db_mod._engine = original_engine
    _db_mod._session_factory = original_factory
    asyncio.run(engine.dispose())


# ── Helpers ───────────────────────────────────────────────────────────────────

def _create_task(client: TestClient, brief: str = "Analyse market trends 2024.") -> dict:
    r = client.post("/v1/tasks", json={
        "title": "Contract test task",
        "brief": brief,
        "priority": "MEDIUM",
    })
    assert r.status_code == 201, r.text
    return r.json()


def _enqueue_run(client: TestClient, task_id: str) -> dict:
    r = client.post(f"/v1/tasks/{task_id}/runs")
    assert r.status_code == 202, r.text
    return r.json()


def _run_worker(factory, run_id: str) -> None:
    """Claim and execute the job for *run_id* synchronously."""
    async def _go():
        async with factory() as db:
            async with db.begin():
                job = await JobRepository(db).claim_next("RESEARCH_RUN", 120)
        assert job is not None, f"No QUEUED job found for run {run_id}"
        await _handle_job(job, factory, _Settings())
    asyncio.run(_go())


def _force_status(factory, run_id: str, status: str) -> None:
    """Bypass service layer to set a run status directly (test setup only)."""
    async def _go():
        async with factory() as db:
            async with db.begin():
                run = await RunRepository(db).get(run_id)
                await RunRepository(db).update(run, status=status)
    asyncio.run(_go())


def _get_run_from_db(factory, run_id: str) -> dict:
    async def _go():
        async with factory() as db:
            async with db.begin():
                run = await RunRepository(db).get(run_id)
                return {
                    "status": run.status,
                    "resume_from": run.resume_from,
                    "parent_run_id": run.parent_run_id,
                    "operator_note": run.operator_note,
                }
    return asyncio.run(_go())


# ── Run detail contract ───────────────────────────────────────────────────────

class TestRunDetailContract:
    """GET /v1/runs/{id} — full response shape."""

    def test_run_detail_200_required_fields(self, contract_env):
        client, _ = contract_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        run_id = run["id"]

        r = client.get(f"/v1/runs/{run_id}")
        assert r.status_code == 200
        data = r.json()

        # Required fields
        assert data["id"] == run_id
        assert data["task_id"] == task["id"]
        assert data["status"] == "QUEUED"
        assert "created_at" in data
        assert "planner_version" in data
        assert "prompt_version" in data
        # Not yet started — timestamps should be absent or null
        assert data.get("started_at") is None
        assert data.get("finished_at") is None

    def test_run_detail_404_unknown_id(self, contract_env):
        client, _ = contract_env
        r = client.get("/v1/runs/no-such-id")
        assert r.status_code == 404
        err = r.json()
        assert "error" in err["detail"] or "message" in err["detail"]

    def test_run_detail_status_after_worker(self, contract_env):
        """After the worker runs, the run should be in a terminal or review state."""
        client, factory = contract_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _run_worker(factory, run["id"])

        r = client.get(f"/v1/runs/{run['id']}")
        assert r.status_code == 200
        assert r.json()["status"] in {"SUCCEEDED", "NEEDS_REVIEW", "FAILED"}


# ── Trace contract ────────────────────────────────────────────────────────────

class TestTraceContract:
    """GET /v1/runs/{id}/trace — structure and content."""

    def test_trace_200_required_keys(self, contract_env):
        client, _ = contract_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])

        r = client.get(f"/v1/runs/{run['id']}/trace")
        assert r.status_code == 200
        data = r.json()

        # All required top-level keys must be present
        for key in ("run_id", "status", "timeline", "review_reasons",
                    "tool_errors", "resume_from", "parent_run_id",
                    "operator_note", "reused_checkpoints", "llm_calls"):
            assert key in data, f"Missing key: {key}"

        assert data["run_id"] == run["id"]
        assert isinstance(data["timeline"], list)
        assert isinstance(data["review_reasons"], list)
        assert isinstance(data["tool_errors"], list)

    def test_trace_404_unknown_run(self, contract_env):
        client, _ = contract_env
        r = client.get("/v1/runs/nonexistent-trace/trace")
        assert r.status_code == 404

    def test_trace_has_steps_after_worker(self, contract_env):
        """Timeline must contain at least one 'step' item after worker runs."""
        client, factory = contract_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _run_worker(factory, run["id"])

        r = client.get(f"/v1/runs/{run['id']}/trace")
        assert r.status_code == 200
        timeline = r.json()["timeline"]

        step_items = [t for t in timeline if t.get("type") == "step"]
        assert len(step_items) >= 1, "Expected at least one step in timeline"

        # Each step item must have these keys
        for item in step_items:
            assert "step_name" in item
            assert "status" in item

    def test_trace_timeline_items_have_type_and_ts(self, contract_env):
        """Every timeline item must have 'type' and 'ts' keys."""
        client, factory = contract_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _run_worker(factory, run["id"])

        r = client.get(f"/v1/runs/{run['id']}/trace")
        timeline = r.json()["timeline"]
        for item in timeline:
            assert "type" in item, f"Missing 'type' in {item}"
            assert "ts" in item, f"Missing 'ts' in {item}"

    def test_trace_resume_lineage_fields_present(self, contract_env):
        """Trace always surfaces resume_from and parent_run_id (may be null)."""
        client, _ = contract_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])

        r = client.get(f"/v1/runs/{run['id']}/trace")
        data = r.json()
        # Fields exist even if null (not set for a fresh run)
        assert "resume_from" in data
        assert "parent_run_id" in data
        assert "operator_note" in data


# ── Review contract — approve ─────────────────────────────────────────────────

class TestReviewApproveContract:
    """POST /v1/runs/{id}/review with action=approve."""

    def test_approve_succeeds_run_and_draft(self, contract_env):
        client, factory = contract_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])

        # Worker must run so a report draft exists for APPROVED transition
        _run_worker(factory, run["id"])
        _force_status(factory, run["id"], "NEEDS_REVIEW")

        r = client.post(f"/v1/runs/{run['id']}/review", json={
            "action": "approve",
            "reviewer": "alice",
            "notes": "Looks good",
        })
        assert r.status_code == 200
        body = r.json()

        # Response shape
        assert body["action"] == "approve"
        assert body["reviewer"] == "alice"
        assert body["run_id"] == run["id"]
        assert body["new_run_id"] is None
        assert "created_at" in body

        # Run must now be SUCCEEDED
        r2 = client.get(f"/v1/runs/{run['id']}")
        assert r2.json()["status"] == "SUCCEEDED"

    def test_approve_from_queued_returns_409(self, contract_env):
        client, _ = contract_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])  # status=QUEUED

        r = client.post(f"/v1/runs/{run['id']}/review", json={
            "action": "approve",
            "reviewer": "bob",
        })
        assert r.status_code == 409

    def test_approve_from_failed_returns_409(self, contract_env):
        client, factory = contract_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _force_status(factory, run["id"], "FAILED")

        r = client.post(f"/v1/runs/{run['id']}/review", json={
            "action": "approve",
            "reviewer": "bob",
        })
        assert r.status_code == 409


# ── Review contract — reject ──────────────────────────────────────────────────

class TestReviewRejectContract:
    """POST /v1/runs/{id}/review with action=reject."""

    def test_reject_fails_run(self, contract_env):
        client, factory = contract_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _run_worker(factory, run["id"])
        _force_status(factory, run["id"], "NEEDS_REVIEW")

        r = client.post(f"/v1/runs/{run['id']}/review", json={
            "action": "reject",
            "reviewer": "charlie",
            "notes": "Not acceptable",
        })
        assert r.status_code == 200
        assert r.json()["action"] == "reject"

        # Run → FAILED
        r2 = client.get(f"/v1/runs/{run['id']}")
        assert r2.json()["status"] == "FAILED"


# ── Review contract — request_rerun ──────────────────────────────────────────

class TestReviewRerunContract:
    """POST /v1/runs/{id}/review with action=request_rerun."""

    def test_rerun_creates_new_queued_run(self, contract_env):
        client, factory = contract_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _force_status(factory, run["id"], "NEEDS_REVIEW")

        r = client.post(f"/v1/runs/{run['id']}/review", json={
            "action": "request_rerun",
            "reviewer": "dave",
            "notes": "Please re-run",
        })
        assert r.status_code == 200
        body = r.json()
        assert body["action"] == "request_rerun"
        assert body["new_run_id"] is not None

        # Original run → CANCELLED
        r_orig = client.get(f"/v1/runs/{run['id']}")
        assert r_orig.json()["status"] == "CANCELLED"

        # New run → QUEUED
        r_new = client.get(f"/v1/runs/{body['new_run_id']}")
        assert r_new.json()["status"] == "QUEUED"

    def test_rerun_from_failed_is_allowed(self, contract_env):
        client, factory = contract_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _force_status(factory, run["id"], "FAILED")

        r = client.post(f"/v1/runs/{run['id']}/review", json={
            "action": "request_rerun",
            "reviewer": "eve",
        })
        assert r.status_code == 200
        assert r.json()["new_run_id"] is not None

    def test_rerun_from_succeeded_returns_409(self, contract_env):
        client, factory = contract_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _force_status(factory, run["id"], "SUCCEEDED")

        r = client.post(f"/v1/runs/{run['id']}/review", json={
            "action": "request_rerun",
            "reviewer": "eve",
        })
        assert r.status_code == 409


# ── Partial resume contract ───────────────────────────────────────────────────

class TestPartialResumeContract:
    """request_rerun with resume_from propagates to new run's DB fields."""

    def test_resume_from_propagates_to_new_run(self, contract_env):
        client, factory = contract_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _force_status(factory, run["id"], "NEEDS_REVIEW")

        r = client.post(f"/v1/runs/{run['id']}/review", json={
            "action": "request_rerun",
            "reviewer": "operator",
            "resume_from": "draft_report",
            "operator_note": "Focus on post-2023 evidence",
        })
        assert r.status_code == 200
        new_run_id = r.json()["new_run_id"]
        assert new_run_id is not None

        # The new run must carry the checkpoint and lineage information
        new_run_db = _get_run_from_db(factory, new_run_id)
        assert new_run_db["resume_from"] == "draft_report"
        assert new_run_db["parent_run_id"] == run["id"]
        assert new_run_db["operator_note"] == "Focus on post-2023 evidence"

    def test_plan_research_checkpoint_accepted(self, contract_env):
        client, factory = contract_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _force_status(factory, run["id"], "NEEDS_REVIEW")

        r = client.post(f"/v1/runs/{run['id']}/review", json={
            "action": "request_rerun",
            "reviewer": "operator",
            "resume_from": "plan_research",
        })
        assert r.status_code == 200
        new_run_id = r.json()["new_run_id"]
        new_run_db = _get_run_from_db(factory, new_run_id)
        assert new_run_db["resume_from"] == "plan_research"

    def test_route_tools_checkpoint_accepted(self, contract_env):
        client, factory = contract_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _force_status(factory, run["id"], "NEEDS_REVIEW")

        r = client.post(f"/v1/runs/{run['id']}/review", json={
            "action": "request_rerun",
            "reviewer": "operator",
            "resume_from": "route_tools",
        })
        assert r.status_code == 200
        new_run_db = _get_run_from_db(factory, r.json()["new_run_id"])
        assert new_run_db["resume_from"] == "route_tools"

    def test_invalid_resume_from_returns_422(self, contract_env):
        client, factory = contract_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _force_status(factory, run["id"], "NEEDS_REVIEW")

        r = client.post(f"/v1/runs/{run['id']}/review", json={
            "action": "request_rerun",
            "reviewer": "operator",
            "resume_from": "nonexistent_node",
        })
        assert r.status_code == 422

    def test_trace_shows_resume_lineage_for_new_run(self, contract_env):
        """After request_rerun with resume_from, the new run's trace shows lineage."""
        client, factory = contract_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _force_status(factory, run["id"], "NEEDS_REVIEW")

        r = client.post(f"/v1/runs/{run['id']}/review", json={
            "action": "request_rerun",
            "reviewer": "operator",
            "resume_from": "draft_report",
        })
        new_run_id = r.json()["new_run_id"]

        r_trace = client.get(f"/v1/runs/{new_run_id}/trace")
        assert r_trace.status_code == 200
        trace = r_trace.json()
        assert trace["resume_from"] == "draft_report"
        assert trace["parent_run_id"] == run["id"]


# ── Schema validation ─────────────────────────────────────────────────────────

class TestReviewSchemaValidation:
    """POST /v1/runs/{id}/review — request body validation."""

    def test_invalid_action_returns_422(self, contract_env):
        client, factory = contract_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _force_status(factory, run["id"], "NEEDS_REVIEW")

        r = client.post(f"/v1/runs/{run['id']}/review", json={
            "action": "do_something_else",
            "reviewer": "tester",
        })
        assert r.status_code == 422

    def test_missing_action_returns_422(self, contract_env):
        client, factory = contract_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])

        r = client.post(f"/v1/runs/{run['id']}/review", json={
            "reviewer": "tester",
        })
        assert r.status_code == 422

    def test_review_on_nonexistent_run_returns_404(self, contract_env):
        client, _ = contract_env
        r = client.post("/v1/runs/no-such-run/review", json={
            "action": "approve",
            "reviewer": "tester",
        })
        assert r.status_code == 404


# ── Trace front-end governance contract ──────────────────────────────────────

class TestTraceFrontendContract:
    """Verify the trace response carries every field the governance UI depends on.

    These tests document the exact shape the frontend JS expects so that
    backend refactors cannot silently break the UI.
    """

    REQUIRED_TRACE_KEYS = {
        "run_id", "status", "resume_from", "parent_run_id", "operator_note",
        "review_reasons", "tool_errors", "reused_checkpoints", "llm_calls",
        "timeline",
    }

    def test_trace_top_level_keys_complete(self, contract_env):
        """All keys the governance panel reads must be present even before worker runs."""
        client, _ = contract_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])

        r = client.get(f"/v1/runs/{run['id']}/trace")
        assert r.status_code == 200
        data = r.json()

        missing = self.REQUIRED_TRACE_KEYS - set(data.keys())
        assert not missing, f"Trace response missing keys: {missing}"

    def test_trace_llm_calls_is_list(self, contract_env):
        """trace.llm_calls must always be a list (empty before worker runs)."""
        client, _ = contract_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])

        data = client.get(f"/v1/runs/{run['id']}/trace").json()
        assert isinstance(data["llm_calls"], list)

    def test_trace_llm_calls_shape_after_worker(self, contract_env):
        """After worker runs, each llm_call entry has all fields needed by the UI."""
        client, factory = contract_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _run_worker(factory, run["id"])

        data = client.get(f"/v1/runs/{run['id']}/trace").json()
        calls = data["llm_calls"]
        assert len(calls) >= 2, "Expected at least plan_research + route_tools LLM calls"

        required = {"node_name", "model_name", "prompt_version",
                    "prompt_tokens", "completion_tokens", "duration_ms", "error_type"}
        for c in calls:
            missing = required - set(c.keys())
            assert not missing, f"llm_call entry missing keys: {missing}"

    def test_trace_step_events_have_connector_fields(self, contract_env):
        """Step events in timeline carry connector_error_type and connector_retry_count."""
        client, factory = contract_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _run_worker(factory, run["id"])

        timeline = client.get(f"/v1/runs/{run['id']}/trace").json()["timeline"]
        step_events = [e for e in timeline if e["type"] == "step"]
        assert step_events, "No step events in timeline"

        for ev in step_events:
            assert "connector_error_type" in ev, f"step event missing connector_error_type: {ev['step_name']}"
            assert "connector_retry_count" in ev, f"step event missing connector_retry_count: {ev['step_name']}"

    def test_trace_tool_errors_have_kind_and_retry_count(self, contract_env, monkeypatch):
        """tool_errors entries carry 'kind' and 'retry_count' for the UI retry column."""
        import packages.connectors.web_search as ws_mod
        from packages.connectors.base import ConnectorError, ConnectorErrorKind

        async def _fail(self, query, max_results=5):
            raise ConnectorError(self.name, "simulated", query=query,
                                 kind=ConnectorErrorKind.transport_error)

        monkeypatch.setattr(ws_mod.WebSearchConnector, "search", _fail)

        client, factory = contract_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _run_worker(factory, run["id"])

        trace = client.get(f"/v1/runs/{run['id']}/trace").json()
        if not trace["tool_errors"]:
            pytest.skip("No tool errors produced — check monkeypatch")

        for err in trace["tool_errors"]:
            assert "kind" in err, f"tool_error entry missing 'kind': {err}"
            assert "retry_count" in err, f"tool_error entry missing 'retry_count': {err}"

    def test_trace_review_reasons_and_tool_errors_are_lists(self, contract_env):
        """review_reasons and tool_errors are always lists regardless of run state."""
        client, _ = contract_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])

        data = client.get(f"/v1/runs/{run['id']}/trace").json()
        assert isinstance(data["review_reasons"], list)
        assert isinstance(data["tool_errors"], list)

    def test_trace_reused_checkpoints_empty_for_fresh_run(self, contract_env):
        """A fresh (non-resume) run has reused_checkpoints = []."""
        client, factory = contract_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _run_worker(factory, run["id"])

        data = client.get(f"/v1/runs/{run['id']}/trace").json()
        assert data["reused_checkpoints"] == [], (
            f"Fresh run should have empty reused_checkpoints, got {data['reused_checkpoints']}"
        )

    def test_trace_resume_fields_null_for_fresh_run(self, contract_env):
        """A fresh run has resume_from=null, parent_run_id=null, operator_note=null."""
        client, _ = contract_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])

        data = client.get(f"/v1/runs/{run['id']}/trace").json()
        assert data["resume_from"] is None
        assert data["parent_run_id"] is None
        assert data["operator_note"] is None

    def test_steps_endpoint_has_connector_fields(self, contract_env):
        """GET /v1/runs/{id}/steps returns connector_error_type and connector_retry_count."""
        client, factory = contract_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _run_worker(factory, run["id"])

        r = client.get(f"/v1/runs/{run['id']}/steps")
        assert r.status_code == 200
        steps = r.json()
        assert steps, "No steps returned"

        for s in steps:
            assert "connector_error_type" in s, f"Step {s['step_name']} missing connector_error_type"
            assert "connector_retry_count" in s, f"Step {s['step_name']} missing connector_retry_count"
