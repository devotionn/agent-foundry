"""
Health check endpoints.
"""

from __future__ import annotations

from fastapi import APIRouter

from core.config import settings

router = APIRouter(tags=["health"])


@router.get("/health", summary="Liveness check")
async def health() -> dict:
    return {
        "status": "ok",
        "version": settings.VERSION,
        "embedding_provider": settings.EMBEDDING_PROVIDER,
    }
