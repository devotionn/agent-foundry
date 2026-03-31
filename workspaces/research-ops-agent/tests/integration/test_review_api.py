"""RBAC auth integration tests — four scenarios per requirement.

Scenarios tested
----------------
1. auth_disabled   — all key lists empty (default); every endpoint is open.
2. missing_key     — auth enabled; request has no X-API-Key header → 401.
3. wrong_role      — auth enabled; key has valid role but too low → 403.
4. correct_role    — auth enabled; key matches required role → passes auth gate.

For each scenario the four role boundaries are verified:
  analyst   — can read tasks/runs; cannot review; cannot read audit.
  reviewer  — can read + review; cannot read audit.
  admin     — can do everything including audit.
"""
from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import apps.api.database as _db_mod
from apps.api.deps import get_db
from apps.api.main import app
from tests.conftest import _make_engine_and_factory

# ── Constants ─────────────────────────────────────────────────────────────────

_ADMIN_KEY    = "admin-test-key-abc"
_REVIEWER_KEY = "reviewer-test-key-xyz"
_ANALYST_KEY  = "analyst-test-key-def"
_UNKNOWN_KEY  = "definitely-not-a-real-key"

_TASK_PAYLOAD = {
    "title": "RBAC test task",
    "brief": "Analyse cloud storage market for RBAC verification.",
    "priority": "MEDIUM",
}


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture()
def auth_env(tmp_path: Path, monkeypatch):
    """TestClient backed by a fresh SQLite DB, with all three roles configured.

    This fixture activates auth by setting key env vars BEFORE the first
    call to get_settings(), then clears all lru caches so the new values
    are picked up immediately.
    """
    monkeypatch.setenv("ADMIN_API_KEYS",    _ADMIN_KEY)
    monkeypatch.setenv("REVIEWER_API_KEYS", _REVIEWER_KEY)
    monkeypatch.setenv("ANALYST_API_KEYS",  _ANALYST_KEY)

    # Clear all lru caches so fresh settings + key sets are loaded
    from apps.api.config import get_settings
    from apps.api.auth import _admin_keys, _analyst_keys, _reviewer_keys
    get_settings.cache_clear()
    _admin_keys.cache_clear()
    _analyst_keys.cache_clear()
    _reviewer_keys.cache_clear()

    db_url = f"sqlite+aiosqlite:///{tmp_path}/auth_test.db"
    engine, factory = _make_engine_and_factory(db_url)

    original_engine  = _db_mod._engine
    original_factory = _db_mod._session_factory
    _db_mod._engine          = engine
    _db_mod._session_factory = factory

    async def _override():
        async with factory() as s:
            async with s.begin():
                yield s

    app.dependency_overrides[get_db] = _override
    with TestClient(app) as client:
        yield client

    app.dependency_overrides.pop(get_db, None)
    _db_mod._engine          = original_engine
    _db_mod._session_factory = original_factory
    asyncio.run(engine.dispose())

    # Re-clear after teardown to avoid leakage into subsequent tests
    get_settings.cache_clear()
    _admin_keys.cache_clear()
    _analyst_keys.cache_clear()
    _reviewer_keys.cache_clear()


def _hdrs(key: str) -> dict:
    return {"X-API-Key": key}


# ── Scenario 1: auth disabled (default test_client) ───────────────────────────

