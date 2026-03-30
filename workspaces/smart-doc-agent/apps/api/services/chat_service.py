"""
Chat service: session management and message CRUD.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from db.models import ChatMessage, ChatSession
from db.repository import ChatRepository


async def create_session(
    *,
    knowledge_base_id: str,
    title: str,
    db: AsyncSession,
) -> ChatSession:
    repo = ChatRepository(db)
    return await repo.create_session(knowledge_base_id=knowledge_base_id, title=title)


async def list_sessions(
    knowledge_base_id: str,
    db: AsyncSession,
) -> list[ChatSession]:
    repo = ChatRepository(db)
    return await repo.list_sessions(knowledge_base_id)


async def get_session_with_messages(
    session_id: str,
    db: AsyncSession,
) -> ChatSession:
    repo = ChatRepository(db)
    return await repo.get_session_with_messages(session_id)


async def delete_session(
    session_id: str,
    db: AsyncSession,
) -> None:
    repo = ChatRepository(db)
    await repo.delete_session(session_id)


async def save_turn(
    *,
    session_id: str,
    user_content: str,
    assistant_content: str,
    citations: list,
    is_grounded: bool,
    latency_ms: int,
    db: AsyncSession,
) -> tuple[ChatMessage, ChatMessage]:
    """Persist one user + one assistant message in a single transaction."""
    repo = ChatRepository(db)
    user_msg = await repo.add_message(
        session_id=session_id,
        role="user",
        content=user_content,
    )
    assistant_msg = await repo.add_message(
        session_id=session_id,
        role="assistant",
        content=assistant_content,
        citations=citations,
        is_grounded=is_grounded,
        latency_ms=latency_ms,
    )
    return user_msg, assistant_msg
