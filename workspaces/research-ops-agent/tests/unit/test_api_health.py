"""Unit-level smoke test: GET /healthz should return the correct envelope."""
from fastapi.testclient import TestClient


def test_healthz_ok(test_client: TestClient) -> None:
    response = test_client.get("/healthz")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "research-ops-agent"
    assert body["phase"] == "1-backend-skeleton"

