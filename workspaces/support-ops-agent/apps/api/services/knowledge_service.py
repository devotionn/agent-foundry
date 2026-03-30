"""
KnowledgeService — manages KB sources, documents, and background ingest.
Phase 3 implementation.
"""
from __future__ import annotations

import hashlib
import logging
import re
import uuid
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from models.knowledge import KnowledgeDocument, KnowledgeSource
from repositories.job_repo import JobRepository
from repositories.knowledge_repo import KnowledgeRepository

log = logging.getLogger(__name__)

VALID_DOMAINS = frozenset({"billing", "technical", "account", "shipping", "general"})
CHUNK_SIZE = 800      # characters per chunk
CHUNK_OVERLAP = 120   # overlap between consecutive chunks

_HEADING_RE = re.compile(r'^(#{1,3})\s+(.+)$', re.MULTILINE)
_SENT_SPLIT_RE = re.compile(r'(?<=[.!?])\s+')


def _last_overlap(buf: str, overlap: int) -> str:
    """Return the tail of *buf* that will seed the next chunk.

    Tries to end at a sentence boundary so the overlap text is coherent.
    """
    if not buf or overlap <= 0:
        return ""
    tail = buf[-(overlap * 2):] if len(buf) > overlap * 2 else buf
    sents = _SENT_SPLIT_RE.split(tail)
    acc = ""
    for s in reversed(sents):
        candidate = (s + " " + acc).strip()
        if len(candidate) <= overlap:
            acc = candidate
        else:
            break
    return acc or buf[-overlap:]


