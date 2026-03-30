"""
Embedding providers with a common async Protocol interface.

Two implementations:
  - DashScopeEmbeddings: calls DashScope text-embedding-v1 via OpenAI-compat API
  - LocalEmbeddingsProvider: offline TF-IDF cosine similarity (no API key needed)

Use `get_embedding_provider()` to get the right one based on settings.
"""

from __future__ import annotations

import sys
import asyncio
from pathlib import Path
from typing import Protocol, runtime_checkable

from core.config import settings
from core.exceptions import EmbeddingError
from core.logging import get_logger

logger = get_logger(__name__)

# Add course shared utilities to path for LocalEmbeddings fallback
_SHARED_DIR = Path(__file__).resolve().parents[5] / "projects" / "phase2-agent-core" / "shared"
if _SHARED_DIR.exists() and str(_SHARED_DIR) not in sys.path:
    sys.path.insert(0, str(_SHARED_DIR))


@runtime_checkable
class EmbeddingProvider(Protocol):
    """Minimal interface all embedding backends must satisfy."""

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of texts, returns list of float vectors."""
        ...

    async def embed_query(self, text: str) -> list[float]:
        """Embed a single query string."""
        ...


# ── DashScope via OpenAI-compat endpoint ───────────────────────────────────────

class DashScopeEmbeddings:
    """
    Wraps langchain_openai.OpenAIEmbeddings pointed at DashScope's
    OpenAI-compatible embeddings endpoint.
    """

    def __init__(self) -> None:
        try:
            from langchain_openai import OpenAIEmbeddings
        except ImportError as exc:
            raise EmbeddingError("langchain-openai is not installed.") from exc

        self._client = OpenAIEmbeddings(
            model=settings.EMBEDDING_MODEL,
            api_key=settings.DASHSCOPE_API_KEY,
            base_url=settings.EMBEDDING_BASE_URL,
        )

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        try:
            return await asyncio.to_thread(self._client.embed_documents, texts)
        except Exception as exc:
            logger.error("dashscope_embed_texts_failed", error=str(exc))
            raise EmbeddingError(f"Embedding batch failed: {exc}") from exc

    async def embed_query(self, text: str) -> list[float]:
        try:
            return await asyncio.to_thread(self._client.embed_query, text)
        except Exception as exc:
            logger.error("dashscope_embed_query_failed", error=str(exc))
            raise EmbeddingError(f"Embedding query failed: {exc}") from exc


# ── Local TF-IDF fallback ──────────────────────────────────────────────────────

class LocalEmbeddingsProvider:
    """
    Offline embedding using scikit-learn TfidfVectorizer.
    Produces dense float vectors suitable for cosine similarity retrieval.
    No API key required — ideal for tests and offline development.
    The vocabulary is built lazily on first use and frozen thereafter.
    """

    _DIM = 512  # fixed output dimension (truncated / zero-padded)

    def __init__(self) -> None:
        try:
            from sklearn.feature_extraction.text import TfidfVectorizer
            self._vectorizer: TfidfVectorizer | None = TfidfVectorizer(
                max_features=self._DIM,
                sublinear_tf=True,
            )
            self._fitted = False
        except ImportError:
            logger.warning(
                "sklearn_not_found",
                hint="pip install scikit-learn to enable local TF-IDF embeddings.",
            )
            self._vectorizer = None

    def _fit_if_needed(self, texts: list[str]) -> None:
        if self._vectorizer is None or self._fitted:
            return
        self._vectorizer.fit(texts)
        self._fitted = True

    def _to_vector(self, text: str) -> list[float]:
        if self._vectorizer is None or not self._fitted:
            return [0.0] * self._DIM
        mat = self._vectorizer.transform([text])
        # toarray() returns shape (1, n_features), pad/truncate to _DIM
        arr = mat.toarray()[0].tolist()
        if len(arr) < self._DIM:
            arr += [0.0] * (self._DIM - len(arr))
        return arr[: self._DIM]

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        def _compute():
            self._fit_if_needed(texts)
            return [self._to_vector(t) for t in texts]
        return await asyncio.to_thread(_compute)

    async def embed_query(self, text: str) -> list[float]:
        def _compute():
            if not self._fitted:
                # Fit on the query itself as a last resort
                self._fit_if_needed([text])
            return self._to_vector(text)
        return await asyncio.to_thread(_compute)


# ── Factory ────────────────────────────────────────────────────────────────────

_provider: EmbeddingProvider | None = None


def get_embedding_provider() -> EmbeddingProvider:
    """Return (and cache) the appropriate embedding provider from settings."""
    global _provider
    if _provider is not None:
        return _provider

    if settings.use_local_embeddings:
        logger.info("embedding_provider_selected", provider="local")
        _provider = LocalEmbeddingsProvider()
    else:
        logger.info(
            "embedding_provider_selected",
            provider="dashscope",
            model=settings.EMBEDDING_MODEL,
        )
        _provider = DashScopeEmbeddings()

    return _provider