class TestAuthDisabled:
    """When all key lists are empty, every endpoint is open (no header needed)."""

    def test_list_tasks_no_key_needed(self, test_client: TestClient):
        r = test_client.get("/v1/tasks")
        assert r.status_code == 200

    def test_create_task_no_key_needed(self, test_client: TestClient):
        r = test_client.post("/v1/tasks", json=_TASK_PAYLOAD)
        assert r.status_code == 201

    def test_enqueue_run_no_key_needed(self, test_client: TestClient):
        task = test_client.post("/v1/tasks", json=_TASK_PAYLOAD).json()
        r = test_client.post(f"/v1/tasks/{task['id']}/runs")
        assert r.status_code == 202

    def test_read_run_no_key_needed(self, test_client: TestClient):
        task = test_client.post("/v1/tasks", json=_TASK_PAYLOAD).json()
        run  = test_client.post(f"/v1/tasks/{task['id']}/runs").json()
        r = test_client.get(f"/v1/runs/{run['id']}")
        assert r.status_code == 200

    def test_audit_log_no_key_needed(self, test_client: TestClient):
        r = test_client.get("/v1/audit")
        assert r.status_code == 200

    def test_review_endpoint_no_key_needed(self, test_client: TestClient):
        task = test_client.post("/v1/tasks", json=_TASK_PAYLOAD).json()
        run  = test_client.post(f"/v1/tasks/{task['id']}/runs").json()
        # Run is QUEUED — submit should 409; but crucially NOT 401/403
        r = test_client.post(f"/v1/runs/{run['id']}/review", json={
            "action": "approve", "reviewer": "tester",
        })
        assert r.status_code not in (401, 403), (
            f"Auth-disabled: review endpoint blocked with {r.status_code}"
        )


# ── Scenario 2: missing key ───────────────────────────────────────────────────

class TestMissingKey:
    """Auth enabled; no X-API-Key header sent → 401 on every protected endpoint."""

    def test_list_tasks_without_key_returns_401(self, auth_env: TestClient):
        r = auth_env.get("/v1/tasks")
        assert r.status_code == 401
        assert r.json()["detail"]["error"] == "UNAUTHORIZED"

    def test_create_task_without_key_returns_401(self, auth_env: TestClient):
        r = auth_env.post("/v1/tasks", json=_TASK_PAYLOAD)
        assert r.status_code == 401

    def test_get_run_without_key_returns_401(self, auth_env: TestClient):
        r = auth_env.get("/v1/runs/some-run-id")
        assert r.status_code == 401

    def test_get_steps_without_key_returns_401(self, auth_env: TestClient):
        r = auth_env.get("/v1/runs/some-run-id/steps")
        assert r.status_code == 401

    def test_get_evidence_without_key_returns_401(self, auth_env: TestClient):
        r = auth_env.get("/v1/runs/some-run-id/evidence")
        assert r.status_code == 401

    def test_get_trace_without_key_returns_401(self, auth_env: TestClient):
        r = auth_env.get("/v1/runs/some-run-id/trace")
        assert r.status_code == 401

    def test_review_without_key_returns_401(self, auth_env: TestClient):
        r = auth_env.post("/v1/runs/some-run-id/review", json={
            "action": "approve", "reviewer": "tester",
        })
        assert r.status_code == 401

    def test_audit_without_key_returns_401(self, auth_env: TestClient):
        r = auth_env.get("/v1/audit")
        assert r.status_code == 401

    def test_unknown_key_returns_401(self, auth_env: TestClient):
        """An unrecognised key is treated as unauthenticated (still 401, not 403)."""
        r = auth_env.get("/v1/tasks", headers=_hdrs(_UNKNOWN_KEY))
        assert r.status_code == 401
        assert r.json()["detail"]["error"] == "UNAUTHORIZED"

    def test_401_response_has_www_authenticate_header(self, auth_env: TestClient):
        """401 responses must include WWW-Authenticate so clients know the scheme."""
        r = auth_env.get("/v1/tasks")
        assert r.status_code == 401
        assert "www-authenticate" in {k.lower() for k in r.headers}


# ── Scenario 3: wrong role ────────────────────────────────────────────────────

