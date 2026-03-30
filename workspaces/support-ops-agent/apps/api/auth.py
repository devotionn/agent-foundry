"""
API Key authentication and actor label generation.
"""
import hashlib

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


def _hash_key(api_key: str) -> str:
    return hashlib.sha256(api_key.encode()).hexdigest()


async def resolve_api_key(api_key: str, db: AsyncSession):
    """Return User if api_key is valid and active, else None."""
    # Import here to avoid circular imports at module load time
    from models.user import User

    key_hash = _hash_key(api_key)
    result = await db.execute(
        select(User).where(User.api_key_hash == key_hash, User.is_active == True)  # noqa: E712
    )
    return result.scalar_one_or_none()


def make_actor_label(user) -> str:
    """Return audit-safe actor label, e.g. 'operator:a3b4'."""
    if user is None:
        return "system"
    # Use first 4 chars of the key hash stored in DB as a short identifier
    prefix = (user.api_key_hash or "")[:4]
    return f"{user.role}:{prefix}"
