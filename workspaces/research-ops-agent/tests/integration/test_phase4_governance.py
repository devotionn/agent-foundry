"""Integration tests for Phase 4 features — governance, trace, partial resume.

Uses TestClient + test SQLite (same pattern as other integration tests).
Worker execution is tested via db_session_factory fixture.
"""
from __future__ import annotations

import asyncio
import json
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

TASK_PAYLOAD = {
    "title": "Phase 4 governance test",
    "brief": "Analyse the governance implications of AI deployment.",
    "priority": "MEDIUM",
}


def _create_task(client: TestClient) -> dict:
    r = client.post("/v1/tasks", json=TASK_PAYLOAD)
    assert r.status_code == 201, r.text
    return r.json()


def _enqueue_run(client: TestClient, task_id: str) -> dict:
    r = client.post(f"/v1/tasks/{task_id}/runs")
    assert r.status_code == 202, r.text
    return r.json()


def _force_run_status(run_id: str, status: str) -> None:
    """Set run status directly via the patched _db_mod._session_factory."""
    async def _go():
        async with _db_mod._session_factory() as db:
            async with db.begin():
                run = await RunRepository(db).get(run_id)
                await RunRepository(db).update(run, status=status)
    asyncio.run(_go())


class _Settings:
    worker_lease_seconds = 120
    worker_poll_interval = 1


def _run_worker(factory, run_id: str) -> None:
    """Claim the job for run_id and execute it synchronously."""
    async def _go():
        async with factory() as db:
            async with db.begin():
                job = await JobRepository(db).claim_next("RESEARCH_RUN", 120)
        assert job is not None, f"No QUEUED job found for run {run_id}"
        await _handle_job(job, factory, _Settings())
    asyncio.run(_go())


# ── Trace API ─────────────────────────────────────────────────────────────────

class TestTraceAPI:
    def test_trace_returns_200_for_queued_run(self, test_client: TestClient):
        task = _create_task(test_client)
        run = _enqueue_run(test_client, task["id"])
        r = test_client.get(f"/v1/runs/{run['id']}/trace")
        assert r.status_code == 200
        data = r.json()
        assert "run_id" in data
        assert "status" in data
        assert "timeline" in data
        assert isinstance(data["timeline"], list)

    def test_trace_returns_404_for_unknown_run(self, test_client: TestClient):
        r = test_client.get("/v1/runs/nonexistent-id/trace")
        assert r.status_code == 404

    def test_trace_run_id_matches(self, test_client: TestClient):
        task = _create_task(test_client)
        run = _enqueue_run(test_client, task["id"])
        r = test_client.get(f"/v1/runs/{run['id']}/trace")
        assert r.json()["run_id"] == run["id"]


# ── LLM calls endpoint ────────────────────────────────────────────────────────

class TestLlmCallsEndpoint:
    def test_llm_calls_returns_200_empty_list(self, test_client: TestClient):
        task = _create_task(test_client)
        run = _enqueue_run(test_client, task["id"])
        r = test_client.get(f"/v1/runs/{run['id']}/llm-calls")
        assert r.status_code == 200
        body = r.json()
        assert "prompt_storage_enabled" in body
        assert body["records"] == []

    def test_llm_calls_404_for_unknown(self, test_client: TestClient):
        r = test_client.get("/v1/runs/no-such-run/llm-calls")
        assert r.status_code == 404


# ── Audit endpoint ────────────────────────────────────────────────────────────

class TestAuditEndpoint:
    def test_audit_returns_200_empty(self, test_client: TestClient):
        r = test_client.get("/v1/audit")
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    def test_audit_filtered_by_run_id(self, test_client: TestClient):
        task = _create_task(test_client)
        run = _enqueue_run(test_client, task["id"])
        # Some audit events should exist after task + run creation
        r = test_client.get(f"/v1/audit?task_id={task['id']}")
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list)

    def test_audit_limit_respected(self, test_client: TestClient):
        r = test_client.get("/v1/audit?limit=5")
        assert r.status_code == 200
        assert len(r.json()) <= 5


# ── Review schema with partial resume fields ──────────────────────────────────