def _chunk_text(text: str, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """Split text into semantically coherent chunks.

    Priority order:
    1. Markdown headings (# / ## / ###) → section boundary; heading carried as
       leading context in every chunk derived from that section.
    2. Double-newline paragraph breaks → paragraph boundary.
    3. Sentence endings (.  !  ?) → sentence boundary within an oversized paragraph.
    4. Hard split at *chunk_size* as last resort.

    Advantages over a plain character-count split:
    - Never cuts across a document section heading.
    - Heading text is repeated as context prefix so each chunk is self-contained.
    - Overlap uses complete sentences instead of raw character slices.
    - Short fragments (< 20 chars) are dropped.
    """
    # Split at heading boundaries → list[(heading_text, section_body)]
    sections: list[tuple[str, str]] = []
    positions = [
        (m.start(), m.group(2).strip(), m.end())
        for m in _HEADING_RE.finditer(text)
    ]
    if not positions:
        sections = [("", text)]
    else:
        if positions[0][0] > 0:
            sections.append(("", text[: positions[0][0]]))
        for i, (start, heading, end) in enumerate(positions):
            body_end = positions[i + 1][0] if i + 1 < len(positions) else len(text)
            sections.append((heading, text[end:body_end]))

    chunks: list[str] = []

    for heading, body in sections:
        paras = [p.strip() for p in body.split("\n\n") if p.strip()]
        if not paras:
            if heading:
                chunks.append(heading)
            continue

        current = heading  # seed each section chunk with the heading as context

        for para in paras:
            candidate = (current + "\n\n" + para).strip() if current else para
            if len(candidate) <= chunk_size:
                current = candidate
                continue

            # Flush current buffer
            if current:
                chunks.append(current)
            tail = _last_overlap(current, overlap)

            # Para itself may be oversized → sentence-split it
            sentences = [s.strip() for s in _SENT_SPLIT_RE.split(para) if s.strip()]
            if not sentences:
                sentences = [para]

            ctx = (heading + " " + tail).strip() if (heading or tail) else ""
            for sent in sentences:
                candidate = (ctx + " " + sent).strip() if ctx else sent
                if len(candidate) <= chunk_size:
                    ctx = candidate
                else:
                    if ctx:
                        chunks.append(ctx)
                    # Hard-split the single oversized sentence
                    for k in range(0, len(sent), chunk_size - max(overlap, 0)):
                        chunks.append(sent[k: k + chunk_size])
                    ctx = heading  # reset context to just heading

            current = ctx

        if current:
            chunks.append(current)

    return [c for c in chunks if len(c.strip()) >= 20]


async def _get_embeddings(texts: list[str]) -> list[list[float]] | None:
    """Batch-embed texts via DashScope. Returns None if unavailable."""
    try:
        from config import get_settings as _gs
        api_key = _gs().dashscope_api_key
    except Exception:
        import os
        api_key = os.getenv("DASHSCOPE_API_KEY", "")
    if not api_key or api_key.startswith("test"):
        return None

    try:
        import httpx
        try:
            from config import get_settings
            settings = get_settings()
            model = settings.embedding_model
            base_url = settings.dashscope_base_url
        except Exception:
            model = "text-embedding-v1"
            base_url = "https://dashscope.aliyuncs.com/compatible-mode/v1"

        # DashScope has a batch limit — process in groups of 25
        all_embeddings: list[list[float]] = []
        batch_size = 25
        async with httpx.AsyncClient(timeout=60.0) as client:
            for i in range(0, len(texts), batch_size):
                batch = texts[i : i + batch_size]
                resp = await client.post(
                    f"{base_url}/embeddings",
                    headers={"Authorization": f"Bearer {api_key}"},
                    json={"model": model, "input": [t[:2000] for t in batch]},
                )
                if resp.status_code == 200:
                    data = resp.json()
                    sorted_items = sorted(data["data"], key=lambda x: x["index"])
                    all_embeddings.extend(item["embedding"] for item in sorted_items)
                else:
                    log.warning("Embedding batch %d: HTTP %s", i, resp.status_code)
                    return None

        return all_embeddings
    except Exception as exc:
        log.warning("_get_embeddings failed: %s", exc)
        return None


class KnowledgeService:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db
        self._repo = KnowledgeRepository(db)
        self._job_repo = JobRepository(db)

    async def create_source(
        self,
        name: str,
        domain: str,
        description: str | None = None,
    ) -> KnowledgeSource:
        if domain not in VALID_DOMAINS:
            raise HTTPException(
                status_code=422,
                detail={
                    "error": "INVALID_DOMAIN",
                    "message": f"domain must be one of {sorted(VALID_DOMAINS)}",
                },
            )
        source = KnowledgeSource(
            id=str(uuid.uuid4()),
            name=name,
            domain=domain,
            description=description,
        )
        await self._repo.create_source(source)
        # No explicit commit here — deps.get_db commits after the request completes.
        return source

    async def get_source(self, source_id: str) -> KnowledgeSource:
        src = await self._repo.get_source(source_id)
        if src is None:
            raise HTTPException(
                status_code=404,
                detail={"error": "NOT_FOUND", "message": f"Source {source_id} not found"},
            )
        return src

    async def list_sources(self) -> list[KnowledgeSource]:
        return await self._repo.list_sources()

    async def ingest_document(
        self,
        source_id: str,
        title: str,
        content: str,
    ) -> KnowledgeDocument:
        """Validate, create DB record, and enqueue a durable INGEST job.

        Idempotent by content hash.  The job is committed atomically with the
        document record at end-of-request, so the worker always sees a committed
        document row when it picks up the job.
        """
        source = await self._repo.get_source(source_id)
        if source is None:
            raise HTTPException(
                status_code=404,
                detail={"error": "NOT_FOUND", "message": f"Source {source_id} not found"},
            )

        content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()

        # Idempotency: return existing document if same content was already ingested
        existing = await self._repo.get_document_by_hash(content_hash)
        if existing is not None:
            log.info("Document with hash %s already indexed as %s", content_hash[:12], existing.id)
            return existing

        doc = KnowledgeDocument(
            id=str(uuid.uuid4()),
            source_id=source_id,
            title=title,
            content_hash=content_hash,
            status="PENDING",
        )
        await self._repo.create_document(doc)
        await self._db.flush()

        # Enqueue durable INGEST job — committed atomically with the document row.
        # The worker can only see the document row after this transaction commits,
        # so no explicit pre-commit is needed.
        await self._job_repo.enqueue(
            job_type="INGEST",
            payload={
                "doc_id": doc.id,
                "content": content,
                "source_id": source_id,
                "domain": source.domain,
                "title": title,
            },
            idempotency_key=f"ingest:{doc.id}",
        )
        return doc

    async def list_documents(self, source_id: str) -> list[KnowledgeDocument]:
        source = await self._repo.get_source(source_id)
        if source is None:
            raise HTTPException(
                status_code=404,
                detail={"error": "NOT_FOUND", "message": f"Source {source_id} not found"},
            )
        return await self._repo.list_documents(source_id)

    async def search(
        self,
        query: str,
        domain: str | None = None,
        n_results: int = 6,
    ) -> list:
        """Search the knowledge base. Returns list[Chunk]."""
        from retrieval.search import search_kb
        metadata_filter: dict | None = {"domain": domain} if domain else None
        return await search_kb(query=query, n_results=n_results, metadata_filter=metadata_filter)


async def _background_ingest(
    doc_id: str,
    content: str,
    source_id: str,
    domain: str,
    title: str,
) -> None:
    """
    Background task: chunk content, embed, upsert to ChromaDB, update document status.
    Runs outside the HTTP request lifecycle.
    """
    log.info("Background ingest started doc=%s source=%s", doc_id, source_id)

    from database import get_session_factory

    factory = get_session_factory()
    async with factory() as db:
        repo = KnowledgeRepository(db)
        try:
            await repo.update_document_status(doc_id, "INDEXING")
            await db.commit()

            raw_chunks = _chunk_text(content)
            if not raw_chunks:
                raise ValueError("Document produced zero chunks after splitting")

            log.info("Ingest: %d chunks for doc=%s", len(raw_chunks), doc_id)

            embeddings = await _get_embeddings(raw_chunks)

            from retrieval.client import ingest_chunks

            chroma_records: list[dict] = []
            for i, chunk_text in enumerate(raw_chunks):
                chunk_id = f"{doc_id}::{i}"
                first_line = chunk_text.split("\n")[0].strip()
                # A chunk that starts with its heading is self-contained (section chunk)
                chunk_type = "section" if first_line and not first_line.startswith("#") and len(first_line) < 120 and i == 0 else "paragraph"
                if _HEADING_RE.match(first_line):
                    chunk_type = "section"
                rec: dict = {
                    "id": chunk_id,
                    "content": chunk_text,
                    "metadata": {
                        "doc_id": doc_id,
                        "source_id": source_id,
                        "domain": domain,
                        "source": title,
                        "chunk_index": i,
                        "chunk_type": chunk_type,
                    },
                }
                if embeddings and i < len(embeddings):
                    rec["embedding"] = embeddings[i]
                chroma_records.append(rec)

            ingest_chunks(chroma_records)

            await repo.update_document_status(doc_id, "INDEXED", chunk_count=len(raw_chunks))
            await db.commit()
            log.info("Ingest complete doc=%s chunks=%d", doc_id, len(raw_chunks))

        except Exception as exc:
            log.error("Ingest failed doc=%s: %s", doc_id, exc, exc_info=True)
            try:
                await repo.update_document_status(doc_id, "FAILED", error=str(exc)[:500])
                await db.commit()
            except Exception:
                pass
