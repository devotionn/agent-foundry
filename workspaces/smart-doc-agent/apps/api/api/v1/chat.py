"""
Chat session and message endpoints.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from core.security import sanitize_query
from db.base import get_session
from models.chat import (
    CreateSessionRequest,
    MessageResponse,
    SendMessageRequest,
    SendMessageResponse,
    SessionListResponse,
    SessionResponse,
)
from services.chat_service import (
    create_session,
    delete_session,
    get_session_with_messages,
    list_sessions,
)
from services.rag_service import answer_query

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post(
    "/sessions",
    response_model=SessionResponse,
    status_code=201,
    summary="Create a chat session",
)
async def create_chat_session(
    body: CreateSessionRequest,
    db: AsyncSession = Depends(get_session),
) -> SessionResponse:
    sess = await create_session(
        knowledge_base_id=body.knowledge_base_id,
        title=body.title,
        db=db,
    )
    return SessionResponse(
        id=sess.id,
        knowledge_base_id=sess.knowledge_base_id,
        title=sess.title,
        created_at=sess.created_at,
        messages=[],
    )


@router.get(
    "/sessions",
    response_model=SessionListResponse,
    summary="List chat sessions",
)
async def list_chat_sessions(
    knowledge_base_id: str = "default",
    db: AsyncSession = Depends(get_session),
) -> SessionListResponse:
    sessions = await list_sessions(knowledge_base_id, db)
    return SessionListResponse(
        data=[
            SessionResponse(
                id=s.id,
                knowledge_base_id=s.knowledge_base_id,
                title=s.title,
                created_at=s.created_at,
                messages=[],
            )
            for s in sessions
        ],
        total=len(sessions),
    )


@router.get(
    "/sessions/{session_id}",
    response_model=SessionResponse,
    summary="Get session with message history",
)
async def get_chat_session(
    session_id: str,
    db: AsyncSession = Depends(get_session),
) -> SessionResponse:
    sess = await get_session_with_messages(session_id, db)
    return SessionResponse(
        id=sess.id,
        knowledge_base_id=sess.knowledge_base_id,
        title=sess.title,
        created_at=sess.created_at,
        messages=[
            MessageResponse(
                id=m.id,
                session_id=m.session_id,
                role=m.role,
                content=m.content,
                citations=m.citations or [],
                is_grounded=m.is_grounded,
                latency_ms=m.latency_ms,
                created_at=m.created_at,
            )
            for m in sess.messages
        ],
    )


@router.delete(
    "/sessions/{session_id}",
    summary="Delete a chat session",
)
async def delete_chat_session(
    session_id: str,
    db: AsyncSession = Depends(get_session),
) -> dict:
    await delete_session(session_id, db)
    return {"message": f"Session {session_id} deleted."}


@router.post(
    "/sessions/{session_id}/messages",
    response_model=SendMessageResponse,
    summary="Send a message and receive an AI answer",
)
async def send_message(
    session_id: str,
    body: SendMessageRequest,
    db: AsyncSession = Depends(get_session),
) -> SendMessageResponse:
    # Sanitize user input before passing to LLM
    clean_query = sanitize_query(body.content)

    # Fetch session to get knowledge_base_id
    sess = await get_session_with_messages(session_id, db)

    user_msg, assistant_msg = await answer_query(
        session_id=session_id,
        knowledge_base_id=sess.knowledge_base_id,
        query=clean_query,
        db=db,
    )

    def _to_msg_response(m) -> MessageResponse:
        return MessageResponse(
            id=m.id,
            session_id=m.session_id,
            role=m.role,
            content=m.content,
            citations=m.citations or [],
            is_grounded=m.is_grounded,
            latency_ms=m.latency_ms,
            created_at=m.created_at,
        )

    return SendMessageResponse(
        user_message=_to_msg_response(user_msg),
        assistant_message=_to_msg_response(assistant_msg),
    )
