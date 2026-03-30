"""
FastAPI dependencies: DB session, current user, pagination, role enforcement.
"""
from typing import AsyncGenerator, Callable

from fastapi import Depends, Header, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_session_factory


# ── Database Session ──────────────────────────────────────

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Yield a DB session; auto-close after request."""
    factory = get_session_factory()
    async with factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


# ── Auth ──────────────────────────────────────────────────

async def get_current_user(
    x_api_key: str | None = Header(None, alias="X-API-Key"),
    db: AsyncSession = Depends(get_db),
):
    """Resolve API key → User row.  Raises 401 if invalid or missing."""
    from auth import resolve_api_key
    if x_api_key is None:
        raise HTTPException(status_code=401, detail={"error": "UNAUTHORIZED", "message": "Invalid or missing API key."})
    user = await resolve_api_key(x_api_key, db)
    if user is None:
        raise HTTPException(status_code=401, detail={"error": "UNAUTHORIZED", "message": "Invalid or missing API key."})
    return user


async def get_actor_label(current_user=Depends(get_current_user)) -> str:
    """Return the actor label string for audit events."""
    from auth import make_actor_label
    return make_actor_label(current_user)


def require_role(*allowed_roles: str) -> Callable:
    """Factory: returns a dependency that enforces role membership."""
    async def dependency(current_user=Depends(get_current_user)):
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=403,
                detail={
                    "error": "FORBIDDEN",
                    "message": f"Role '{current_user.role}' is not permitted for this operation.",
                },
            )
        return current_user
    return dependency


# ── Pagination ─────────────────────────────────────────────────────────────────

class PaginationParams:
    """Offset-based pagination. Matches API contract: ?offset=0&limit=25."""
    def __init__(self, offset: int = 0, limit: int = 25):
        if offset < 0:
            raise HTTPException(status_code=422, detail="offset must be >= 0")
        if limit < 1 or limit > 200:
            raise HTTPException(status_code=422, detail="limit must be between 1 and 200")
        self.offset = offset
        self.limit = limit
