"""Runs router — all /v1/runs/{id}/* endpoints."""
import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.auth import require_analyst, require_reviewer
from apps.api.deps import get_db
from apps.api.repositories.evidence_repo import EvidenceRepository
from apps.api.repositories.llm_call_repo import LlmCallRepository
from apps.api.repositories.report_repo import ReportRepository
from apps.api.repositories.review_repo import ReviewRepository
from apps.api.repositories.run_repo import RunRepository
from apps.api.repositories.step_repo import StepRepository
from apps.api.schemas.evidence import EvidenceItemResponse
from apps.api.schemas.llm_call import LlmCallResponse, LlmCallsResponse
from apps.api.schemas.report import ReportDraftResponse
from apps.api.schemas.review import ReviewCreate, ReviewResponse
from apps.api.schemas.run import RunResponse
from apps.api.schemas.step import StepResponse
from apps.api.services.review_service import ReviewService
from apps.api.services.run_service import RunService

router = APIRouter(prefix="/v1")


@router.get("/runs/{run_id}", response_model=RunResponse)
async def get_run(
    run_id: str,
    db: AsyncSession = Depends(get_db),
    _auth: None = require_analyst,
) -> RunResponse:
    svc = RunService(db)
    return await svc.get(run_id)


@router.get("/runs/{run_id}/steps", response_model=list[StepResponse])
async def get_run_steps(
    run_id: str,
    db: AsyncSession = Depends(get_db),
    _auth: None = require_analyst,
) -> list[StepResponse]:
    svc = RunService(db)
    await svc.get(run_id)  # 404 guard
    return await StepRepository(db).list_for_run(run_id)


@router.get("/runs/{run_id}/evidence", response_model=list[EvidenceItemResponse])
async def get_run_evidence(
    run_id: str,
    db: AsyncSession = Depends(get_db),
    _auth: None = require_analyst,
) -> list[EvidenceItemResponse]:
    """Return all evidence items gathered during a run, ordered by retrieval time."""
    svc = RunService(db)
    await svc.get(run_id)  # 404 guard
    return await EvidenceRepository(db).list_for_run(run_id)


@router.get("/runs/{run_id}/report", response_model=ReportDraftResponse)
async def get_run_report(
    run_id: str,
    db: AsyncSession = Depends(get_db),
    _auth: None = require_analyst,
) -> ReportDraftResponse:
    """Return the latest report draft for a run."""
    svc = RunService(db)
    await svc.get(run_id)  # 404 guard
    draft = await ReportRepository(db).get_latest_for_run(run_id)
    if draft is None:
        raise HTTPException(
            status_code=404,
            detail={"error": "NOT_FOUND", "message": "No report draft for this run yet"},
        )
    return draft


@router.get("/runs/{run_id}/llm-calls", response_model=LlmCallsResponse)
async def get_run_llm_calls(
    run_id: str,
    db: AsyncSession = Depends(get_db),
    _auth: None = require_analyst,
) -> LlmCallsResponse:
    """Return LLM governance records for a run, ordered by creation time.

    The ``prompt_storage_enabled`` field signals whether full prompt/completion
    text storage is currently active so the frontend can distinguish
    ``null`` meaning "storage is off" from ``null`` meaning "call failed".
    """
    from apps.api.config import get_settings
    svc = RunService(db)
    await svc.get(run_id)  # 404 guard
    rows = await LlmCallRepository(db).list_for_run(run_id)
    return LlmCallsResponse(
        prompt_storage_enabled=get_settings().store_full_prompts,
        records=[LlmCallResponse.model_validate(r) for r in rows],
    )


