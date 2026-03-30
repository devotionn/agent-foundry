"""Admin router — system configuration (Phase 4 implementation).

PATCH /admin/settings allows runtime updates to select agent parameters.
Changes are applied to the in-memory Settings singleton and take effect
for new runs immediately; not persisted across restarts (acceptable for MVP).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import ValidationError

from config import get_settings
from deps import require_role
from schemas.eval_ import AdminSettingsPatch

router = APIRouter()


@router.get("/admin/settings")
async def get_settings_view(current_user=Depends(require_role("admin"))):
    """Return all current runtime settings (admin only)."""
    s = get_settings()
    return {
        "hitl_confidence_threshold": s.hitl_confidence_threshold,
        "query_rewrite_max_attempts": s.query_rewrite_max_attempts,
        "kb_retrieval_n_results": s.kb_retrieval_n_results,
        "kb_grade_min_relevance": s.kb_grade_min_relevance,
        "llm_model": s.llm_model,
        "debug": s.debug,
        "store_full_prompt": s.store_full_prompt,
        "log_level": s.log_level,
    }


@router.patch("/admin/settings")
async def update_settings(
    payload: AdminSettingsPatch,
    current_user=Depends(require_role("admin")),
):
    """Update one or more runtime settings (admin only).

    Allowed fields: hitl_confidence_threshold, query_rewrite_max_attempts,
    kb_retrieval_n_results, debug.
    """
    s = get_settings()
    changed: dict = {}

    if payload.hitl_confidence_threshold is not None:
        if not 0.0 <= payload.hitl_confidence_threshold <= 1.0:
            from fastapi import HTTPException
            raise HTTPException(
                status_code=422,
                detail={"error": "VALIDATION_ERROR", "message": "hitl_confidence_threshold must be in [0, 1]"},
            )
        s.__dict__["hitl_confidence_threshold"] = payload.hitl_confidence_threshold
        changed["hitl_confidence_threshold"] = payload.hitl_confidence_threshold

    if payload.query_rewrite_max_attempts is not None:
        if not 0 <= payload.query_rewrite_max_attempts <= 3:
            from fastapi import HTTPException
            raise HTTPException(
                status_code=422,
                detail={"error": "VALIDATION_ERROR", "message": "query_rewrite_max_attempts must be in [0, 3]"},
            )
        s.__dict__["query_rewrite_max_attempts"] = payload.query_rewrite_max_attempts
        changed["query_rewrite_max_attempts"] = payload.query_rewrite_max_attempts

    if payload.kb_retrieval_n_results is not None:
        s.__dict__["kb_retrieval_n_results"] = payload.kb_retrieval_n_results
        changed["kb_retrieval_n_results"] = payload.kb_retrieval_n_results

    if payload.debug is not None:
        s.__dict__["debug"] = payload.debug
        changed["debug"] = payload.debug

    return {"updated": changed, "message": "Settings updated for current process lifetime."}