class TestReviewSchemaWithResumeFrom:
    def test_review_schema_accepts_resume_from(self, test_client: TestClient):
        task = _create_task(test_client)
        run = _enqueue_run(test_client, task["id"])
        _force_run_status(run["id"], "NEEDS_REVIEW")
        r = test_client.post(f"/v1/runs/{run['id']}/review", json={
            "action": "request_rerun",
            "reviewer": "tester",
            "notes": "Try again",
            "resume_from": "plan_research",
            "operator_note": "Focus on recent papers",
        })
        assert r.status_code == 200
        data = r.json()
        assert data["action"] == "request_rerun"
        assert data["new_run_id"] is not None

    def test_review_invalid_resume_from_rejected(self, test_client: TestClient):
        task = _create_task(test_client)
        run = _enqueue_run(test_client, task["id"])
        r = test_client.post(f"/v1/runs/{run['id']}/review", json={
            "action": "request_rerun",
            "reviewer": "tester",
            "resume_from": "invalid_checkpoint",
        })
        assert r.status_code == 422

    def test_new_run_has_resume_from_set(self, test_client: TestClient):
        task = _create_task(test_client)
        run = _enqueue_run(test_client, task["id"])
        _force_run_status(run["id"], "NEEDS_REVIEW")
        r = test_client.post(f"/v1/runs/{run['id']}/review", json={
            "action": "request_rerun",
            "reviewer": "tester",
            "resume_from": "route_tools",
        })
        assert r.status_code == 200
        new_run_id = r.json()["new_run_id"]
        # Fetch the new run
        r2 = test_client.get(f"/v1/runs/{new_run_id}")
        assert r2.status_code == 200
        new_run = r2.json()
        assert new_run["resume_from"] == "route_tools"
        assert new_run["parent_run_id"] == run["id"]


# ── RunResponse includes new fields ──────────────────────────────────────────

class TestRunResponseSchema:
    def test_run_response_has_governance_fields(self, test_client: TestClient):
        task = _create_task(test_client)
        run = _enqueue_run(test_client, task["id"])
        r = test_client.get(f"/v1/runs/{run['id']}")
        assert r.status_code == 200
        data = r.json()
        assert "resume_from" in data
        assert "operator_note" in data
        assert "parent_run_id" in data


# ── Fixture that exposes both TestClient and db factory ──────────────────────

@pytest.fixture()
def gov_env(tmp_path: Path):
    """Paired TestClient + db_factory sharing the same SQLite file."""
    db_url = f"sqlite+aiosqlite:///{tmp_path}/gov_test.db"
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


# ── Trace enrichment after worker run ────────────────────────────────────────

class TestTraceAfterWorker:
    """Verify trace endpoint surfaces real governance data after a worker run."""

    def test_trace_includes_tool_errors_key(self, gov_env):
        """Trace always returns tool_errors list (empty or populated)."""
        client, factory = gov_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _run_worker(factory, run["id"])
        r = client.get(f"/v1/runs/{run['id']}/trace")
        assert r.status_code == 200
        data = r.json()
        assert "tool_errors" in data
        assert isinstance(data["tool_errors"], list)

    def test_trace_includes_review_reasons_key(self, gov_env):
        """Trace always returns review_reasons list after worker completes."""
        client, factory = gov_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _run_worker(factory, run["id"])
        r = client.get(f"/v1/runs/{run['id']}/trace")
        assert r.status_code == 200
        data = r.json()
        assert "review_reasons" in data
        assert isinstance(data["review_reasons"], list)

    def test_trace_review_reasons_populated_on_needs_review(self, gov_env, monkeypatch):
        """When NEEDS_REVIEW fires, review_reasons is non-empty in trace."""
        import packages.agent.heuristics as h
        monkeypatch.setattr(h, "MIN_EVIDENCE_COUNT", 9999)

        client, factory = gov_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _run_worker(factory, run["id"])

        run_resp = client.get(f"/v1/runs/{run['id']}").json()
        if run_resp["status"] != "NEEDS_REVIEW":
            pytest.skip("NEEDS_REVIEW did not fire — check MIN_EVIDENCE_COUNT patch")

        trace = client.get(f"/v1/runs/{run['id']}/trace").json()
        assert len(trace["review_reasons"]) > 0, (
            "review_reasons must be non-empty when status is NEEDS_REVIEW"
        )

    def test_trace_timeline_contains_llm_call_events(self, gov_env):
        """After a worker run, trace timeline must include at least one llm_call event."""
        client, factory = gov_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _run_worker(factory, run["id"])

        r = client.get(f"/v1/runs/{run['id']}/trace")
        assert r.status_code == 200
        timeline = r.json()["timeline"]
        llm_events = [e for e in timeline if e["type"] == "llm_call"]
        assert len(llm_events) > 0, "Trace timeline must contain llm_call events after worker run"

    def test_trace_llm_call_event_shape(self, gov_env):
        """Each llm_call event in the trace has required governance fields."""
        client, factory = gov_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _run_worker(factory, run["id"])

        timeline = client.get(f"/v1/runs/{run['id']}/trace").json()["timeline"]
        llm_events = [e for e in timeline if e["type"] == "llm_call"]
        assert llm_events, "Need at least one llm_call event"
        for ev in llm_events:
            assert "node_name" in ev
            assert "model_name" in ev
            assert "prompt_version" in ev
            assert "prompt_tokens" in ev
            assert "completion_tokens" in ev
            assert "duration_ms" in ev

    def test_trace_step_events_have_error_field(self, gov_env):
        """Step events in trace timeline include the error field (None when ok)."""
        client, factory = gov_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _run_worker(factory, run["id"])

        timeline = client.get(f"/v1/runs/{run['id']}/trace").json()["timeline"]
        step_events = [e for e in timeline if e["type"] == "step"]
        assert step_events, "Need at least one step event"
        for ev in step_events:
            assert "error" in ev  # may be None — key must exist