class TestWrongRole:
    """Auth enabled; key is recognised but has insufficient role → 403."""

    def test_analyst_cannot_review(self, auth_env: TestClient):
        r = auth_env.post("/v1/runs/some-run-id/review",
                          headers=_hdrs(_ANALYST_KEY),
                          json={"action": "approve", "reviewer": "analyst"})
        assert r.status_code == 403
        body = r.json()["detail"]
        assert body["error"] == "FORBIDDEN"
        assert "reviewer" in body["message"]

    def test_analyst_cannot_read_audit(self, auth_env: TestClient):
        r = auth_env.get("/v1/audit", headers=_hdrs(_ANALYST_KEY))
        assert r.status_code == 403

    def test_reviewer_cannot_read_audit(self, auth_env: TestClient):
        r = auth_env.get("/v1/audit", headers=_hdrs(_REVIEWER_KEY))
        assert r.status_code == 403
        assert r.json()["detail"]["error"] == "FORBIDDEN"

    def test_403_body_names_required_and_current_role(self, auth_env: TestClient):
        """403 detail message must state required role AND callers's current role."""
        r = auth_env.post("/v1/runs/some-run-id/review",
                          headers=_hdrs(_ANALYST_KEY),
                          json={"action": "approve", "reviewer": "analyst"})
        msg = r.json()["detail"]["message"]
        assert "reviewer" in msg, "403 message must name required role"
        assert "analyst" in msg, "403 message must name current role"


# ── Scenario 4: correct role ──────────────────────────────────────────────────

class TestCorrectRole:
    """Auth enabled; key has exactly the required role → auth gate passes."""

    # ── analyst can read tasks and runs ──────────────────────────────────────

    def test_analyst_can_list_tasks(self, auth_env: TestClient):
        r = auth_env.get("/v1/tasks", headers=_hdrs(_ANALYST_KEY))
        assert r.status_code == 200

    def test_analyst_can_create_task(self, auth_env: TestClient):
        r = auth_env.post("/v1/tasks", json=_TASK_PAYLOAD,
                          headers=_hdrs(_ANALYST_KEY))
        assert r.status_code == 201

    def test_analyst_can_enqueue_run(self, auth_env: TestClient):
        task = auth_env.post("/v1/tasks", json=_TASK_PAYLOAD,
                             headers=_hdrs(_ANALYST_KEY)).json()
        r = auth_env.post(f"/v1/tasks/{task['id']}/runs",
                          headers=_hdrs(_ANALYST_KEY))
        assert r.status_code == 202

    def test_analyst_can_read_run(self, auth_env: TestClient):
        task = auth_env.post("/v1/tasks", json=_TASK_PAYLOAD,
                             headers=_hdrs(_ANALYST_KEY)).json()
        run = auth_env.post(f"/v1/tasks/{task['id']}/runs",
                            headers=_hdrs(_ANALYST_KEY)).json()
        r = auth_env.get(f"/v1/runs/{run['id']}", headers=_hdrs(_ANALYST_KEY))
        assert r.status_code == 200

    def test_analyst_can_read_trace(self, auth_env: TestClient):
        task = auth_env.post("/v1/tasks", json=_TASK_PAYLOAD,
                             headers=_hdrs(_ANALYST_KEY)).json()
        run = auth_env.post(f"/v1/tasks/{task['id']}/runs",
                            headers=_hdrs(_ANALYST_KEY)).json()
        r = auth_env.get(f"/v1/runs/{run['id']}/trace",
                         headers=_hdrs(_ANALYST_KEY))
        assert r.status_code == 200

    # ── reviewer can review (auth gate passes even if run state gives 409) ────

    def test_reviewer_auth_passes_on_review_endpoint(self, auth_env: TestClient):
        """Reviewer key must not be blocked by auth on /review (409 is fine)."""
        task = auth_env.post("/v1/tasks", json=_TASK_PAYLOAD,
                             headers=_hdrs(_REVIEWER_KEY)).json()
        run = auth_env.post(f"/v1/tasks/{task['id']}/runs",
                            headers=_hdrs(_REVIEWER_KEY)).json()
        r = auth_env.post(f"/v1/runs/{run['id']}/review",
                          headers=_hdrs(_REVIEWER_KEY),
                          json={"action": "approve", "reviewer": "rev"})
        assert r.status_code not in (401, 403), (
            f"Reviewer key blocked on review endpoint: {r.status_code} {r.text}"
        )

    def test_reviewer_can_read_tasks(self, auth_env: TestClient):
        """Reviewer inherits analyst read access (hierarchy: reviewer > analyst)."""
        r = auth_env.get("/v1/tasks", headers=_hdrs(_REVIEWER_KEY))
        assert r.status_code == 200

    # ── admin can do everything ───────────────────────────────────────────────

    def test_admin_can_read_audit(self, auth_env: TestClient):
        r = auth_env.get("/v1/audit", headers=_hdrs(_ADMIN_KEY))
        assert r.status_code == 200

    def test_admin_can_read_tasks(self, auth_env: TestClient):
        r = auth_env.get("/v1/tasks", headers=_hdrs(_ADMIN_KEY))
        assert r.status_code == 200

    def test_admin_can_create_task(self, auth_env: TestClient):
        r = auth_env.post("/v1/tasks", json=_TASK_PAYLOAD,
                          headers=_hdrs(_ADMIN_KEY))
        assert r.status_code == 201

    def test_admin_auth_passes_on_review_endpoint(self, auth_env: TestClient):
        """Admin key must not be blocked on any endpoint (is allowed to review too)."""
        task = auth_env.post("/v1/tasks", json=_TASK_PAYLOAD,
                             headers=_hdrs(_ADMIN_KEY)).json()
        run = auth_env.post(f"/v1/tasks/{task['id']}/runs",
                            headers=_hdrs(_ADMIN_KEY)).json()
        r = auth_env.post(f"/v1/runs/{run['id']}/review",
                          headers=_hdrs(_ADMIN_KEY),
                          json={"action": "approve", "reviewer": "admin"})
        assert r.status_code not in (401, 403)


