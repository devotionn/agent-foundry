"""Knowledge router — KB source + document management. Phase 3."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from deps import get_current_user, get_db, require_role
from schemas.knowledge import (
    ChunkResult,
    DocumentCreate,
    DocumentResponse,
    SearchRequest,
    SourceCreate,
    SourceResponse,
)
from services.knowledge_service import KnowledgeService

router = APIRouter()


# ── Sources ──────────────────────────────────────────────────────────────────

@router.get("/knowledge/sources", response_model=list[SourceResponse])
async def list_sources(
    db: AsyncSession = Depends(get_db),
    _current_user=Depends(get_current_user),
) -> list[SourceResponse]:
    """List all active knowledge sources."""
    svc = KnowledgeService(db)
    sources = await svc.list_sources()
    return [SourceResponse.model_validate(s) for s in sources]


@router.post("/knowledge/sources", status_code=201, response_model=SourceResponse)
async def create_source(
    payload: SourceCreate,
    db: AsyncSession = Depends(get_db),
    _current_user=Depends(require_role("admin")),
) -> SourceResponse:
    """Create a new knowledge domain source. Requires admin role."""
    svc = KnowledgeService(db)
    source = await svc.create_source(
        name=payload.name,
        domain=payload.domain,
        description=payload.description,
    )
    return SourceResponse.model_validate(source)


@router.get("/knowledge/sources/{source_id}", response_model=SourceResponse)
async def get_source(
    source_id: str,
    db: AsyncSession = Depends(get_db),
    _current_user=Depends(get_current_user),
) -> SourceResponse:
    """Get a single knowledge source by ID."""
    svc = KnowledgeService(db)
    source = await svc.get_source(source_id)
    return SourceResponse.model_validate(source)


# ── Documents ────────────────────────────────────────────────────────────────

@router.post(
    "/knowledge/sources/{source_id}/documents",
    status_code=202,
    response_model=DocumentResponse,
)
async def upload_document(
    source_id: str,
    payload: DocumentCreate,
    db: AsyncSession = Depends(get_db),
    _current_user=Depends(require_role("admin")),
) -> DocumentResponse:
    """
    Ingest a document into a knowledge source.
    Returns 202 immediately; a durable INGEST job is enqueued for the worker.
    Idempotent: re-uploading identical content returns the existing document.
    """
    svc = KnowledgeService(db)
    doc = await svc.ingest_document(
        source_id=source_id,
        title=payload.title,
        content=payload.content,
    )
    return DocumentResponse.model_validate(doc)


@router.get(
    "/knowledge/sources/{source_id}/documents",
    response_model=list[DocumentResponse],
)
async def list_documents(
    source_id: str,
    db: AsyncSession = Depends(get_db),
    _current_user=Depends(get_current_user),
) -> list[DocumentResponse]:
    """List all documents for a knowledge source."""
    svc = KnowledgeService(db)
    docs = await svc.list_documents(source_id)
    return [DocumentResponse.model_validate(d) for d in docs]


# ── Search ───────────────────────────────────────────────────────────────────

@router.post("/knowledge/search", response_model=list[ChunkResult])
async def search_knowledge(
    payload: SearchRequest,
    db: AsyncSession = Depends(get_db),
    _current_user=Depends(get_current_user),
) -> list[ChunkResult]:
    """
    Search the knowledge base.
    Useful for testing retrieval quality before agent runs.
    """
    svc = KnowledgeService(db)
    chunks = await svc.search(
        query=payload.query,
        domain=payload.domain,
        n_results=payload.n_results,
    )
    return [
        ChunkResult(
            id=c.id,
            content=c.content,
            source=c.source,
            doc_id=c.doc_id,
            chunk_index=c.chunk_index,
            similarity=c.similarity,
        )
        for c in chunks
    ]
