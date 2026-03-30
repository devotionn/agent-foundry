"""
Async CRUD repositories — thin data-access layer over SQLAlchemy models.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from core.exceptions import DocNotFoundError, SessionNotFoundError
from db.models import ChatMessage, ChatSession, Document


# ── Document ───────────────────────────────────────────────────────────────────

class DocumentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self,
        *,
        filename: str,
        file_path: str,
        file_size: int,
        knowledge_base_id: str = "default",
    ) -> Document:
        doc = Document(
            filename=filename,
            file_path=file_path,
            file_size=file_size,
            knowledge_base_id=knowledge_base_id,
            status="pending",
        )
        self._session.add(doc)
        await self._session.flush()
        return doc

    async def get_by_id(self, doc_id: str) -> Document:
        result = await self._session.get(Document, doc_id)
        if result is None:
            raise DocNotFoundError(f"Document '{doc_id}' not found.")
        return result

    async def list_by_kb(self, knowledge_base_id: str = "default") -> list[Document]:
        stmt = (
            select(Document)
            .where(Document.knowledge_base_id == knowledge_base_id)
            .order_by(Document.created_at.desc())
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def update_status(
        self,
        doc_id: str,
        status: str,
        chunk_count: int = 0,
        error_message: str | None = None,
    ) -> Document:
        doc = await self.get_by_id(doc_id)
        doc.status = status
        doc.chunk_count = chunk_count
        if error_message is not None:
            doc.error_message = error_message
        await self._session.flush()
        return doc

    async def delete(self, doc_id: str) -> None:
        doc = await self.get_by_id(doc_id)
        await self._session.delete(doc)
        await self._session.flush()


# ── Chat ───────────────────────────────────────────────────────────────────────

class ChatRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_session(
        self, *, knowledge_base_id: str = "default", title: str = "New Chat"
    ) -> ChatSession:
        sess = ChatSession(knowledge_base_id=knowledge_base_id, title=title)
        self._session.add(sess)
        await self._session.flush()
        return sess

    async def get_session(self, session_id: str) -> ChatSession:
        result = await self._session.get(ChatSession, session_id)
        if result is None:
            raise SessionNotFoundError(f"Session '{session_id}' not found.")
        return result

    async def get_session_with_messages(self, session_id: str) -> ChatSession:
        stmt = (
            select(ChatSession)
            .where(ChatSession.id == session_id)
            .options(selectinload(ChatSession.messages))
        )
        result = await self._session.execute(stmt)
        chat_session = result.scalar_one_or_none()
        if chat_session is None:
            raise SessionNotFoundError(f"Session '{session_id}' not found.")
        return chat_session

    async def list_sessions(self, knowledge_base_id: str = "default") -> list[ChatSession]:
        stmt = (
            select(ChatSession)
            .where(ChatSession.knowledge_base_id == knowledge_base_id)
            .order_by(ChatSession.created_at.desc())
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def add_message(
        self,
        *,
        session_id: str,
        role: str,
        content: str,
        citations: list | None = None,
        is_grounded: bool = False,
        latency_ms: int | None = None,
    ) -> ChatMessage:
        # Verify session exists
        await self.get_session(session_id)
        msg = ChatMessage(
            session_id=session_id,
            role=role,
            content=content,
            citations=citations or [],
            is_grounded=is_grounded,
            latency_ms=latency_ms,
        )
        self._session.add(msg)
        await self._session.flush()
        return msg

    async def delete_session(self, session_id: str) -> None:
        sess = await self.get_session(session_id)
        await self._session.delete(sess)
        await self._session.flush()