@router.get("/runs/{run_id}/trace")
async def get_run_trace(
    run_id: str,
    db: AsyncSession = Depends(get_db),
    _auth: None = require_analyst,
) -> dict[str, Any]:
    """Return a chronological timeline of everything that happened in a run.

    Includes resume context (resume_from, parent_run_id, operator_note) and the
    real HITL review_reasons stored by the worker after graph completion.

    Timeline item types:
      - ``step``     — a LangGraph node execution (from agent_steps)
      - ``evidence`` — an evidence item gathered (from evidence_items)
      - ``review``   — a review action (from review_records)
      - ``llm_call`` — an LLM invocation record (from llm_calls)
    """
    run_obj = await RunRepository(db).get(run_id)
    if run_obj is None:
        raise HTTPException(
            status_code=404,
            detail={"error": "NOT_FOUND", "message": f"Run {run_id!r} not found"},
        )

    steps = await StepRepository(db).list_for_run(run_id)
    evidence = await EvidenceRepository(db).list_for_run(run_id)
    reviews = await ReviewRepository(db).list_for_run(run_id)
    llm_calls = await LlmCallRepository(db).list_for_run(run_id)

    timeline: list[dict[str, Any]] = []

    for s in steps:
        timeline.append({
            "type": "step",
            "ts": s.started_at.isoformat() if s.started_at else None,
            "step_name": s.step_name,
            "status": s.status,
            "detail": s.output_summary,
            "error": s.error,
            "connector_error_type": s.connector_error_type,
            "connector_retry_count": s.connector_retry_count,
        })

    for ev in evidence:
        timeline.append({
            "type": "evidence",
            "ts": ev.retrieved_at.isoformat() if ev.retrieved_at else None,
            "source_type": ev.source_type,
            "title": ev.title,
            "source_uri": ev.source_uri,
            "score": ev.score,
        })

    for rv in reviews:
        timeline.append({
            "type": "review",
            "ts": rv.created_at.isoformat() if rv.created_at else None,
            "action": rv.action,
            "reviewer": rv.reviewer,
            "notes": rv.notes,
            "new_run_id": rv.new_run_id,
        })

    for lc in llm_calls:
        timeline.append({
            "type": "llm_call",
            "ts": lc.created_at.isoformat() if lc.created_at else None,
            "node_name": lc.node_name,
            "model_name": lc.model_name,
            "prompt_version": lc.prompt_version,
            "prompt_tokens": lc.prompt_tokens,
            "completion_tokens": lc.completion_tokens,
            "duration_ms": lc.duration_ms,
            "error_type": lc.error_type,
            "storage_was_enabled": lc.storage_was_enabled,
        })

    # Sort by timestamp; items with no ts go to end
    timeline.sort(key=lambda x: x.get("ts") or "9999")

    review_reasons: list[str] = (
        json.loads(run_obj.review_reasons_json)
        if run_obj.review_reasons_json
        else []
    )

    tool_errors: list[dict] = (
        json.loads(run_obj.tool_errors_json)
        if run_obj.tool_errors_json
        else []
    )

    reused_checkpoints: list[str] = (
        json.loads(run_obj.reused_checkpoints_json)
        if run_obj.reused_checkpoints_json
        else []
    )

    # Structured llm_calls at the top level (mirrors timeline llm_call events but
    # includes all governance fields so the frontend can render the Governance
    # panel with a single trace fetch instead of a separate /llm-calls call).
    # prompt_text / completion_text are included when store_full_prompts=True;
    # prompt_storage_enabled lets the frontend distinguish 'storage off' from
    # 'call failed' when text fields are null.
    from apps.api.config import get_settings as _get_settings
    _storage_enabled = _get_settings().store_full_prompts
    llm_calls_structured: list[dict[str, Any]] = [
        {
            "node_name": lc.node_name,
            "model_name": lc.model_name,
            "prompt_version": lc.prompt_version,
            "temperature": lc.temperature,
            "max_tokens": lc.max_tokens,
            "prompt_tokens": lc.prompt_tokens,
            "completion_tokens": lc.completion_tokens,
            "duration_ms": lc.duration_ms,
            "error_type": lc.error_type,
            "storage_was_enabled": lc.storage_was_enabled,
            "prompt_text": lc.prompt_text,
            "completion_text": lc.completion_text,
            "ts": lc.created_at.isoformat() if lc.created_at else None,
        }
        for lc in llm_calls
    ]

    return {
        "run_id": run_id,
        "status": run_obj.status,
        "resume_from": run_obj.resume_from,
        "parent_run_id": run_obj.parent_run_id,
        "operator_note": run_obj.operator_note,
        "review_reasons": review_reasons,
        "tool_errors": tool_errors,
        "reused_checkpoints": reused_checkpoints,
        "prompt_storage_enabled": _storage_enabled,
        "llm_calls": llm_calls_structured,
        "timeline": timeline,
    }


@router.post("/runs/{run_id}/review", response_model=ReviewResponse, status_code=200)
async def submit_review(
    run_id: str,
    payload: ReviewCreate,
    db: AsyncSession = Depends(get_db),
    _auth: None = require_reviewer,
) -> ReviewResponse:
    """Submit a review action (approve / reject / request_rerun)."""
    svc = ReviewService(db)
    record = await svc.submit(
        run_id=run_id,
        action=payload.action,
        reviewer=payload.reviewer,
        notes=payload.notes,
        resume_from=payload.resume_from,
        operator_note=payload.operator_note,
    )
    return record
