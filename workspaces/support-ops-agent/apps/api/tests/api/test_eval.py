"""API tests for /eval/summary and /admin/settings."""
import pytest
import pytest_asyncio


@pytest.mark.asyncio
async def test_eval_summary_requires_auth(client):
    resp = await client.get("/api/v1/eval/summary")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_eval_summary_operator_forbidden(client, operator_headers):
    resp = await client.get("/api/v1/eval/summary", headers=operator_headers)
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_eval_summary_manager_allowed(client, manager_headers):
    resp = await client.get("/api/v1/eval/summary", headers=manager_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert "total" in data
    assert "hitl_rate" in data
    assert data["total"] == 0   # no runs yet


@pytest.mark.asyncio
async def test_eval_summary_includes_governance_fields(client, manager_headers):
    """Response must include all governance fields defined in EvalMetrics schema."""
    resp = await client.get("/api/v1/eval/summary", headers=manager_headers)
    assert resp.status_code == 200
    data = resp.json()

    # Core quality
    for field in ("total", "hitl_rate", "avg_confidence", "avg_chunks_retrieved", "rewrite_rate"):
        assert field in data, f"Missing field: {field}"

    # Distribution breakdowns
    for field in (
        "category_distribution",
        "retrieval_quality_distribution",
        "first_hit_quality_distribution",
        "draft_type_distribution",
        "hitl_reason_distribution",
        "operator_action_distribution",
    ):
        assert field in data, f"Missing field: {field}"
        assert isinstance(data[field], dict), f"{field} should be a dict"

    # Governance
    for field in (
        "prompt_version_distribution",
        "model_distribution",
        "avg_total_duration_ms",
        "avg_llm_call_count",
        "schema_error_rate",
    ):
        assert field in data, f"Missing governance field: {field}"


@pytest.mark.asyncio
async def test_eval_summary_governance_fields_with_data(client, manager_headers, db_session):
    """With actual EvalResult rows, governance aggregates must be correct."""
    from models.eval_result import EvalResult

    er1 = EvalResult(
        run_id="run-gov-001",
        ticket_id="t-001",
        hitl_triggered=True,
        predicted_category="billing",
        retrieval_quality="good",
        first_hit_quality="good",
        draft_type="llm",
        prompt_version="v1.2",
        model_name="qwen-plus",
        total_duration_ms=1200,
        llm_call_count=3,
        schema_error_count=0,
        rewrite_attempted=False,
        rewrite_count=0,
        chunks_retrieved=3,
        classify_confidence=0.9,
    )
    er2 = EvalResult(
        run_id="run-gov-002",
        ticket_id="t-002",
        hitl_triggered=False,
        predicted_category="technical",
        retrieval_quality="poor",
        first_hit_quality="empty",
        draft_type="template",
        prompt_version="v1.3",
        model_name="qwen-plus",
        total_duration_ms=2400,
        llm_call_count=5,
        schema_error_count=1,
        rewrite_attempted=True,
        rewrite_count=1,
        chunks_retrieved=0,
        classify_confidence=0.6,
    )
    db_session.add(er1)
    db_session.add(er2)
    await db_session.flush()
    await db_session.commit()

    resp = await client.get("/api/v1/eval/summary", headers=manager_headers)
    assert resp.status_code == 200
    data = resp.json()

    assert data["total"] == 2
    # Governance distributions
    assert "qwen-plus" in data["model_distribution"]
    assert data["model_distribution"]["qwen-plus"] == 2
    assert "v1.2" in data["prompt_version_distribution"]
    assert "v1.3" in data["prompt_version_distribution"]
    # Averages
    assert abs(data["avg_total_duration_ms"] - 1800.0) < 1.0     # (1200+2400)/2
    assert abs(data["avg_llm_call_count"] - 4.0) < 0.01           # (3+5)/2
    # schema_error_count=1 across 2 runs → schema_error_rate = 0.5
    assert abs(data["schema_error_rate"] - 0.5) < 0.01
    # first_hit_quality distribution
    assert "good" in data["first_hit_quality_distribution"]
    assert "empty" in data["first_hit_quality_distribution"]
    # rewrite_rate
    assert abs(data["rewrite_rate"] - 0.5) < 0.01


@pytest.mark.asyncio
async def test_admin_settings_get_requires_admin(client, manager_headers):
    resp = await client.get("/api/v1/admin/settings", headers=manager_headers)
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_admin_settings_get_returns_config(client, admin_headers):
    resp = await client.get("/api/v1/admin/settings", headers=admin_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert "hitl_confidence_threshold" in data
    assert "llm_model" in data


@pytest.mark.asyncio
async def test_admin_settings_patch_updates_threshold(client, admin_headers):
    resp = await client.patch(
        "/api/v1/admin/settings",
        json={"hitl_confidence_threshold": 0.9},
        headers=admin_headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["updated"]["hitl_confidence_threshold"] == 0.9


@pytest.mark.asyncio
async def test_admin_settings_patch_invalid_threshold(client, admin_headers):
    resp = await client.patch(
        "/api/v1/admin/settings",
        json={"hitl_confidence_threshold": 1.5},
        headers=admin_headers,
    )
    assert resp.status_code == 422
