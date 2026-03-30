"""
Worker ↔ eval_results integration tests.

Validates the full path:
  run_agent() → workflow.ainvoke() [mocked] → eval_repo.create()
                → eval_results row persisted with all Phase-4 retrieval fields.

Strategy
--------
- `workflow.ainvoke` is mocked to return a controlled final_state so these
  tests run fully offline (no LLM / ChromaDB calls).
- The worker creates its own DB session via `get_session_factory()`.  We patch
  `database.get_session_factory` to return a factory backed by a fresh
  in-memory SQLite engine, giving the worker and the assertions a shared DB.
"""
from __future__ import annotations

import json
import uuid
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine


# ── Tiny helpers ──────────────────────────────────────────────────────────────

async def _fresh_db():
    """Return (engine, factory) with all tables created."""
    import models  # noqa: F401 — registers all ORM models with Base.metadata

    from database import Base

    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(bind=engine, expire_on_commit=False, class_=AsyncSession)
    return engine, factory


async def _seed_ticket_and_run(factory) -> tuple[str, str]:
    """Insert a ticket + queued agent_run.  Returns (ticket_id, run_id)."""
    from models.agent_run import AgentRun
    from models.ticket import Ticket

    ticket_id = str(uuid.uuid4())
    run_id = str(uuid.uuid4())

    async with factory() as db:
        db.add(
            Ticket(
                id=ticket_id,
                subject="Worker Test — billing refund",
                body="I was billed twice. Please refund.",
                customer_email="customer@test.com",
                source_channel="api",
                status="OPEN",
            )
        )
        db.add(
            AgentRun(
                id=run_id,
                ticket_id=ticket_id,
                status="QUEUED",
                total_prompt_tokens=0,
                total_completion_tokens=0,
            )
        )
        await db.commit()

    return ticket_id, run_id


def _fake_final_state(ticket_id: str, run_id: str) -> dict:
    """Return a realistic final_state dict with all eval_signal fields."""
    return {
        # Classification
        "category": "billing",
        "sub_category": "refund",
        "classification_confidence": 0.82,
        "priority": "medium",
        "risk_level": "low",
        "risk_flags": [],
        "policy_flags": [],
        "next_step": "HITL",
        "hitl_reason": "low_confidence",
        # Draft
        "draft_content": "Thank you for reaching out. We're processing your refund.",
        "draft_citations": ["billing-faq#section-3"],
        "draft_char_count": 57,
        "draft_type": "llm",
        # Token counts
        "total_prompt_tokens": 400,
        "total_completion_tokens": 80,
        # Step telemetry (empty for simplicity)
        "step_logs": [],
        # ── eval_signal (Phase 4) ──────────────────────────────────────
        "eval_signal": {
            "predicted_category": "billing",
            "predicted_sub_category": "refund",
            "classify_confidence": 0.82,
            "hitl_triggered": True,
            "hitl_reason": "low_confidence",
            "retrieval_quality": "poor",
            "first_hit_quality": "poor",
            "final_hit_quality": "good",
            "rewrite_attempted": True,
            "rewrite_count": 1,
            "chunks_retrieved": 3,
            "max_similarity": 0.74,
            "queries_tried": json.dumps(["billing refund", "double charge refund"]),
            "domain_mismatches": 0,
            "chunk_sources": json.dumps(["billing-faq", "billing-faq"]),
            "draft_type": "llm",
            "draft_char_count": 57,
            "citation_count": 1,
            "risk_flags": json.dumps([]),
            "policy_flags": json.dumps([]),
        },
    }


# ── Core persistence tests ────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_run_agent_writes_eval_result_row():
    """run_agent() must create exactly one eval_results row after a successful run."""
    from sqlalchemy import select

    from models.eval_result import EvalResult

    engine, factory = await _fresh_db()
    ticket_id, run_id = await _seed_ticket_and_run(factory)
    final_state = _fake_final_state(ticket_id, run_id)

    with (
        patch("database.get_session_factory", return_value=factory),
        patch("agent.workflow.workflow.ainvoke", new=AsyncMock(return_value=final_state)),
        patch("audit.logger.append_event", new=AsyncMock()),
    ):
        from agent_worker import run_agent

        await run_agent(
            ticket_id=ticket_id,
            run_id=run_id,
            subject="Worker Test — billing refund",
            body="I was billed twice. Please refund.",
            customer_email="customer@test.com",
        )

    async with factory() as db:
        rows = (
            await db.execute(select(EvalResult).where(EvalResult.run_id == run_id))
        ).scalars().all()

    assert len(rows) == 1, f"Expected 1 eval_result row, got {len(rows)}"
    er = rows[0]
    assert er.ticket_id == ticket_id
    assert er.run_id == run_id

    await engine.dispose()


