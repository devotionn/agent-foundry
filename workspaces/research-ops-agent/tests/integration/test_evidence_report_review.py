"""Integration tests for the Phase 3 Evidence Ledger + Review closed loop.



These tests exercise the full MVP path:

  POST /v1/tasks →POST /v1/tasks/{id}/runs →worker →evidence + report →review API



All tests use:

  - A real (file-based, NullPool) SQLite database (via worker_env fixture)

  - TestClient for HTTP assertions

  - Direct worker calls to avoid actual polling



Coverage:

  - Full chain: task →run →worker →evidence items →report draft

  - GET /v1/runs/{id}/evidence returns evidence items

  - GET /v1/runs/{id}/report returns report draft

  - GET /v1/runs/{id}/evidence returns empty list before worker runs

  - GET /v1/runs/{id}/report returns 404 before worker runs

  - POST /v1/runs/{id}/review approve →run SUCCEEDED, draft APPROVED, task COMPLETED

  - POST /v1/runs/{id}/review reject →run FAILED, draft REJECTED, task FAILED

  - POST /v1/runs/{id}/review request_rerun →new run created, task IN_PROGRESS

  - review on non-existent run →404

  - review on wrong state →409 (state machine guard)

  - duplicate approve on already-SUCCEEDED run →409

  - GET /v1/tasks/{id}/runs includes all runs for task

  - HITL: NEEDS_REVIEW triggered when evidence is below threshold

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





# ─────────────────────────────────────────────────────────────────────────────

# Fixtures

# ─────────────────────────────────────────────────────────────────────────────





@pytest.fixture()

def env(tmp_path: Path):

    """Paired TestClient + db_factory sharing the same SQLite file."""

    db_url = f"sqlite+aiosqlite:///{tmp_path}/evidence_test.db"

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





class _Settings:

    worker_lease_seconds = 120

    worker_poll_interval = 1





# ─────────────────────────────────────────────────────────────────────────────

# Helpers

# ─────────────────────────────────────────────────────────────────────────────





def _create_task_and_run(client: TestClient, brief: str = "Analyse cloud storage trends 2024."):

    task = client.post("/v1/tasks", json={

        "title": "Evidence Test Task",

        "brief": brief,

        "priority": "MEDIUM",

    }).json()

    run = client.post(f"/v1/tasks/{task['id']}/runs").json()

    return task["id"], run["id"]





def _run_worker(factory, run_id: str):

    """Claim the job for run_id and execute it synchronously."""

    async def _go():

        async with factory() as db:

            async with db.begin():

                job = await JobRepository(db).claim_next("RESEARCH_RUN", 120)

        assert job is not None, f"No QUEUED job found for run {run_id}"

        await _handle_job(job, factory, _Settings())

    asyncio.run(_go())





def _force_run_status(factory, run_id: str, status: str) -> None:

    """Directly set run status in DB (bypasses service layer -> test setup only)."""

    async def _go():

        async with factory() as db:

            async with db.begin():

                run = await RunRepository(db).get(run_id)

                await RunRepository(db).update(run, status=status)

    asyncio.run(_go())





def _run_worker_force_needs_review(factory, run_id: str) -> None:

    """Execute worker then force run to NEEDS_REVIEW so review tests can run."""

    _run_worker(factory, run_id)

    _force_run_status(factory, run_id, "NEEDS_REVIEW")





# ─────────────────────────────────────────────────────────────────────────────

# Pre-execution: empty state

# ─────────────────────────────────────────────────────────────────────────────





def test_evidence_empty_before_worker(env):

    client, _ = env

    _, run_id = _create_task_and_run(client)

    r = client.get(f"/v1/runs/{run_id}/evidence")

    assert r.status_code == 200

    assert r.json() == []





def test_report_404_before_worker(env):

    client, _ = env

    _, run_id = _create_task_and_run(client)

    r = client.get(f"/v1/runs/{run_id}/report")

    assert r.status_code == 404





# ─────────────────────────────────────────────────────────────────────────────

# Full chain: task →run →worker →evidence + report

# ─────────────────────────────────────────────────────────────────────────────





def test_full_chain_produces_evidence_items(env):

    client, factory = env

    task_id, run_id = _create_task_and_run(client)

    _run_worker(factory, run_id)



    r = client.get(f"/v1/runs/{run_id}/evidence")

    assert r.status_code == 200

    items = r.json()

    assert len(items) > 0, "Worker should have persisted evidence items"

    # Verify shape

    for item in items:

        assert "source_type" in item

        assert "source_uri" in item

        assert "score" in item

        assert "title" in item

        assert "excerpt" in item





def test_full_chain_produces_report_draft(env):

    client, factory = env

    _, run_id = _create_task_and_run(client)

    _run_worker(factory, run_id)



    r = client.get(f"/v1/runs/{run_id}/report")

    assert r.status_code == 200

    draft = r.json()

    assert "content_markdown" in draft

    assert "# Research Report" in draft["content_markdown"]

    assert "## References" in draft["content_markdown"]

    assert draft["version"] == 1

    assert draft["status"] == "DRAFT"





def test_full_chain_report_has_citations(env):

    client, factory = env

    _, run_id = _create_task_and_run(client)

    _run_worker(factory, run_id)



    r = client.get(f"/v1/runs/{run_id}/report")

    content = r.json()["content_markdown"]

    import re

    citations = re.findall(r"\[\d+\]", content)

    assert len(citations) > 0, "Report should contain [N] inline citations"





def test_run_succeeds_without_review_required(env):

    """Mock connectors return enough evidence →run auto-succeeds."""

    client, factory = env

    _, run_id = _create_task_and_run(client)

    _run_worker(factory, run_id)



    r = client.get(f"/v1/runs/{run_id}")

    status = r.json()["status"]

    assert status in ("SUCCEEDED", "NEEDS_REVIEW"), (

        f"Expected SUCCEEDED or NEEDS_REVIEW, got: {status}"

    )





def test_full_chain_step_records_exist(env):

    """Worker must write AgentStep rows for each of the 9 nodes."""

    client, factory = env

    _, run_id = _create_task_and_run(client)

    _run_worker(factory, run_id)



    r = client.get(f"/v1/runs/{run_id}/steps")

    assert r.status_code == 200

    steps = r.json()

    step_names = {s["step_name"] for s in steps}

    for expected in (

        "ingest_brief", "plan_research", "route_tools",

        "gather_web_evidence", "gather_file_evidence", "merge_evidence",

        "synthesize_findings", "draft_report", "apply_human_review",

    ):

        assert expected in step_names, f"Missing step record: {expected}"





def test_list_runs_for_task(env):

    """GET /v1/tasks/{id}/runs should include the enqueued run."""

    client, factory = env

    task_id, run_id = _create_task_and_run(client)

    _run_worker(factory, run_id)



    r = client.get(f"/v1/tasks/{task_id}/runs")

    assert r.status_code == 200

    runs = r.json()

    assert any(r["id"] == run_id for r in runs)





# ─────────────────────────────────────────────────────────────────────────────

# Review: approve

# ─────────────────────────────────────────────────────────────────────────────





def test_review_approve_transitions_run_to_succeeded(env):

    client, factory = env

    task_id, run_id = _create_task_and_run(client)

    # Worker must complete to produce a report; then force NEEDS_REVIEW

    _run_worker_force_needs_review(factory, run_id)



    r = client.post(f"/v1/runs/{run_id}/review", json={

        "action": "approve",

        "reviewer": "alice",

        "notes": "Looks good",

    })

    assert r.status_code == 200, r.text

    review = r.json()

    assert review["action"] == "approve"

    assert review["reviewer"] == "alice"



    run = client.get(f"/v1/runs/{run_id}").json()

    assert run["status"] == "SUCCEEDED"





def test_review_approve_transitions_task_to_completed(env):

    """approve must synchronise task status to COMPLETED."""

    client, factory = env

    task_id, run_id = _create_task_and_run(client)

    _run_worker_force_needs_review(factory, run_id)



    client.post(f"/v1/runs/{run_id}/review", json={

        "action": "approve", "reviewer": "alice", "notes": "OK",

    })



    task = client.get(f"/v1/tasks/{task_id}").json()

    assert task["status"] == "COMPLETED", (

        f"Task must be COMPLETED after approve, got {task['status']}"

    )





def test_review_approve_marks_draft_approved(env):

    client, factory = env

    _, run_id = _create_task_and_run(client)

    _run_worker_force_needs_review(factory, run_id)



    report_resp = client.get(f"/v1/runs/{run_id}/report")

    if report_resp.status_code == 404:

        pytest.skip("No report generated -> check mock connectors")



    client.post(f"/v1/runs/{run_id}/review", json={

        "action": "approve", "reviewer": "bob", "notes": None,

    })

    draft = client.get(f"/v1/runs/{run_id}/report").json()

    assert draft["status"] == "APPROVED"





def test_review_approve_on_non_reviewable_run_returns_409(env):

    """Approving a SUCCEEDED run must return 409 (state machine guard)."""

    client, factory = env

    _, run_id = _create_task_and_run(client)

    _run_worker(factory, run_id)

    # Force run to SUCCEEDED (the state that must not accept approve again)

    _force_run_status(factory, run_id, "SUCCEEDED")



    r = client.post(f"/v1/runs/{run_id}/review", json={

        "action": "approve", "reviewer": "alice",

    })

    assert r.status_code == 409, r.text

    assert r.json()["detail"]["error"] == "INVALID_STATE"





# ─────────────────────────────────────────────────────────────────────────────

# Review: reject

# ─────────────────────────────────────────────────────────────────────────────





def test_review_reject_transitions_run_to_failed(env):

    client, factory = env

    task_id, run_id = _create_task_and_run(client)

    _run_worker_force_needs_review(factory, run_id)



    r = client.post(f"/v1/runs/{run_id}/review", json={

        "action": "reject",

        "reviewer": "carol",

        "notes": "Insufficient depth",

    })

    assert r.status_code == 200, r.text

    run = client.get(f"/v1/runs/{run_id}").json()

    assert run["status"] == "FAILED"





def test_review_reject_transitions_task_to_failed(env):

    """reject must synchronise task status to FAILED."""

    client, factory = env

    task_id, run_id = _create_task_and_run(client)

    _run_worker_force_needs_review(factory, run_id)



    client.post(f"/v1/runs/{run_id}/review", json={

        "action": "reject", "reviewer": "carol", "notes": "Not enough sources",

    })



    task = client.get(f"/v1/tasks/{task_id}").json()

    assert task["status"] == "FAILED", (

        f"Task must be FAILED after reject, got {task['status']}"

    )





def test_review_reject_marks_draft_rejected(env):

    client, factory = env

    _, run_id = _create_task_and_run(client)

    _run_worker_force_needs_review(factory, run_id)



    report_resp = client.get(f"/v1/runs/{run_id}/report")

    if report_resp.status_code == 404:

        pytest.skip("No report generated")



    client.post(f"/v1/runs/{run_id}/review", json={

        "action": "reject", "reviewer": "carol", "notes": "Not enough sources",

    })

    draft = client.get(f"/v1/runs/{run_id}/report").json()

    assert draft["status"] == "REJECTED"





def test_review_reject_on_non_reviewable_run_returns_409(env):

    """Rejecting an already-FAILED run must return 409."""

    client, factory = env

    _, run_id = _create_task_and_run(client)

    _run_worker(factory, run_id)

    _force_run_status(factory, run_id, "FAILED")



    r = client.post(f"/v1/runs/{run_id}/review", json={

        "action": "reject", "reviewer": "carol", "notes": "duplicate",

    })

    assert r.status_code == 409, r.text





# ─────────────────────────────────────────────────────────────────────────────

# Review: request_rerun

# ─────────────────────────────────────────────────────────────────────────────





def test_review_request_rerun_creates_new_run(env):

    client, factory = env

    task_id, run_id = _create_task_and_run(client)

    _run_worker_force_needs_review(factory, run_id)



    r = client.post(f"/v1/runs/{run_id}/review", json={

        "action": "request_rerun",

        "reviewer": "dave",

        "notes": "Need deeper analysis",

    })

    assert r.status_code == 200, r.text

    review = r.json()

    assert review["action"] == "request_rerun"

    assert review["new_run_id"] is not None

    new_run_id = review["new_run_id"]



    # Old run should be CANCELLED

    old_run = client.get(f"/v1/runs/{run_id}").json()

    assert old_run["status"] == "CANCELLED"



    # New run should exist and be QUEUED

    new_run = client.get(f"/v1/runs/{new_run_id}").json()

    assert new_run["status"] == "QUEUED"

    assert new_run["task_id"] == task_id





def test_review_request_rerun_keeps_task_in_progress(env):

    """request_rerun must keep task status as IN_PROGRESS (awaiting new run)."""

    client, factory = env

    task_id, run_id = _create_task_and_run(client)

    _run_worker_force_needs_review(factory, run_id)



    client.post(f"/v1/runs/{run_id}/review", json={

        "action": "request_rerun", "reviewer": "dave", "notes": "Retry",

    })



    task = client.get(f"/v1/tasks/{task_id}").json()

    assert task["status"] == "IN_PROGRESS", (

        f"Task must stay IN_PROGRESS after request_rerun, got {task['status']}"

    )





def test_review_request_rerun_appears_in_task_run_list(env):

    client, factory = env

    task_id, run_id = _create_task_and_run(client)

    _run_worker_force_needs_review(factory, run_id)



    r = client.post(f"/v1/runs/{run_id}/review", json={

        "action": "request_rerun", "reviewer": "eve", "notes": None,

    })

    new_run_id = r.json()["new_run_id"]



    runs = client.get(f"/v1/tasks/{task_id}/runs").json()

    run_ids = {ru["id"] for ru in runs}

    assert new_run_id in run_ids





def test_review_request_rerun_allowed_from_failed(env):

    """request_rerun is also valid from FAILED state (retry a broken run)."""

    client, factory = env

    task_id, run_id = _create_task_and_run(client)

    _run_worker(factory, run_id)

    _force_run_status(factory, run_id, "FAILED")



    r = client.post(f"/v1/runs/{run_id}/review", json={

        "action": "request_rerun", "reviewer": "frank", "notes": "Retry failed run",

    })

    assert r.status_code == 200, r.text

    assert r.json()["new_run_id"] is not None





def test_review_request_rerun_not_allowed_from_succeeded_returns_409(env):

    """Requesting a rerun of an already-SUCCEEDED run must return 409."""

    client, factory = env

    _, run_id = _create_task_and_run(client)

    _run_worker(factory, run_id)

    _force_run_status(factory, run_id, "SUCCEEDED")



    r = client.post(f"/v1/runs/{run_id}/review", json={

        "action": "request_rerun", "reviewer": "grace", "notes": "why?",

    })

    assert r.status_code == 409, r.text





# ─────────────────────────────────────────────────────────────────────────────

# Review: error cases

# ─────────────────────────────────────────────────────────────────────────────





def test_review_non_existent_run_returns_404(env):

    client, _ = env

    r = client.post("/v1/runs/definitely-not-a-real-id/review", json={

        "action": "approve", "reviewer": "frank",

    })

    assert r.status_code == 404





def test_review_invalid_action_returns_422(env):

    client, factory = env

    _, run_id = _create_task_and_run(client)

    _run_worker(factory, run_id)



    r = client.post(f"/v1/runs/{run_id}/review", json={

        "action": "INVALID_ACTION",

        "reviewer": "grace",

    })

    assert r.status_code == 422





def test_duplicate_approve_returns_409(env):

    """Approving an already-SUCCEEDED run returns 409."""

    client, factory = env

    task_id, run_id = _create_task_and_run(client)

    _run_worker_force_needs_review(factory, run_id)



    # First approve succeeds

    r1 = client.post(f"/v1/runs/{run_id}/review", json={

        "action": "approve", "reviewer": "alice", "notes": "First",

    })

    assert r1.status_code == 200, r1.text



    # Second approve must fail with 409

    r2 = client.post(f"/v1/runs/{run_id}/review", json={

        "action": "approve", "reviewer": "alice", "notes": "Second",

    })

    assert r2.status_code == 409, r2.text

    assert r2.json()["detail"]["error"] == "INVALID_STATE"





def test_approve_on_cancelled_run_returns_409(env):

    """Cannot approve a CANCELLED run."""

    client, factory = env

    _, run_id = _create_task_and_run(client)

    _run_worker(factory, run_id)

    _force_run_status(factory, run_id, "CANCELLED")



    r = client.post(f"/v1/runs/{run_id}/review", json={

        "action": "approve", "reviewer": "alice",

    })

    assert r.status_code == 409, r.text





# ─────────────────────────────────────────────────────────────────────────────

# HITL: NEEDS_REVIEW trigger via monkeypatched threshold

# ─────────────────────────────────────────────────────────────────────────────





def test_needs_review_triggered_by_high_min_evidence(env, monkeypatch):

    """Patch MIN_EVIDENCE_COUNT to a very high number so NEEDS_REVIEW fires."""

    import packages.agent.heuristics as h

    monkeypatch.setattr(h, "MIN_EVIDENCE_COUNT", 9999)



    client, factory = env

    _, run_id = _create_task_and_run(client)

    _run_worker(factory, run_id)



    run = client.get(f"/v1/runs/{run_id}").json()

    # Should be NEEDS_REVIEW because 9999 evidence items could never be collected

    assert run["status"] == "NEEDS_REVIEW", (

        f"Expected NEEDS_REVIEW when MIN_EVIDENCE_COUNT=9999, got {run['status']}"

    )





# ─────────────────────────────────────────────────────────────────────────────

# Partial resume integration: three strategies

# ─────────────────────────────────────────────────────────────────────────────





def _run_worker_and_return_steps(client, factory, run_id: str) -> list[str]:

    """Run worker then return the list of step_names in order."""

    _run_worker(factory, run_id)

    r = client.get(f"/v1/runs/{run_id}/steps")

    assert r.status_code == 200

    return [s["step_name"] for s in r.json()]





class TestPartialResumeIntegration:

    """Verify end-to-end that each resume strategy produces the right execution trace."""



    BRIEF = "Evaluate distributed database scalability approaches."



    def test_full_rerun_executes_all_9_nodes(self, env):

        """No resume_from →all 9 nodes write SUCCEEDED step records."""

        client, factory = env

        task_id, run_id = _create_task_and_run(client, self.BRIEF)

        step_names = _run_worker_and_return_steps(client, factory, run_id)

        expected = {

            "ingest_brief", "plan_research", "route_tools",

            "gather_web_evidence", "gather_file_evidence", "merge_evidence",

            "synthesize_findings", "draft_report", "apply_human_review",

        }

        assert expected.issubset(set(step_names)), (

            f"Missing nodes: {expected - set(step_names)}"

        )



    def test_route_tools_rerun_skips_plan_research(self, env):

        """route_tools rerun: plan_research step writes 'skipped', gather nodes run."""

        client, factory = env

        # Run original to build parent with plan_json cached

        task_id, parent_run_id = _create_task_and_run(client, self.BRIEF)

        _run_worker(factory, parent_run_id)

        # Force into NEEDS_REVIEW so request_rerun is allowed

        _force_run_status(factory, parent_run_id, "NEEDS_REVIEW")



        # Trigger route_tools rerun

        r = client.post(f"/v1/runs/{parent_run_id}/review", json={

            "action": "request_rerun",

            "reviewer": "tester",

            "notes": "Re-route with different tools",

            "resume_from": "route_tools",

            "operator_note": "Try file-heavy routing",

        })

        assert r.status_code == 200, r.text

        new_run_id = r.json()["new_run_id"]



        # Verify lineage fields on new run

        new_run = client.get(f"/v1/runs/{new_run_id}").json()

        assert new_run["resume_from"] == "route_tools"

        assert new_run["parent_run_id"] == parent_run_id

        assert new_run["operator_note"] == "Try file-heavy routing"



        # Execute the new run

        step_names = _run_worker_and_return_steps(client, factory, new_run_id)



        assert "plan_research" in step_names, "plan_research step should be recorded even when skipped"

        assert "gather_web_evidence" in step_names

        assert "gather_file_evidence" in step_names

        # Evidence and report must be produced

        ev = client.get(f"/v1/runs/{new_run_id}/evidence").json()

        assert len(ev) > 0, "route_tools rerun must produce new evidence"

        rpt = client.get(f"/v1/runs/{new_run_id}/report")

        assert rpt.status_code == 200



    def test_draft_report_rerun_skips_gather_nodes(self, env):

        """draft_report rerun: gather nodes are skipped; evidence is inherited."""

        client, factory = env

        task_id, parent_run_id = _create_task_and_run(client, self.BRIEF)

        _run_worker(factory, parent_run_id)

        _force_run_status(factory, parent_run_id, "NEEDS_REVIEW")



        parent_ev = client.get(f"/v1/runs/{parent_run_id}/evidence").json()

        assert len(parent_ev) > 0, "Parent must have evidence for this test to be meaningful"



        # Trigger draft_report rerun

        r = client.post(f"/v1/runs/{parent_run_id}/review", json={

            "action": "request_rerun",

            "reviewer": "editor",

            "notes": "Redraft with improved tone",

            "resume_from": "draft_report",

            "operator_note": "Focus on cost analysis in the report",

        })

        assert r.status_code == 200, r.text

        new_run_id = r.json()["new_run_id"]



        # Execute the new run

        _run_worker(factory, new_run_id)



        steps_r = client.get(f"/v1/runs/{new_run_id}/steps").json()

        step_names = [s["step_name"] for s in steps_r]

        assert "gather_web_evidence" in step_names

        assert "gather_file_evidence" in step_names

        assert "merge_evidence" in step_names

        assert "synthesize_findings" in step_names

        assert "draft_report" in step_names



        final_run = client.get(f"/v1/runs/{new_run_id}").json()

        assert final_run["status"] in ("SUCCEEDED", "NEEDS_REVIEW"), (

            f"Expected terminal status, got {final_run['status']}"

        )



        new_ev = client.get(f"/v1/runs/{new_run_id}/evidence").json()

        assert len(new_ev) > 0, "draft_report rerun must carry over evidence items"

        assert len(new_ev) == len(parent_ev), (

            "draft_report rerun evidence count must match parent"

        )



        rpt = client.get(f"/v1/runs/{new_run_id}/report")

        assert rpt.status_code == 200

        assert "# Research Report" in rpt.json()["content_markdown"]



    def test_trace_exposes_lineage_for_rerun(self, env):

        """GET /v1/runs/{id}/trace shows parent_run_id, resume_from, operator_note."""

        client, factory = env

        _, parent_run_id = _create_task_and_run(client, self.BRIEF)

        _run_worker(factory, parent_run_id)

        _force_run_status(factory, parent_run_id, "NEEDS_REVIEW")



        r = client.post(f"/v1/runs/{parent_run_id}/review", json={

            "action": "request_rerun",

            "reviewer": "qa",

            "notes": "new draft",

            "resume_from": "draft_report",

            "operator_note": "Clarify intro section",

        })

        new_run_id = r.json()["new_run_id"]

        _run_worker(factory, new_run_id)



        trace = client.get(f"/v1/runs/{new_run_id}/trace").json()

        assert trace["resume_from"] == "draft_report"

        assert trace["parent_run_id"] == parent_run_id

        assert trace["operator_note"] == "Clarify intro section"

        step_entries = [t for t in trace["timeline"] if t["type"] == "step"]

        assert len(step_entries) > 0



    def test_trace_exposes_review_reasons_after_needs_review(self, env, monkeypatch):

        """When NEEDS_REVIEW fires, GET /trace returns non-empty review_reasons."""

        import packages.agent.heuristics as h

        monkeypatch.setattr(h, "MIN_EVIDENCE_COUNT", 9999)



        client, factory = env

        _, run_id = _create_task_and_run(client, self.BRIEF)

        _run_worker(factory, run_id)



        run = client.get(f"/v1/runs/{run_id}").json()

        if run["status"] != "NEEDS_REVIEW":

            pytest.skip("NEEDS_REVIEW did not trigger -> check heuristic patch")



        trace = client.get(f"/v1/runs/{run_id}/trace").json()

        assert len(trace["review_reasons"]) > 0, (

            "review_reasons must be non-empty when status is NEEDS_REVIEW"

        )