# ── Scenario 2 extra: missing key on llm-calls and report ────────────────────

class TestMissingKeyExtra:
    """Missing key on additional endpoints that were not in the initial suite."""

    def test_get_llm_calls_without_key_returns_401(self, auth_env: TestClient):
        r = auth_env.get("/v1/runs/some-run-id/llm-calls")
        assert r.status_code == 401
        assert r.json()["detail"]["error"] == "UNAUTHORIZED"

    def test_get_report_without_key_returns_401(self, auth_env: TestClient):
        r = auth_env.get("/v1/runs/some-run-id/report")
        assert r.status_code == 401
        assert r.json()["detail"]["error"] == "UNAUTHORIZED"

    def test_get_task_runs_without_key_returns_401(self, auth_env: TestClient):
        r = auth_env.get("/v1/tasks/some-task-id/runs")
        assert r.status_code == 401

    def test_get_task_detail_without_key_returns_401(self, auth_env: TestClient):
        r = auth_env.get("/v1/tasks/some-task-id")
        assert r.status_code == 401


# ── Scenario 3 extra: wrong-role boundaries for llm-calls / report ────────────

class TestWrongRoleExtra:
    """Reviewer key cannot call admin-only endpoints (403)."""

    def test_reviewer_cannot_submit_as_analyst_below_own_role(self, auth_env: TestClient):
        """reviewer CANNOT access /audit (requires admin), even though reviewer > analyst."""
        r = auth_env.get("/v1/audit", headers=_hdrs(_REVIEWER_KEY))
        assert r.status_code == 403

    def test_unknown_key_on_reviewer_endpoint_returns_401_not_403(self, auth_env: TestClient):
        """An unrecognised key → 401, not 403 (they are unauthenticated, not unauthorised)."""
        r = auth_env.post("/v1/runs/some-run-id/review",
                          headers=_hdrs(_UNKNOWN_KEY),
                          json={"action": "approve", "reviewer": "anon"})
        assert r.status_code == 401, (
            f"Unknown key should yield 401, got {r.status_code}"
        )


# ── Scenario 4 extra: correct role passes on all secondary endpoints ──────────

