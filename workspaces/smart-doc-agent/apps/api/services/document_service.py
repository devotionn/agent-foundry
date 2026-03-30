"""
Document service: orchestrates upload → parse → chunk → embed → index → persist.
"""

from __future__ import annotations

import asyncio
import time
import uuid
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from core.config import settings
from core.logging import get_logger
from core.security import safe_filename, validate_upload_file
from db.models import Document
from db.repository import DocumentRepository
from rag.chunker import chunk_text
from rag.embeddings import get_embedding_provider
from rag.parser import parse_document
from rag.vectorstore import get_vector_store

logger = get_logger(__name__)


async def upload_and_ingest(
    *,
    file_content: bytes,
    original_filename: str,
    knowledge_base_id: str,
    db: AsyncSession,
) -> Document:
    """
    Save the file, create a DB record, and kick off async ingestion.

    Returns the Document record with status="pending" immediately; ingestion
    runs in a background task so the HTTP response is fast.
    """
    repo = DocumentRepository(db)

    # Determine save path
    safe_name = safe_filename(original_filename)
    dest_dir = Path(settings.UPLOAD_DIR) / knowledge_base_id
    dest_dir.mkdir(parents=True, exist_ok=True)
    unique_name = f"{uuid.uuid4().hex}_{safe_name}"
    file_path = dest_dir / unique_name

    # Write to disk
    file_path.write_bytes(file_content)

    # Create DB record
    doc = await repo.create(
        filename=original_filename,
        file_path=str(file_path),
        file_size=len(file_content),
        knowledge_base_id=knowledge_base_id,
    )
    doc_id = doc.id  # capture before session might expire
    await db.commit()
    await db.refresh(doc)

    logger.info("document_uploaded", doc_id=doc_id, filename=original_filename)

    # Fire-and-forget ingestion — don't await so the endpoint returns fast
    asyncio.create_task(
        _ingest_document(
            doc_id=doc_id,
            file_path=str(file_path),
            original_filename=original_filename,
            knowledge_base_id=knowledge_base_id,
        ),
        name=f"ingest_{doc_id}",
    )

    return doc


async def _ingest_document(
    *,
    doc_id: str,
    file_path: str,
    original_filename: str,
    knowledge_base_id: str,
) -> None:
    """Background task: parse → chunk → embed → index, then update DB status."""
    from db.base import async_session_factory

    t0 = time.monotonic()
    async with async_session_factory() as session:
        repo = DocumentRepository(session)
        try:
            await repo.update_status(doc_id, "processing")
            await session.commit()

            # 1. Parse
            text = await parse_document(file_path, original_filename)

            # 2. Chunk
            chunks = chunk_text(text)
            if not chunks:
                raise ValueError("No chunks produced from document.")

            # 3. Embed
            provider = get_embedding_provider()
            chunk_texts = [c.text for c in chunks]
            embeddings = await provider.embed_texts(chunk_texts)

            # 4. Upsert into vector store
            store = get_vector_store()
            await store.upsert(
                doc_id=doc_id,
                chunks=chunk_texts,
                embeddings=embeddings,
                filename=original_filename,
                knowledge_base_id=knowledge_base_id,
                char_offsets=[c.char_offset for c in chunks],
            )

            # 5. Mark ready
            elapsed_ms = int((time.monotonic() - t0) * 1000)
            await repo.update_status(doc_id, "ready", chunk_count=len(chunks))
            await session.commit()

            logger.info(
                "document_ingestion_complete",
                doc_id=doc_id,
                chunks=len(chunks),
                elapsed_ms=elapsed_ms,
            )

        except Exception as exc:
            logger.error(
                "document_ingestion_failed",
                doc_id=doc_id,
                error=str(exc),
            )
            try:
                await repo.update_status(doc_id, "error", error_message=str(exc))
                await session.commit()
            except Exception:
                pass


async def delete_document(
    doc_id: str,
    knowledge_base_id: str,
    db: AsyncSession,
) -> None:
    """Delete a document from DB and vector store."""
    repo = DocumentRepository(db)
    doc = await repo.get_by_id(doc_id)

    # Remove from vector store
    store = get_vector_store()
    await store.delete_by_doc_id(doc_id, knowledge_base_id)

    # Remove file from disk (best-effort)
    try:
        Path(doc.file_path).unlink(missing_ok=True)
    except Exception:
        pass

    await repo.delete(doc_id)
    logger.info("document_deleted", doc_id=doc_id)
