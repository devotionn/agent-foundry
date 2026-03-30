"""
RAG service: bridges HTTP layer → LangGraph agent workflow.
"""

from __future__ import annotations

import time

from sqlalchemy.ext.asyncio import AsyncSession

from agent.workflow import AgentState, Citation, get_workflow
from core.logging import get_logger
from db.models import ChatMessage
from db.repository import ChatRepository
from services.chat_service import save_turn

logger = get_logger(__name__)


async def answer_query(
    *,
    session_id: str,
    knowledge_base_id: str,
    query: str,
    db: AsyncSession,
) -> tuple[ChatMessage, ChatMessage]:
    """
    Run the RAG workflow for one user turn.

    1. Load conversation history from DB.
    2. Invoke the LangGraph workflow.
    3. Persist the user + assistant messages.
    4. Return persisted message objects.
    """
    # Load history for context window
    repo = ChatRepository(db)
    session = await repo.get_session_with_messages(session_id)
    history = [
        {"role": msg.role, "content": msg.content}
        for msg in session.messages[-(12):]  # last 12 msgs = 6 turns
    ]

    t0 = time.monotonic()

    # Run workflow
    workflow = get_workflow()
    state = AgentState(
        session_id=session_id,
        query=query,
        knowledge_base_id=knowledge_base_id,
        history=history,
    )

    raw = await workflow.ainvoke(state)
    # LangGraph returns AddableValuesDict, not AgentState; reconstruct typed state
    if not isinstance(raw, AgentState):
        result = AgentState(**raw)
    else:
        result = raw

    latency_ms = int((time.monotonic() - t0) * 1000)
    result.latency_ms = latency_ms

    # Serialise citations for DB storage
    citations_dicts = [
        {
            "doc_id": c.doc_id,
            "filename": c.filename,
            "excerpt": c.excerpt,
            "chunk_index": c.chunk_index,
            "score": c.score,
        }
        for c in result.citations
    ]

    logger.info(
        "rag_service_complete",
        session_id=session_id,
        latency_ms=latency_ms,
        is_grounded=result.is_grounded,
        citations=len(citations_dicts),
    )

    user_msg, assistant_msg = await save_turn(
        session_id=session_id,
        user_content=query,
        assistant_content=result.answer,
        citations=citations_dicts,
        is_grounded=result.is_grounded,
        latency_ms=latency_ms,
        db=db,
    )

    return user_msg, assistant_msg
