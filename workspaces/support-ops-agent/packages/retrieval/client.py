"""
ChromaDB client — lazy sync singleton + ingest/delete helpers.
Phase 3: PersistentClient for production, in-memory for tests.
"""
from __future__ import annotations

import logging

import chromadb
from chromadb.config import Settings as ChromaSettings

log = logging.getLogger(__name__)

_client: chromadb.ClientAPI | None = None


def _is_test_env() -> bool:
    """True when running under pytest / in-memory database."""
    try:
        from config import get_settings
        s = get_settings()
        return s.testing or s.database_url == "sqlite+aiosqlite:///:memory:"
    except Exception:
        return False


def get_client() -> chromadb.ClientAPI:
    """Return the lazy-initialised ChromaDB client (sync PersistentClient)."""
    global _client
    if _client is not None:
        return _client

    if _is_test_env():
        _client = chromadb.Client()          # ephemeral in-memory
        log.debug("ChromaDB: in-memory (test mode)")
    else:
        from config import get_settings   # deferred to avoid circular import
        path = get_settings().chroma_persist_dir

        import os
        os.makedirs(path, exist_ok=True)
        _client = chromadb.PersistentClient(
            path=path,
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        log.info("ChromaDB: PersistentClient at %s", path)

    return _client


def get_collection() -> chromadb.Collection:
    """Return the KB docs collection, creating it with cosine similarity if absent."""
    client = get_client()

    from config import get_settings
    coll_name = get_settings().chroma_collection

    return client.get_or_create_collection(
        name=coll_name,
        metadata={"hnsw:space": "cosine"},
    )


def ingest_chunks(chunks: list[dict]) -> int:
    """Upsert text chunks into ChromaDB.

    Each chunk dict must have:
        id       : str       — unique chunk ID (e.g. "{doc_id}::{index}")
        content  : str       — raw text
        metadata : dict      — metadata stored alongside the vector
    Optionally:
        embedding: list[float] — pre-computed embedding (uses text search if absent)

    Returns the number of chunks upserted.
    Raises on ChromaDB errors (caller handles).
    """
    if not chunks:
        return 0

    col = get_collection()
    ids = [c["id"] for c in chunks]
    documents = [c["content"] for c in chunks]
    metadatas = [c.get("metadata") or {} for c in chunks]
    raw_embeddings = [c.get("embedding") for c in chunks]

    if all(e is None for e in raw_embeddings):
        col.upsert(ids=ids, documents=documents, metadatas=metadatas)
    else:
        # Replace any None with empty list to satisfy ChromaDB typing
        embeddings = [e if e is not None else [] for e in raw_embeddings]
        col.upsert(ids=ids, documents=documents, metadatas=metadatas, embeddings=embeddings)

    return len(chunks)


def delete_document_chunks(doc_id: str) -> None:
    """Remove all ChromaDB chunks that belong to doc_id."""
    try:
        col = get_collection()
        col.delete(where={"doc_id": doc_id})
    except Exception as exc:
        log.warning("Could not delete chunks for doc=%s: %s", doc_id, exc)


def reset_client() -> None:
    """Reset the singleton — used by tests to get a fresh in-memory client."""
    global _client
    _client = None
