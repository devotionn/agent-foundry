"""
KB search — Phase 3 real implementation.

Uses DashScope OpenAI-compatible embedding endpoint when available;
falls back to ChromaDB built-in text search (no external API required).

Returns: list[Chunk], ordered by descending similarity.
Never raises — returns empty list on any failure.
"""
from __future__ import annotations

import logging
import os
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from agent.state import Chunk

log = logging.getLogger(__name__)


async def _get_query_embedding(text: str) -> list[float] | None:
    """Get DashScope embedding for the query string.

    Returns None if:
    - DASHSCOPE_API_KEY is absent or is a test placeholder
    - API call fails for any reason
    """
    try:
        from config import get_settings as _gs
        api_key = _gs().dashscope_api_key
    except Exception:
        api_key = os.getenv("DASHSCOPE_API_KEY", "")
    if not api_key or api_key.startswith("test"):
        return None

    try:
        import httpx

        try:
            from config import get_settings
            settings = get_settings()
            embedding_model = settings.embedding_model
            base_url = settings.dashscope_base_url
        except Exception:
            embedding_model = "text-embedding-v1"
            base_url = "https://dashscope.aliyuncs.com/compatible-mode/v1"

        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                f"{base_url}/embeddings",
                headers={"Authorization": f"Bearer {api_key}"},
                json={"model": embedding_model, "input": [text[:2000]]},
            )
            if resp.status_code == 200:
                data = resp.json()
                return data["data"][0]["embedding"]
            log.warning("Embedding API %s: %s", resp.status_code, resp.text[:200])
    except Exception as exc:
        log.warning("Query embedding failed: %s", exc)

    return None


async def search_kb(
    query: str,
    n_results: int = 6,
    metadata_filter: dict | None = None,
) -> list["Chunk"]:
    """Search the knowledge base.

    1. Tries DashScope embedding-based search.
    2. Falls back to ChromaDB built-in text/keyword search.
    3. Returns [] if the collection is empty or ChromaDB is unavailable.

    The `metadata_filter` uses ChromaDB `where` clause format, e.g.
        {"domain": "billing"}
    """
    from agent.state import Chunk
    from retrieval.client import get_collection

    try:
        col = get_collection()
        count = col.count()
    except Exception as exc:
        log.error("ChromaDB unavailable: %s", exc)
        return []

    if count == 0:
        log.debug("Knowledge base is empty, skipping search")
        return []

    actual_n = min(n_results, count)

    # Strip None values — ChromaDB rejects them in where clauses
    where = {k: v for k, v in (metadata_filter or {}).items() if v is not None} or None

    try:
        embedding = await _get_query_embedding(query)
        if embedding is not None:
            results = col.query(
                query_embeddings=[embedding],
                n_results=actual_n,
                where=where,
                include=["documents", "metadatas", "distances"],
            )
        else:
            # Built-in text search — works without a configured embedding function
            # (uses TF-IDF / approximate matching depending on ChromaDB version)
            results = col.query(
                query_texts=[query],
                n_results=actual_n,
                where=where,
                include=["documents", "metadatas", "distances"],
            )
    except Exception as exc:
        log.error("ChromaDB query failed: %s", exc)
        return []

    chunks: list[Chunk] = []
    ids   = (results.get("ids")       or [[]])[0] or []
    docs  = (results.get("documents") or [[]])[0] or []
    metas = (results.get("metadatas") or [[]])[0] or []
    dists = (results.get("distances") or [[]])[0] or []

    for chunk_id, content, meta, dist in zip(ids, docs, metas, dists):
        # ChromaDB cosine space: distance = 1 - cosine_similarity (range [0, 2])
        # Convert to similarity [0, 1]
        similarity = max(0.0, min(1.0, 1.0 - float(dist)))
        meta = meta or {}
        chunks.append(
            Chunk(
                id=chunk_id,
                content=content or "",
                source=meta.get("source", "unknown"),
                doc_id=meta.get("doc_id", ""),
                chunk_index=int(meta.get("chunk_index", 0)),
                similarity=similarity,
                domain=meta.get("domain", "unknown"),
            )
        )

    return chunks