class TestCorrectRoleExtra:
    """Additional correct-role scenarios for endpoints added since the original suite."""

    def _make_run(self, client: TestClient, key: str) -> dict:
        task = client.post("/v1/tasks", json=_TASK_PAYLOAD,
                           headers=_hdrs(key)).json()
        run = client.post(f"/v1/tasks/{task['id']}/runs",
                          headers=_hdrs(key)).json()
        return run

    def test_analyst_can_read_llm_calls(self, auth_env: TestClient):
        """analyst key → 200 on /llm-calls (or any 2xx, not 401/403)."""
        run = self._make_run(auth_env, _ANALYST_KEY)
        r = auth_env.get(f"/v1/runs/{run['id']}/llm-calls",
                         headers=_hdrs(_ANALYST_KEY))
        assert r.status_code not in (401, 403), (
            f"Analyst blocked on llm-calls: {r.status_code}"
        )

    def test_analyst_can_read_report_endpoint(self, auth_env: TestClient):
        """analyst key → auth passes on /report (404 is fine, not 401/403)."""
        run = self._make_run(auth_env, _ANALYST_KEY)
        r = auth_env.get(f"/v1/runs/{run['id']}/report",
                         headers=_hdrs(_ANALYST_KEY))
        assert r.status_code not in (401, 403), (
            f"Analyst blocked on /report: {r.status_code}"
        )

    def test_reviewer_can_read_llm_calls(self, auth_env: TestClient):
        """reviewer key inherits analyst read access — must not be blocked on llm-calls."""
        run = self._make_run(auth_env, _REVIEWER_KEY)
        r = auth_env.get(f"/v1/runs/{run['id']}/llm-calls",
                         headers=_hdrs(_REVIEWER_KEY))
        assert r.status_code not in (401, 403), (
            f"Reviewer blocked on llm-calls: {r.status_code}"
        )

    def test_reviewer_can_read_trace(self, auth_env: TestClient):
        """reviewer key (level 2 > analyst level 1) must access /trace."""
        run = self._make_run(auth_env, _REVIEWER_KEY)
        r = auth_env.get(f"/v1/runs/{run['id']}/trace",
                         headers=_hdrs(_REVIEWER_KEY))
        assert r.status_code not in (401, 403)

    def test_admin_can_read_llm_calls(self, auth_env: TestClient):
        """admin key must pass all analyst-gated endpoints."""
        run = self._make_run(auth_env, _ADMIN_KEY)
        r = auth_env.get(f"/v1/runs/{run['id']}/llm-calls",
                         headers=_hdrs(_ADMIN_KEY))
        assert r.status_code not in (401, 403)

    def test_admin_can_read_run_steps(self, auth_env: TestClient):
        run = self._make_run(auth_env, _ADMIN_KEY)
        r = auth_env.get(f"/v1/runs/{run['id']}/steps",
                         headers=_hdrs(_ADMIN_KEY))
        assert r.status_code not in (401, 403)

    def test_admin_can_read_audit_log(self, auth_env: TestClient):
        r = auth_env.get("/v1/audit", headers=_hdrs(_ADMIN_KEY))
        assert r.status_code == 200

    def test_admin_can_list_task_runs(self, auth_env: TestClient):
        task = auth_env.post("/v1/tasks", json=_TASK_PAYLOAD,
                             headers=_hdrs(_ADMIN_KEY)).json()
        r = auth_env.get(f"/v1/tasks/{task['id']}/runs",
                         headers=_hdrs(_ADMIN_KEY))
        assert r.status_code == 200


# ── AuthDisabled extra: all new endpoints open when no keys configured ────────

class TestAuthDisabledExtra:
    """When auth is disabled, all endpoints work without a key (including new ones)."""

    def test_llm_calls_open_when_auth_disabled(self, test_client: TestClient):
        task = test_client.post("/v1/tasks", json=_TASK_PAYLOAD).json()
        run  = test_client.post(f"/v1/tasks/{task['id']}/runs").json()
        r = test_client.get(f"/v1/runs/{run['id']}/llm-calls")
        assert r.status_code not in (401, 403)

    def test_report_open_when_auth_disabled(self, test_client: TestClient):
        task = test_client.post("/v1/tasks", json=_TASK_PAYLOAD).json()
        run  = test_client.post(f"/v1/tasks/{task['id']}/runs").json()
        r = test_client.get(f"/v1/runs/{run['id']}/report")
        assert r.status_code not in (401, 403)  # 404 is fine - no report yet

    def test_health_always_open(self, test_client: TestClient):
        """The health endpoint must never require auth."""
        r = test_client.get("/healthz")
        assert r.status_code == 200
