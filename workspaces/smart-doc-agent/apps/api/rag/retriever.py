"""
High-level retriever: embeds a query then queries the vector store.
"""

from __future__ import annotations

from core.config import settings
from core.logging import get_logger
from rag.embeddings import get_embedding_provider
from rag.vectorstore import SearchResult, get_vector_store

logger = get_logger(__name__)


async def retrieve(
    query: str,
    knowledge_base_id: str = "default",
    top_k: int | None = None,
) -> list[SearchResult]:
    """
    Embed *query* and return the top-k most relevant document chunks.

    Args:
        query:              User query string (already sanitized).
        knowledge_base_id:  Which knowledge base to search.
        top_k:              Number of results; defaults to settings value.

    Returns:
        List of SearchResult sorted by descending similarity score.
    """
    top_k = top_k or settings.TOP_K_RETRIEVAL

    # 1. Embed the query
    provider = get_embedding_provider()
    query_vector = await provider.embed_query(query)

    # 2. Query vector store
    store = get_vector_store()
    results = await store.query(
        embedding=query_vector,
        knowledge_base_id=knowledge_base_id,
        top_k=top_k,
    )

    logger.info(
        "retrieval_complete",
        query_len=len(query),
        knowledge_base_id=knowledge_base_id,
        results_count=len(results),
    )

    # Sort by score descending (most relevant first)
    return sorted(results, key=lambda r: r.score, reverse=True)