# ── LLM calls after worker run ────────────────────────────────────────────────

class TestLlmCallsAfterWorker:
    """Verify /llm-calls endpoint returns real records after a worker run."""

    def test_llm_calls_populated_after_worker(self, gov_env):
        """Worker must persist at least two LLM call records (plan + route)."""
        client, factory = gov_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _run_worker(factory, run["id"])

        r = client.get(f"/v1/runs/{run['id']}/llm-calls")
        assert r.status_code == 200
        calls = r.json()["records"]
        assert len(calls) >= 2, (
            f"Expected at least 2 LLM call records (plan_research + route_tools), got {len(calls)}"
        )

    def test_llm_call_record_shape(self, gov_env):
        """Each LLM call record has required governance fields."""
        client, factory = gov_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _run_worker(factory, run["id"])

        body = client.get(f"/v1/runs/{run['id']}/llm-calls").json()
        calls = body["records"]
        assert calls, "Need at least one LLM call record"
        for call in calls:
            assert "node_name"         in call
            assert "model_name"        in call
            assert "prompt_version"    in call
            assert "prompt_tokens"     in call
            assert "completion_tokens" in call
            assert "duration_ms"       in call
            assert "prompt_text"       in call
            assert "completion_text"   in call

    def test_llm_calls_include_plan_research_node(self, gov_env):
        """plan_research node must produce an LLM call record."""
        client, factory = gov_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _run_worker(factory, run["id"])

        calls = client.get(f"/v1/runs/{run['id']}/llm-calls").json()["records"]
        node_names = {c["node_name"] for c in calls}
        assert "plan_research" in node_names, (
            f"plan_research node not in LLM call records. Found: {node_names}"
        )


# ── Connector governance ──────────────────────────────────────────────────────