@pytest.mark.asyncio
async def test_run_agent_persists_all_retrieval_quality_fields():
    """All Phase-4 retrieval-quality columns must be present after run_agent()."""
    from sqlalchemy import select

    from models.eval_result import EvalResult

    engine, factory = await _fresh_db()
    ticket_id, run_id = await _seed_ticket_and_run(factory)
    final_state = _fake_final_state(ticket_id, run_id)

    with (
        patch("database.get_session_factory", return_value=factory),
        patch("agent.workflow.workflow.ainvoke", new=AsyncMock(return_value=final_state)),
        patch("audit.logger.append_event", new=AsyncMock()),
    ):
        from agent_worker import run_agent

        await run_agent(
            ticket_id=ticket_id,
            run_id=run_id,
            subject="billing",
            body="body",
            customer_email="c@test.com",
        )

    async with factory() as db:
        er = (
            await db.execute(select(EvalResult).where(EvalResult.run_id == run_id))
        ).scalars().first()

    assert er is not None

    # Phase-4 retrieval quality fields
    assert er.retrieval_quality == "poor"
    assert er.first_hit_quality == "poor"
    assert er.final_hit_quality == "good"
    assert er.rewrite_attempted is True
    assert er.rewrite_count == 1
    assert er.domain_mismatches == 0

    # Serialised JSON fields must parse back to lists
    for attr in ("queries_tried", "chunk_sources"):
        raw = getattr(er, attr)
        assert raw is not None, f"{attr} should not be None"
        parsed = json.loads(raw)
        assert isinstance(parsed, list), f"{attr} should be a JSON array"

    await engine.dispose()


@pytest.mark.asyncio
async def test_run_agent_sets_run_status_completed():
    """AgentRun.status must be COMPLETED after a successful run_agent()."""
    from sqlalchemy import select

    from models.agent_run import AgentRun

    engine, factory = await _fresh_db()
    ticket_id, run_id = await _seed_ticket_and_run(factory)
    final_state = _fake_final_state(ticket_id, run_id)

    with (
        patch("database.get_session_factory", return_value=factory),
        patch("agent.workflow.workflow.ainvoke", new=AsyncMock(return_value=final_state)),
        patch("audit.logger.append_event", new=AsyncMock()),
    ):
        from agent_worker import run_agent

        await run_agent(
            ticket_id=ticket_id,
            run_id=run_id,
            subject="billing",
            body="body",
            customer_email="c@test.com",
        )

    async with factory() as db:
        run = (
            await db.execute(select(AgentRun).where(AgentRun.id == run_id))
        ).scalars().first()

    assert run is not None
    assert run.status == "COMPLETED"
    assert run.completed_at is not None
    assert run.total_prompt_tokens == 400
    assert run.total_completion_tokens == 80

    await engine.dispose()


@pytest.mark.asyncio
async def test_run_agent_marks_failed_on_pipeline_error():
    """If workflow.ainvoke raises, AgentRun.status must become FAILED."""
    from sqlalchemy import select

    from models.agent_run import AgentRun

    engine, factory = await _fresh_db()
    ticket_id, run_id = await _seed_ticket_and_run(factory)

    with (
        patch("database.get_session_factory", return_value=factory),
        patch(
            "agent.workflow.workflow.ainvoke",
            new=AsyncMock(side_effect=RuntimeError("injected pipeline failure")),
        ),
        patch("audit.logger.append_event", new=AsyncMock()),
    ):
        from agent_worker import run_agent

        with pytest.raises(RuntimeError, match="injected pipeline failure"):
            await run_agent(
                ticket_id=ticket_id,
                run_id=run_id,
                subject="failing",
                body="body",
                customer_email="fail@test.com",
            )

    async with factory() as db:
        run = (
            await db.execute(select(AgentRun).where(AgentRun.id == run_id))
        ).scalars().first()

    assert run is not None
    assert run.status == "FAILED"
    assert run.error_message is not None
    assert "injected pipeline failure" in run.error_message

    await engine.dispose()


# ── eval_repo.create() robustness tests ──────────────────────────────────────

@pytest.mark.asyncio
async def test_eval_repo_create_silently_drops_unknown_fields(db_session):
    """eval_repo.create() must not crash when eval_signal has extra unknown keys."""
    from repositories.eval_repo import EvalRepository

    repo = EvalRepository(db_session)
    er = await repo.create(
        {
            "run_id": str(uuid.uuid4()),
            "ticket_id": str(uuid.uuid4()),
            "predicted_category": "billing",
            "hitl_triggered": False,
            "rewrite_attempted": True,
            "rewrite_count": 0,
            # Future / unknown fields that should be silently dropped:
            "future_field_v5": "some_value",
            "another_unknown_key": 42,
        }
    )

    assert er.id is not None
    assert er.predicted_category == "billing"
    assert er.rewrite_attempted is True


@pytest.mark.asyncio
async def test_eval_repo_create_accepts_all_phase4_fields(db_session):
    """eval_repo.create() must persist all 7 Phase-4 retrieval fields correctly."""
    from repositories.eval_repo import EvalRepository

    repo = EvalRepository(db_session)
    queries = json.dumps(["q1", "q2"])
    sources = json.dumps(["billing-faq"])

    er = await repo.create(
        {
            "run_id": str(uuid.uuid4()),
            "ticket_id": str(uuid.uuid4()),
            "predicted_category": "account",
            "hitl_triggered": True,
            "retrieval_quality": "good",
            "first_hit_quality": "poor",
            "final_hit_quality": "good",
            "rewrite_attempted": True,
            "rewrite_count": 2,
            "queries_tried": queries,
            "domain_mismatches": 1,
            "chunk_sources": sources,
        }
    )

    assert er.retrieval_quality == "good"
    assert er.first_hit_quality == "poor"
    assert er.final_hit_quality == "good"
    assert er.rewrite_attempted is True
    assert er.rewrite_count == 2
    assert er.queries_tried == queries
    assert er.domain_mismatches == 1
    assert er.chunk_sources == sources
