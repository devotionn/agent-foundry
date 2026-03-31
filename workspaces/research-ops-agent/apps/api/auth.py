"""API key role-based auth dependency factories.

Auth is DISABLED (no-op) when all three key lists are empty, which is the
default for local development and tests.  This keeps the test suite runnable
without any configuration changes.

Usage
-----
    from apps.api.auth import require_reviewer

    @router.post("/runs/{id}/review")
    async def submit_review(..., _: None = Depends(require_reviewer)):
        ...

Roles
-----
admin    — full access including admin endpoints
analyst  — can create tasks and read everything
reviewer — can submit review actions

An admin key grants access to all roles (i.e. admin ⊇ reviewer ⊇ analyst).
"""
from __future__ import annotations

from functools import lru_cache

from fastapi import Depends, HTTPException, Request, status

from apps.api.config import get_settings

# ── Key sets ─────────────────────────────────────────────────────────────────


@lru_cache(maxsize=1)
def _admin_keys() -> frozenset[str]:
    raw = get_settings().admin_api_keys
    return frozenset(k.strip() for k in raw.split(",") if k.strip())


@lru_cache(maxsize=1)
def _analyst_keys() -> frozenset[str]:
    raw = get_settings().analyst_api_keys
    return frozenset(k.strip() for k in raw.split(",") if k.strip())


@lru_cache(maxsize=1)
def _reviewer_keys() -> frozenset[str]:
    raw = get_settings().reviewer_api_keys
    return frozenset(k.strip() for k in raw.split(",") if k.strip())


def _auth_enabled() -> bool:
    """Return True only when at least one key set is non-empty."""
    return bool(_admin_keys() or _analyst_keys() or _reviewer_keys())


# ── Role resolver ─────────────────────────────────────────────────────────────


def get_role_for_key(api_key: str | None) -> str | None:
    """Return the highest role for *api_key*, or None if not recognised.

    Priority: admin > reviewer > analyst.
    When auth is disabled always returns "admin" so no gate fires.
    """
    if not _auth_enabled():
        return "admin"
    if api_key is None:
        return None
    if api_key in _admin_keys():
        return "admin"
    if api_key in _reviewer_keys():
        return "reviewer"
    if api_key in _analyst_keys():
        return "analyst"
    return None


# ── Dependency factories ──────────────────────────────────────────────────────


def _make_role_dep(required_role: str):
    """Return a FastAPI dependency that enforces *required_role*.

    The hierarchy is: admin > reviewer > analyst.
    An admin key passes all checks; a reviewer key passes reviewer + analyst.

    HTTP status semantics:
      401 UNAUTHORIZED — header missing or key not recognised (not authenticated)
      403 FORBIDDEN    — key recognised but role is too low (authenticated but not authorised)
    """
    _HIERARCHY = {"admin": 3, "reviewer": 2, "analyst": 1}
    min_level = _HIERARCHY[required_role]

    async def _check(request: Request) -> None:
        if not _auth_enabled():
            return None  # auth disabled — open access

        settings = get_settings()
        api_key = request.headers.get(settings.api_key_header)

        # Missing header → 401 (not authenticated)
        if api_key is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={
                    "error": "UNAUTHORIZED",
                    "message": (
                        f"{settings.api_key_header} header is required. "
                        "Set an API key in the Operator Console to continue."
                    ),
                },
                headers={"WWW-Authenticate": "ApiKey"},
            )

        role = get_role_for_key(api_key)

        # Unrecognised key → 401 (not authenticated)
        if role is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={
                    "error": "UNAUTHORIZED",
                    "message": "Invalid or unrecognized API key.",
                },
                headers={"WWW-Authenticate": "ApiKey"},
            )

        # Recognised key but insufficient role → 403 (authenticated, not authorised)
        if _HIERARCHY.get(role, 0) < min_level:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "error": "FORBIDDEN",
                    "message": (
                        f"This endpoint requires the '{required_role}' role "
                        f"(your key has role: '{role}')."
                    ),
                },
            )

    return _check


require_analyst = Depends(_make_role_dep("analyst"))
require_reviewer = Depends(_make_role_dep("reviewer"))
require_admin = Depends(_make_role_dep("admin"))