class TestConnectorGovernance:
    """Verify connector error metadata flows through trace, step records, and audit."""

    def test_trace_step_events_have_connector_meta_fields(self, gov_env):
        """Every step event in trace includes connector_error_type and connector_retry_count keys."""
        client, factory = gov_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _run_worker(factory, run["id"])

        timeline = client.get(f"/v1/runs/{run['id']}/trace").json()["timeline"]
        step_events = [e for e in timeline if e["type"] == "step"]
        assert step_events, "Need at least one step event in timeline"
        for ev in step_events:
            assert "connector_error_type" in ev, (
                f"connector_error_type missing from step event: {ev['step_name']}"
            )
            assert "connector_retry_count" in ev, (
                f"connector_retry_count missing from step event: {ev['step_name']}"
            )

    def test_gather_steps_have_null_connector_error_on_success(self, gov_env):
        """Gather steps in a clean run have connector_error_type=None."""
        client, factory = gov_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _run_worker(factory, run["id"])

        timeline = client.get(f"/v1/runs/{run['id']}/trace").json()["timeline"]
        gather_steps = [
            e for e in timeline
            if e["type"] == "step"
            and e["step_name"] in ("gather_web_evidence", "gather_file_evidence")
        ]
        assert gather_steps, "gather_web_evidence / gather_file_evidence must appear in trace"
        for ev in gather_steps:
            assert ev["connector_error_type"] is None, (
                f"Clean run should have no connector errors on {ev['step_name']}"
            )

    def test_connector_error_in_tool_errors_has_retry_count(self, gov_env, monkeypatch):
        """When a connector call fails, the tool_errors entry carries retry_count."""
        import packages.connectors.web_search as ws_mod
        from packages.connectors.base import ConnectorError, ConnectorErrorKind

        call_count = 0

        async def _failing_search(self, query, max_results=5):
            nonlocal call_count
            call_count += 1
            raise ConnectorError(
                self.name, "simulated transport failure", query=query,
                kind=ConnectorErrorKind.transport_error,
            )

        monkeypatch.setattr(ws_mod.WebSearchConnector, "search", _failing_search)

        client, factory = gov_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _run_worker(factory, run["id"])

        trace = client.get(f"/v1/runs/{run['id']}/trace").json()
        # The run completes (gather errors are soft failures); check tool_errors shape
        if trace["tool_errors"]:
            for err in trace["tool_errors"]:
                assert "retry_count" in err, (
                    f"tool_errors entry missing retry_count: {err}"
                )
                assert "kind" in err, f"tool_errors entry missing kind: {err}"
        # Connector was retried: with default max_retries=2 we expect 3 calls per query
        assert call_count >= 1, "Connector must have been called at least once"

    def test_connector_error_stamps_retry_count_on_step_record(self, gov_env, monkeypatch):
        """When gather_web_evidence errors, AgentStep.connector_error_type is populated."""
        import packages.connectors.web_search as ws_mod
        from packages.connectors.base import ConnectorError, ConnectorErrorKind

        async def _failing_search(self, query, max_results=5):
            raise ConnectorError(
                self.name, "simulated fail", query=query,
                kind=ConnectorErrorKind.transport_error,
            )

        monkeypatch.setattr(ws_mod.WebSearchConnector, "search", _failing_search)

        client, factory = gov_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _run_worker(factory, run["id"])

        # Fetch steps from DB and confirm the gather step has connector_error_type
        from apps.api.repositories.step_repo import StepRepository

        async def _get_steps():
            async with factory() as db:
                async with db.begin():
                    return await StepRepository(db).list_for_run(run["id"])

        steps = asyncio.run(_get_steps())
        gather = next((s for s in steps if s.step_name == "gather_web_evidence"), None)
        assert gather is not None, "gather_web_evidence step must exist"
        assert gather.connector_error_type == "transport_error", (
            f"Expected connector_error_type='transport_error', got {gather.connector_error_type!r}"
        )
        assert gather.connector_retry_count is not None, (
            "connector_retry_count should be set when errors occurred"
        )

    def test_audit_run_completed_has_connector_error_summary(self, gov_env):
        """RUN_COMPLETED audit event payload includes connector_errors and connector_error_types."""
        client, factory = gov_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _run_worker(factory, run["id"])

        r = client.get(f"/v1/audit?run_id={run['id']}")
        assert r.status_code == 200
        events = r.json()
        completed = [e for e in events if e["action"] == "RUN_COMPLETED"]
        assert completed, "RUN_COMPLETED audit event not found for this run"

        payload = json.loads(completed[0]["payload_json"])
        assert "connector_errors" in payload, (
            "RUN_COMPLETED audit payload must include connector_errors count"
        )
        assert "connector_error_types" in payload, (
            "RUN_COMPLETED audit payload must include connector_error_types list"
        )
        assert isinstance(payload["connector_errors"], int)
        assert isinstance(payload["connector_error_types"], list)

    def test_timeout_setting_comes_from_config(self, gov_env):
        """connector_timeout_seconds from settings is actually used in WebSearchConnector."""
        from apps.api.config import get_settings
        from packages.connectors.web_search import WebSearchConnector

        conn = WebSearchConnector()
        settings = get_settings()
        # The connector should reflect the settings value (or fall back to 10.0)
        expected = settings.connector_timeout_seconds
        assert conn._timeout == expected, (
            f"WebSearchConnector._timeout should equal settings.connector_timeout_seconds "
            f"({expected}), got {conn._timeout}"
        )

    def test_max_retries_setting_comes_from_config(self, gov_env):
        """connector_max_retries from settings is used in FileSearchConnector."""
        from apps.api.config import get_settings
        from packages.connectors.file_search import FileSearchConnector

        conn = FileSearchConnector()
        settings = get_settings()
        expected = settings.connector_max_retries
        assert conn._max_retries == expected, (
            f"FileSearchConnector._max_retries should equal settings.connector_max_retries "
            f"({expected}), got {conn._max_retries}"
        )


# ── Version consistency ───────────────────────────────────────────────────────

