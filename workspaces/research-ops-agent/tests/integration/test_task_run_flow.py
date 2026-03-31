"""
Integration tests — full request/response cycle via TestClient + test SQLite.

Phase 2 note: POST /v1/tasks/{id}/runs now returns 202 with status=QUEUED.
The worker drives execution separately. These tests verify the API contract;
worker execution is tested in tests/integration/test_worker_run.py.

Coverage matrix
---------------
Happy-path
  ✓ POST /v1/tasks              → 201, PENDING
  ✓ GET  /v1/tasks              → 200, list + X-Total-Count header
  ✓ GET  /v1/tasks/{id}         → 200, task detail
  ✓ POST /v1/tasks/{id}/runs    → 202, run in QUEUED state (async enqueue)
  ✓ GET  /v1/runs/{run_id}      → 200, full run detail
  ✓ GET  /v1/runs/{run_id}/steps→ 200, empty list before worker runs

Negative-path (4xx)
  ✓ POST /v1/tasks/{id}/runs  – unknown task_id → 404
  ✓ GET  /v1/tasks/{id}       – unknown task_id → 404
  ✓ GET  /v1/runs/{id}/steps  – unknown run_id  → 404
  ✓ POST /v1/tasks            – empty title      → 422
  ✓ POST /v1/tasks            – empty brief      → 422
  ✓ POST /v1/tasks            – invalid priority → 422
"""
from fastapi.testclient import TestClient

TASK_PAYLOAD = {
    "title": "Competitive landscape 2024",
    "brief": "Identify top-5 competitors and map their pricing strategies.",
    "priority": "HIGH",
    "requested_by": "alice@example.com",
}


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────


def _create_task(client: TestClient, payload: dict | None = None) -> dict:
    body = payload or TASK_PAYLOAD
    r = client.post("/v1/tasks", json=body)
    assert r.status_code == 201, r.text
    return r.json()


# ─────────────────────────────────────────────────────────────────────────────
# Happy-path tests
# ─────────────────────────────────────────────────────────────────────────────


def test_create_task_returns_201(test_client: TestClient) -> None:
    task = _create_task(test_client)
    assert task["status"] == "PENDING"
    assert task["priority"] == "HIGH"
    assert task["title"] == TASK_PAYLOAD["title"]
    assert "id" in task
    assert "created_at" in task
    assert "updated_at" in task


def test_list_tasks_returns_200_with_header(test_client: TestClient) -> None:
    _create_task(test_client)
    _create_task(test_client)

    r = test_client.get("/v1/tasks")
    assert r.status_code == 200
    body = r.json()
    assert "items" in body
    assert body["total"] >= 2
    assert "X-Total-Count" in r.headers
    assert int(r.headers["X-Total-Count"]) >= 2


def test_get_task_returns_200(test_client: TestClient) -> None:
    task = _create_task(test_client)
    task_id = task["id"]

    r = test_client.get(f"/v1/tasks/{task_id}")
    assert r.status_code == 200
    assert r.json()["id"] == task_id


def test_enqueue_run_returns_202_queued(test_client: TestClient) -> None:
    """Phase 2: POST /runs enqueues asynchronously — returns 202 with QUEUED."""
    task = _create_task(test_client)
    task_id = task["id"]

    r = test_client.post(f"/v1/tasks/{task_id}/runs")
    assert r.status_code == 202, r.text

    run = r.json()
    assert run["task_id"] == task_id
    assert run["status"] == "QUEUED"
    # started_at and finished_at are not set until the worker picks it up
    assert run["started_at"] is None
    assert run["finished_at"] is None


def test_get_run_returns_200(test_client: TestClient) -> None:
    task = _create_task(test_client)
    r_enqueue = test_client.post(f"/v1/tasks/{task['id']}/runs")
    assert r_enqueue.status_code == 202
    run_id = r_enqueue.json()["id"]

    r = test_client.get(f"/v1/runs/{run_id}")
    assert r.status_code == 200
    assert r.json()["id"] == run_id
    assert r.json()["status"] == "QUEUED"


def test_get_run_steps_empty_before_worker(test_client: TestClient) -> None:
    """Steps list is empty until the worker executes the run."""
    task = _create_task(test_client)
    run = test_client.post(f"/v1/tasks/{task['id']}/runs").json()

    r = test_client.get(f"/v1/runs/{run['id']}/steps")
    assert r.status_code == 200
    assert r.json() == []


# ─────────────────────────────────────────────────────────────────────────────
# Pagination
# ─────────────────────────────────────────────────────────────────────────────


def test_list_tasks_pagination(test_client: TestClient) -> None:
    for _ in range(3):
        _create_task(test_client)

    r = test_client.get("/v1/tasks?limit=2&offset=0")
    assert r.status_code == 200
    body = r.json()
    assert len(body["items"]) == 2
    assert body["limit"] == 2
    assert body["offset"] == 0
    assert body["total"] >= 3


# ─────────────────────────────────────────────────────────────────────────────
# Negative-path tests
# ─────────────────────────────────────────────────────────────────────────────


def test_create_run_unknown_task_returns_404(test_client: TestClient) -> None:
    r = test_client.post("/v1/tasks/nonexistent-task-id/runs")
    assert r.status_code == 404


def test_get_task_unknown_id_returns_404(test_client: TestClient) -> None:
    r = test_client.get("/v1/tasks/nonexistent-task-id")
    assert r.status_code == 404


def test_get_run_steps_unknown_run_returns_404(test_client: TestClient) -> None:
    r = test_client.get("/v1/runs/nonexistent-run-id/steps")
    assert r.status_code == 404


def test_create_task_empty_title_returns_422(test_client: TestClient) -> None:
    r = test_client.post("/v1/tasks", json={"title": "", "brief": "Some brief"})
    assert r.status_code == 422


def test_create_task_empty_brief_returns_422(test_client: TestClient) -> None:
    r = test_client.post("/v1/tasks", json={"title": "Valid title", "brief": ""})
    assert r.status_code == 422


def test_create_task_invalid_priority_returns_422(test_client: TestClient) -> None:
    r = test_client.post(
        "/v1/tasks",
        json={"title": "T", "brief": "B", "priority": "NOT_A_PRIORITY"},
    )
    assert r.status_code == 422
