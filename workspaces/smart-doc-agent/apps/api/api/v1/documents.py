"""
Document upload, list, and delete endpoints.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from core.security import validate_upload_file
from db.base import get_session
from db.repository import DocumentRepository
from models.document import DeleteResponse, DocumentListResponse, DocumentResponse, UploadResponse
from services.document_service import delete_document, upload_and_ingest

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post(
    "/upload",
    response_model=UploadResponse,
    status_code=201,
    summary="Upload a document for ingestion",
)
async def upload_document(
    file: UploadFile,
    knowledge_base_id: str = Query(default="default", max_length=128),
    db: AsyncSession = Depends(get_session),
) -> UploadResponse:
    content = await validate_upload_file(file)
    doc = await upload_and_ingest(
        file_content=content,
        original_filename=file.filename or "document",
        knowledge_base_id=knowledge_base_id,
        db=db,
    )
    return UploadResponse(data=DocumentResponse.model_validate(doc))


@router.get(
    "",
    response_model=DocumentListResponse,
    summary="List documents in a knowledge base",
)
async def list_documents(
    knowledge_base_id: str = Query(default="default"),
    db: AsyncSession = Depends(get_session),
) -> DocumentListResponse:
    repo = DocumentRepository(db)
    docs = await repo.list_by_kb(knowledge_base_id)
    return DocumentListResponse(
        data=[DocumentResponse.model_validate(d) for d in docs],
        total=len(docs),
    )


@router.get(
    "/{doc_id}",
    response_model=DocumentResponse,
    summary="Get document details",
)
async def get_document(
    doc_id: str,
    db: AsyncSession = Depends(get_session),
) -> DocumentResponse:
    repo = DocumentRepository(db)
    doc = await repo.get_by_id(doc_id)
    return DocumentResponse.model_validate(doc)


@router.delete(
    "/{doc_id}",
    response_model=DeleteResponse,
    summary="Delete a document and its vectors",
)
async def remove_document(
    doc_id: str,
    knowledge_base_id: str = Query(default="default"),
    db: AsyncSession = Depends(get_session),
) -> DeleteResponse:
    await delete_document(doc_id=doc_id, knowledge_base_id=knowledge_base_id, db=db)
    return DeleteResponse(message=f"Document {doc_id} deleted.")