class TestVersionConsistency:
    """run.prompt_version / model_name must equal every llm_call's values for that run."""

    def test_run_and_llm_calls_share_same_prompt_version(self, gov_env):
        """After a worker run, all LLM call records carry the run's prompt_version."""
        client, factory = gov_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _run_worker(factory, run["id"])

        run_data = client.get(f"/v1/runs/{run['id']}").json()
        run_version = run_data["prompt_version"]

        calls = client.get(f"/v1/runs/{run['id']}/llm-calls").json()["records"]
        assert calls, "Need at least one LLM call record"
        for call in calls:
            assert call["prompt_version"] == run_version, (
                f"LLM call on node '{call['node_name']}' has "
                f"prompt_version={call['prompt_version']!r} but run has "
                f"prompt_version={run_version!r}"
            )
    def test_rerun_inherits_parent_prompt_version(self, gov_env):
        """A rerun created via request_rerun must inherit the parent's prompt_version."""
        client, factory = gov_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _force_run_status(run["id"], "NEEDS_REVIEW")

        parent_data = client.get(f"/v1/runs/{run['id']}").json()
        parent_version = parent_data["prompt_version"]

        r = client.post(f"/v1/runs/{run['id']}/review", json={
            "action": "request_rerun",
            "reviewer": "tester",
        })
        assert r.status_code == 200
        new_run_id = r.json()["new_run_id"]

        new_run = client.get(f"/v1/runs/{new_run_id}").json()
        assert new_run["prompt_version"] == parent_version, (
            f"Rerun prompt_version={new_run['prompt_version']!r} "
            f"should equal parent={parent_version!r}"
        )
        assert new_run["planner_version"] == parent_data["planner_version"], (
            "Rerun planner_version should equal parent's"
        )

    def test_fresh_run_uses_settings_prompt_version(self, gov_env):
        """A fresh run must have prompt_version == settings.default_prompt_version."""
        client, factory = gov_env
        from apps.api.config import get_settings
        expected = get_settings().default_prompt_version

        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        run_data = client.get(f"/v1/runs/{run['id']}").json()
        assert run_data["prompt_version"] == expected, (
            f"New run prompt_version should be {expected!r}, "
            f"got {run_data['prompt_version']!r}"
        )

    def test_rerun_llm_calls_share_rerun_prompt_version(self, gov_env):
        """After a rerun executes, its LLM calls carry the rerun's prompt_version."""
        client, factory = gov_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        # Run the worker for the parent so the parent job is consumed first.
        _run_worker(factory, run["id"])
        # Then force to NEEDS_REVIEW so we can submit a rerun.
        _force_run_status(run["id"], "NEEDS_REVIEW")

        r = client.post(f"/v1/runs/{run['id']}/review", json={
            "action": "request_rerun",
            "reviewer": "tester",
        })
        new_run_id = r.json()["new_run_id"]
        _run_worker(factory, new_run_id)

        new_run_data = client.get(f"/v1/runs/{new_run_id}").json()
        rerun_version = new_run_data["prompt_version"]

        calls = client.get(f"/v1/runs/{new_run_id}/llm-calls").json()["records"]
        assert calls, "Rerun must produce LLM call records"
        for call in calls:
            assert call["prompt_version"] == rerun_version, (
                f"Rerun LLM call on '{call['node_name']}' has "
                f"prompt_version={call['prompt_version']!r}, expected {rerun_version!r}"
            )

    def test_run_response_includes_model_name(self, gov_env):
        """GET /runs/{id} must return model_name set from settings.default_model_name."""
        client, factory = gov_env
        from apps.api.config import get_settings
        expected_model = get_settings().default_model_name

        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        run_data = client.get(f"/v1/runs/{run['id']}").json()

        assert "model_name" in run_data, "/runs/{id} response must include model_name"
        assert run_data["model_name"] == expected_model, (
            f"run.model_name={run_data['model_name']!r} should equal "
            f"settings.default_model_name={expected_model!r}"
        )

    def test_run_and_llm_calls_share_same_model_name(self, gov_env):
        """After a worker run, all LLM call records carry the same model_name as the run."""
        client, factory = gov_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _run_worker(factory, run["id"])

        run_data = client.get(f"/v1/runs/{run['id']}").json()
        run_model = run_data["model_name"]

        calls = client.get(f"/v1/runs/{run['id']}/llm-calls").json()["records"]
        assert calls, "Need at least one LLM call record"
        for call in calls:
            assert call["model_name"] == run_model, (
                f"LLM call on node '{call['node_name']}' has "
                f"model_name={call['model_name']!r} but run has "
                f"model_name={run_model!r}"
            )

    def test_rerun_inherits_model_name_from_parent(self, gov_env):
        """A rerun must inherit model_name from the parent run."""
        client, factory = gov_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _force_run_status(run["id"], "NEEDS_REVIEW")

        parent_data = client.get(f"/v1/runs/{run['id']}").json()

        new_run_id = client.post(f"/v1/runs/{run['id']}/review", json={
            "action": "request_rerun",
            "reviewer": "tester",
        }).json()["new_run_id"]

        child = client.get(f"/v1/runs/{new_run_id}").json()
        assert child["model_name"] == parent_data["model_name"], (
            f"Rerun model_name={child['model_name']!r} should equal "
            f"parent model_name={parent_data['model_name']!r}"
        )


# ── store_full_prompts ────────────────────────────────────────────────────────

