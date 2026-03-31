"""Health check router."""
from fastapi import APIRouter

router = APIRouter()


@router.get("/healthz")
async def healthz() -> dict[str, str]:
    return {
        "status": "ok",
        "service": "research-ops-agent",
        "phase": "1-backend-skeleton",
    }
