"""FastAPI dependency providers."""
from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.database import get_session_factory


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Yield an AsyncSession wrapped in a transaction.

    Commits on normal exit, rolls back on any exception.
    """
    factory = get_session_factory()
    async with factory() as session:
        async with session.begin():
            yield session