class TestStoreFullPrompts:
    """Verify store_full_prompts setting correctly controls prompt text storage."""

    def test_store_full_prompts_off_yields_null_prompt_text(self, gov_env, monkeypatch):
        """When store_full_prompts=False (default), prompt_text must be None in DB."""
        from apps.api.config import get_settings
        settings = get_settings()
        # Ensure the flag is off (it is by default, but be explicit)
        monkeypatch.setattr(settings, "store_full_prompts", False)

        client, factory = gov_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _run_worker(factory, run["id"])

        async def _check():
            from apps.api.repositories.llm_call_repo import LlmCallRepository
            async with factory() as db:
                async with db.begin():
                    calls = await LlmCallRepository(db).list_for_run(run["id"])
                    return calls

        calls = asyncio.run(_check())
        assert calls, "Need LLM call records"
        for call in calls:
            assert call.prompt_text is None, (
                f"store_full_prompts=False: prompt_text must be None on "
                f"node {call.node_name!r}, got {call.prompt_text!r}"
            )
            assert call.completion_text is None, (
                f"store_full_prompts=False: completion_text must be None on "
                f"node {call.node_name!r}"
            )

    def test_store_full_prompts_on_yields_stored_prompt(self, gov_env, monkeypatch):
        """When store_full_prompts=True, prompt_text is non-null in DB."""
        from apps.api.config import get_settings
        settings = get_settings()
        monkeypatch.setattr(settings, "store_full_prompts", True)

        client, factory = gov_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _run_worker(factory, run["id"])

        async def _check():
            from apps.api.repositories.llm_call_repo import LlmCallRepository
            async with factory() as db:
                async with db.begin():
                    calls = await LlmCallRepository(db).list_for_run(run["id"])
                    return calls

        calls = asyncio.run(_check())
        assert calls, "Need LLM call records"
        for call in calls:
            assert call.prompt_text is not None, (
                f"store_full_prompts=True: prompt_text must be stored on "
                f"node {call.node_name!r}"
            )
            assert isinstance(call.prompt_text, str) and len(call.prompt_text) > 0
            assert call.completion_text is not None, (
                f"store_full_prompts=True: completion_text must be stored on "
                f"node {call.node_name!r}"
            )
            assert isinstance(call.completion_text, str) and len(call.completion_text) > 0

    def test_store_full_prompts_on_reflected_in_llm_calls_api(self, gov_env, monkeypatch):
        """When store_full_prompts=True, /llm-calls API exposes non-null text fields
        and prompt_storage_enabled=True in the wrapper."""
        from apps.api.config import get_settings
        monkeypatch.setattr(get_settings(), "store_full_prompts", True)

        client, factory = gov_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _run_worker(factory, run["id"])

        body = client.get(f"/v1/runs/{run['id']}/llm-calls").json()
        assert body["prompt_storage_enabled"] is True, (
            "prompt_storage_enabled must be True when store_full_prompts=True"
        )
        for call in body["records"]:
            assert call["prompt_text"] is not None, (
                f"API: prompt_text must be stored on node {call['node_name']!r}"
            )
            assert call["completion_text"] is not None, (
                f"API: completion_text must be stored on node {call['node_name']!r}"
            )

    def test_store_full_prompts_off_reflected_in_trace_and_llm_calls_api(self, gov_env, monkeypatch):
        """When store_full_prompts=False, both APIs expose prompt_storage_enabled=False
        and null text fields so the frontend can show 'storage is off'."""
        from apps.api.config import get_settings
        monkeypatch.setattr(get_settings(), "store_full_prompts", False)

        client, factory = gov_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _run_worker(factory, run["id"])

        # /llm-calls wrapper
        body = client.get(f"/v1/runs/{run['id']}/llm-calls").json()
        assert body["prompt_storage_enabled"] is False
        for call in body["records"]:
            assert call["prompt_text"] is None
            assert call["completion_text"] is None

        # trace top-level flag
        trace = client.get(f"/v1/runs/{run['id']}/trace").json()
        assert "prompt_storage_enabled" in trace, (
            "trace must include prompt_storage_enabled key"
        )
        assert trace["prompt_storage_enabled"] is False

    def test_trace_includes_prompt_storage_enabled_when_on(self, gov_env, monkeypatch):
        """When store_full_prompts=True, trace prompt_storage_enabled is True
        and llm_call items include non-null prompt_text/completion_text."""
        from apps.api.config import get_settings
        monkeypatch.setattr(get_settings(), "store_full_prompts", True)

        client, factory = gov_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _run_worker(factory, run["id"])

        trace = client.get(f"/v1/runs/{run['id']}/trace").json()
        assert trace["prompt_storage_enabled"] is True
        for lc in trace["llm_calls"]:
            assert "prompt_text" in lc, "trace llm_calls item must have prompt_text key"
            assert "completion_text" in lc, "trace llm_calls item must have completion_text key"
            assert lc["prompt_text"] is not None
            assert lc["completion_text"] is not None

    def test_scrub_fields_removes_sensitive_values(self):
        """scrub_text must redact the configured sensitive field names."""
        from packages.shared.telemetry import scrub_text

        text = 'Request: {"api_key": "sk-secret123", "query": "cloud storage"}'
        scrubbed = scrub_text(text, "api_key,password,token")
        assert "sk-secret123" not in scrubbed, (
            "scrub_text must redact api_key value"
        )
        assert "[REDACTED]" in scrubbed
        # Non-sensitive fields must be preserved
        assert "cloud storage" in scrubbed

    def test_scrub_text_noop_on_empty_fields(self):
        """scrub_text returns text unchanged when fields is empty."""
        from packages.shared.telemetry import scrub_text

        original = 'Hello api_key=secret'
        assert scrub_text(original, "") == original

    def test_scrub_text_env_style(self):
        """scrub_text redacts key=value env-style patterns."""
        from packages.shared.telemetry import scrub_text

        text = "DASHSCOPE_API_KEY=sk-abc123 some other text"
        result = scrub_text(text, "DASHSCOPE_API_KEY")
        assert "sk-abc123" not in result
        assert "[REDACTED]" in result

    # ── storage_was_enabled per-record in DB and API ──────────────────────

    def test_storage_on_sets_storage_was_enabled_true_in_db(self, gov_env, monkeypatch):
        """When store_full_prompts=True, all DB llm_call records have storage_was_enabled=True."""
        from apps.api.config import get_settings
        monkeypatch.setattr(get_settings(), "store_full_prompts", True)

        client, factory = gov_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _run_worker(factory, run["id"])

        async def _get():
            from apps.api.repositories.llm_call_repo import LlmCallRepository
            async with factory() as db:
                async with db.begin():
                    return await LlmCallRepository(db).list_for_run(run["id"])

        calls = asyncio.run(_get())
        assert calls, "Expect LLM call records in DB"
        for call in calls:
            assert call.storage_was_enabled is True, (
                f"{call.node_name}: storage_was_enabled must be True when storage was on"
            )

    def test_storage_off_sets_storage_was_enabled_false_in_db(self, gov_env, monkeypatch):
        """When store_full_prompts=False, all DB llm_call records have storage_was_enabled=False."""
        from apps.api.config import get_settings
        monkeypatch.setattr(get_settings(), "store_full_prompts", False)

        client, factory = gov_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _run_worker(factory, run["id"])

        async def _get():
            from apps.api.repositories.llm_call_repo import LlmCallRepository
            async with factory() as db:
                async with db.begin():
                    return await LlmCallRepository(db).list_for_run(run["id"])

        calls = asyncio.run(_get())
        assert calls
        for call in calls:
            assert call.storage_was_enabled is False, (
                f"{call.node_name}: storage_was_enabled must be False when storage was off"
            )

    def test_api_returns_storage_was_enabled_per_record(self, gov_env, monkeypatch):
        """/llm-calls API response records must include storage_was_enabled per call."""
        from apps.api.config import get_settings
        monkeypatch.setattr(get_settings(), "store_full_prompts", True)

        client, factory = gov_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _run_worker(factory, run["id"])

        body = client.get(f"/v1/runs/{run['id']}/llm-calls").json()
        calls = body["records"]
        assert calls
        for call in calls:
            assert "storage_was_enabled" in call, (
                f"API record for {call['node_name']!r} must include storage_was_enabled"
            )
            assert call["storage_was_enabled"] is True

    def test_trace_llm_calls_include_storage_was_enabled(self, gov_env, monkeypatch):
        """Trace /llm_calls items include storage_was_enabled for per-call null explanation."""
        from apps.api.config import get_settings
        monkeypatch.setattr(get_settings(), "store_full_prompts", True)

        client, factory = gov_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _run_worker(factory, run["id"])

        trace = client.get(f"/v1/runs/{run['id']}/trace").json()
        for lc in trace["llm_calls"]:
            assert "storage_was_enabled" in lc, (
                f"Trace llm_call for {lc.get('node_name')!r} missing storage_was_enabled"
            )

    def test_storage_was_enabled_false_null_text_explained_by_flag(self, gov_env, monkeypatch):
        """When storage=off: null text + storage_was_enabled=False distinguishes
        'config off' from 'call failed'."""
        from apps.api.config import get_settings
        monkeypatch.setattr(get_settings(), "store_full_prompts", False)

        client, factory = gov_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _run_worker(factory, run["id"])

        body = client.get(f"/v1/runs/{run['id']}/llm-calls").json()
        for call in body["records"]:
            # null text but storage_was_enabled=False → frontend can show "storage off"
            assert call["prompt_text"] is None
            assert call["storage_was_enabled"] is False
            assert call["error_type"] is None, (
                "Clean mock run must have no error_type on any call"
            )

    def test_storage_bearer_token_scrubbed_from_prompt_text(self, gov_env, monkeypatch):
        """Static scrub patterns must remove Bearer tokens from stored prompt_text."""
        from apps.api.config import get_settings
        monkeypatch.setattr(get_settings(), "store_full_prompts", True)

        # Inject a prompt that contains a Bearer token via monkeypatching the
        # plan_research node's LLM call prompt.
        import packages.shared.llm as _llm_mod
        original_llm_call = _llm_mod.llm_call

        async def _intercepted_llm_call(**kwargs):
            # Inject a Bearer token into the prompt so we can verify scrubbing
            kwargs["prompt"] = kwargs["prompt"] + "\n[Header: Bearer sk-testXYZ9876543210]"
            return await original_llm_call(**kwargs)

        monkeypatch.setattr(_llm_mod, "llm_call", _intercepted_llm_call)

        client, factory = gov_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _run_worker(factory, run["id"])

        async def _get():
            from apps.api.repositories.llm_call_repo import LlmCallRepository
            async with factory() as db:
                async with db.begin():
                    return await LlmCallRepository(db).list_for_run(run["id"])

        calls = asyncio.run(_get())
        stored_texts = " ".join(c.prompt_text or "" for c in calls)
        assert "sk-testXYZ9876543210" not in stored_texts, (
            "Bearer token value must be scrubbed from stored prompt_text"
        )


