"""
ChromaDB vector store wrapper.

Provides async methods for upsert, query, and delete operations.
Each knowledge base maps to a separate ChromaDB collection to keep
vector spaces isolated.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field

import chromadb
from chromadb.config import Settings as ChromaSettings

from core.config import settings
from core.logging import get_logger

logger = get_logger(__name__)


@dataclass(slots=True)
class SearchResult:
    """A single retrieved chunk with metadata."""
    doc_id: str
    filename: str
    chunk_index: int
    excerpt: str
    score: float                         # cosine distance → lower = better
    char_offset: int = 0
    metadata: dict = field(default_factory=dict)


class ChromaVectorStore:
    """
    Thin async wrapper around a ChromaDB persistent client.

    Thread safety: ChromaDB's sync client is not thread-safe; we run
    all calls in a threadpool executor via asyncio.to_thread().
    """

    def __init__(self) -> None:
        self._client = chromadb.PersistentClient(
            path=settings.CHROMA_PERSIST_DIR,
            settings=ChromaSettings(anonymized_telemetry=False),
        )

    def _get_collection(self, knowledge_base_id: str) -> chromadb.Collection:
        # get_or_create is idempotent — safe to call on every request
        return self._client.get_or_create_collection(
            name=f"kb_{knowledge_base_id}",
            metadata={"hnsw:space": "cosine"},
        )

    async def upsert(
        self,
        doc_id: str,
        chunks: list[str],
        embeddings: list[list[float]],
        filename: str,
        knowledge_base_id: str = "default",
        char_offsets: list[int] | None = None,
    ) -> None:
        """
        Store (or replace) all chunks for a document.

        Chunk IDs follow the pattern ``{doc_id}_{chunk_index}`` so
        re-ingesting the same document is idempotent.
        """
        if not chunks:
            return

        char_offsets = char_offsets or [0] * len(chunks)
        ids = [f"{doc_id}_{i}" for i in range(len(chunks))]
        metadatas = [
            {
                "doc_id": doc_id,
                "filename": filename,
                "chunk_index": i,
                "char_offset": char_offsets[i],
                "knowledge_base_id": knowledge_base_id,
            }
            for i in range(len(chunks))
        ]

        def _upsert() -> None:
            col = self._get_collection(knowledge_base_id)
            col.upsert(
                ids=ids,
                embeddings=embeddings,
                documents=chunks,
                metadatas=metadatas,
            )

        await asyncio.to_thread(_upsert)
        logger.info(
            "vectorstore_upsert_complete",
            doc_id=doc_id,
            chunk_count=len(chunks),
            knowledge_base_id=knowledge_base_id,
        )

    async def query(
        self,
        embedding: list[float],
        knowledge_base_id: str = "default",
        top_k: int | None = None,
    ) -> list[SearchResult]:
        """
        Run a nearest-neighbour query against the given knowledge base.

        Returns results sorted by ascending distance (most relevant first).
        """
        top_k = top_k or settings.TOP_K_RETRIEVAL

        def _query() -> chromadb.QueryResult:
            col = self._get_collection(knowledge_base_id)
            return col.query(
                query_embeddings=[embedding],
                n_results=min(top_k, col.count() or 1),
                include=["documents", "metadatas", "distances"],
            )

        try:
            raw = await asyncio.to_thread(_query)
        except Exception as exc:
            logger.error("vectorstore_query_failed", error=str(exc))
            return []

        results: list[SearchResult] = []
        docs = raw.get("documents", [[]])[0]
        metas = raw.get("metadatas", [[]])[0]
        dists = raw.get("distances", [[]])[0]

        for doc_text, meta, dist in zip(docs, metas, dists):
            # Skip results below minimum relevance (high distance = low relevance)
            similarity = 1.0 - dist  # cosine similarity
            if similarity < settings.MIN_RELEVANCE_SCORE:
                continue
            results.append(
                SearchResult(
                    doc_id=meta.get("doc_id", ""),
                    filename=meta.get("filename", ""),
                    chunk_index=int(meta.get("chunk_index", 0)),
                    excerpt=doc_text,
                    score=similarity,
                    char_offset=int(meta.get("char_offset", 0)),
                    metadata=dict(meta),
                )
            )

        return results

    async def delete_by_doc_id(
        self, doc_id: str, knowledge_base_id: str = "default"
    ) -> int:
        """Delete all chunks belonging to *doc_id*.  Returns number deleted."""

        def _delete() -> int:
            col = self._get_collection(knowledge_base_id)
            existing = col.get(where={"doc_id": doc_id})
            ids_to_delete = existing.get("ids", [])
            if ids_to_delete:
                col.delete(ids=ids_to_delete)
            return len(ids_to_delete)

        count = await asyncio.to_thread(_delete)
        logger.info(
            "vectorstore_delete_complete",
            doc_id=doc_id,
            chunks_deleted=count,
        )
        return count


# ── Singleton ──────────────────────────────────────────────────────────────────

_store: ChromaVectorStore | None = None


def get_vector_store() -> ChromaVectorStore:
    global _store
    if _store is None:
        _store = ChromaVectorStore()
    return _store