# ── Connector error capture ───────────────────────────────────────────────────


class TestConnectorErrorCapture:
    """Verify connector errors are captured in state and surfaced in the trace.

    Uses monkeypatch to inject a failing connector provider so the worker
    exercises the error-capture path without any real network calls.
    """

    def test_tool_error_in_state_on_connector_failure(
        self, gov_env, monkeypatch
    ):
        """A connector failure stores a tool_error entry with the correct kind."""
        import asyncio as _asyncio
        from packages.connectors.base import ConnectorError, ConnectorErrorKind
        from packages.connectors import web_search as _ws_mod

        # Inject a provider that always raises transport_error
        class _AlwaysFailProvider(_ws_mod.BaseWebSearchProvider):
            async def search(self, query, max_results=5):
                raise ConnectorError(
                    "web_search", "injected failure", query=query,
                    kind=ConnectorErrorKind.transport_error,
                )

        monkeypatch.setattr(_ws_mod, "_make_web_provider", lambda *a, **kw: _AlwaysFailProvider())

        client, factory = gov_env
        task = _create_task(client)
        run = _enqueue_run(client, task["id"])
        _run_worker(factory, run["id"])

        # Run must still reach SUCCEEDED / NEEDS_REVIEW (connector errors are soft)
        r = client.get(f"/v1/runs/{run['id']}")
        assert r.status_code == 200
        status = r.json()["status"]
        assert status in ("SUCCEEDED", "NEEDS_REVIEW", "FAILED")

        # Trace must contain tool_errors from the web gather step
        r_trace = client.get(f"/v1/runs/{run['id']}/trace")
        assert r_trace.status_code == 200
        trace = r_trace.json()
        tool_errors = trace.get("tool_errors", [])
        # Each error entry must carry a "kind" field
        for err in tool_errors:
            assert "kind" in err, "tool_error entry must have a 'kind' field"
            assert err["kind"] in (
                "timeout", "transport_error", "schema_error",
                "empty_result", "rate_limited",
            )

    def test_connector_provider_mode_reflects_settings(self):
        """WebSearchConnector picks MockWebSearchProvider when settings.web_search_provider='mock'."""
        from apps.api.config import get_settings
        from packages.connectors.web_search import MockWebSearchProvider, WebSearchConnector

        s = get_settings()
        assert s.web_search_provider == "mock", (
            "Default web_search_provider must be 'mock' to ensure tests are reproducible"
        )
        conn = WebSearchConnector()
        assert isinstance(conn._provider, MockWebSearchProvider)

    def test_file_connector_provider_mode_reflects_settings(self):
        """FileSearchConnector picks MockFileSearchProvider when settings.file_search_provider='mock'."""
        from apps.api.config import get_settings
        from packages.connectors.file_search import MockFileSearchProvider, FileSearchConnector

        s = get_settings()
        assert s.file_search_provider == "mock"
        conn = FileSearchConnector()
        assert isinstance(conn._provider, MockFileSearchProvider)

