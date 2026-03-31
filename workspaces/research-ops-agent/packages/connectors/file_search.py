"""FileSearchConnector -- file/document search evidence provider.

Architecture
------------
The connector class (``FileSearchConnector``) provides the lifecycle contract:
timeout enforcement, exponential-back-off retry, and typed ``ConnectorError``
propagation.  The *search logic itself* is delegated to a provider object that
implements ``BaseFileSearchProvider``.

Providers
---------
``MockFileSearchProvider``  (default)
    Deterministic document results.  Used in all tests and when
    ``settings.file_search_provider == "mock"`` (the default).

Real providers (planned, not yet implemented):
    "qdrant"  -- Qdrant vector store (requires QDRANT_URL + QDRANT_COLLECTION)
    "local"   -- Local full-text search using an on-disk index

To add a real provider:
1. Subclass ``BaseFileSearchProvider`` and implement ``search()``.
2. Register it in ``_make_file_provider()`` with its settings key.
3. Add provider-specific config keys to ``.env``.
4. Set ``FILE_SEARCH_PROVIDER=<key>`` in ``.env``.

Requesting a provider that is not yet implemented raises ``ValueError``
immediately at connector construction time so misconfiguration is loud.

Timeout & retry
---------------
All searches -- mock and real -- go through ``search_safe()``, which enforces
``connector_timeout_seconds`` and retries up to ``connector_max_retries`` times
on transient failures.  Provider exceptions that are not already
``ConnectorError`` are wrapped as ``kind=transport_error``.
"""
from __future__ import annotations

import re
from typing import Any

from packages.connectors.base import (
    BaseConnector,
    ConnectorError,
    ConnectorErrorKind,
    EvidenceCandidate,
)


# ── Slug helper ───────────────────────────────────────────────────────────────

def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower())[:30].strip("-")


# ── Provider interface ────────────────────────────────────────────────────────

class BaseFileSearchProvider:
    """Abstract base for file/document search backends.

    Subclasses implement ``search()`` which must:
    - Return a non-empty list of ``EvidenceCandidate`` on success.
    - Raise ``ConnectorError`` with an appropriate ``kind`` on failure.
    - Raise ``ConnectorError(kind=schema_error)`` for empty/invalid queries.

    Non-``ConnectorError`` exceptions bubble up to ``FileSearchConnector.search()``
    where they are wrapped as ``kind=transport_error``.
    """

    async def search(
        self,
        query: str,
        max_results: int = 5,
    ) -> list[EvidenceCandidate]:
        raise NotImplementedError(
            f"{type(self).__name__} must implement search()"
        )


class MockFileSearchProvider(BaseFileSearchProvider):
    """Deterministic document mock provider.

    Returns up to ``min(len(_DOC_TEMPLATES), max_results)`` items per query.
    """

    _DOC_TEMPLATES = [
        (
            "file://internal/reports/{slug}.pdf",
            "Internal Report: {topic}",
            "Internal analysis of {topic}: historical data shows consistent "
            "performance improvements. Proprietary benchmarks available on request.",
            0.88,
        ),
        (
            "file://internal/notes/{slug}-summary.md",
            "Field Notes: {topic} Assessment",
            "Qualitative assessment gathered from {topic} domain experts. "
            "Key takeaway: stakeholder confidence remains high despite market volatility.",
            0.79,
        ),
    ]

    async def search(
        self,
        query: str,
        max_results: int = 5,
    ) -> list[EvidenceCandidate]:
        topic_words = re.findall(r"[a-zA-Z]{3,}", query)[:3]
        topic = " ".join(topic_words) if topic_words else "general"
        s = _slug(topic)

        candidates = []
        for uri_tmpl, title_tmpl, excerpt_tmpl, score in self._DOC_TEMPLATES[:max_results]:
            candidates.append(
                EvidenceCandidate(
                    source_type="file_search",
                    source_uri=uri_tmpl.format(slug=s),
                    title=title_tmpl.format(topic=topic),
                    excerpt=excerpt_tmpl.format(topic=topic),
                    score=score,
                    domain="internal",
                    metadata={"query": query, "provider": "file_search_mock"},
                )
            )
        return candidates


# ── Provider factory ──────────────────────────────────────────────────────────

def _make_file_provider(settings: Any | None = None) -> BaseFileSearchProvider:
    """Instantiate the configured file search provider.

    Parameters
    ----------
    settings:
        A ``Settings`` object.  When *None*, ``get_settings()`` is called
        lazily so this can be invoked outside the app context.

    Raises
    ------
    ValueError
        When ``settings.file_search_provider`` names an unrecognised or
        not-yet-implemented provider.
    """
    if settings is None:
        try:
            from apps.api.config import get_settings
            settings = get_settings()
        except Exception:
            return MockFileSearchProvider()

    provider_name = getattr(settings, "file_search_provider", "mock")

    if provider_name == "mock":
        return MockFileSearchProvider()

    # ── Future real providers (not yet implemented) ───────────────────────
    # When adding a new provider, implement a subclass of BaseFileSearchProvider
    # and add a branch here.  Do NOT silently fall back to mock -- raise
    # ValueError so the misconfiguration is loud.
    raise ValueError(
        f"file_search_provider={provider_name!r} is not supported. "
        "Currently only 'mock' is implemented. Planned: 'qdrant', 'local'. "
        "Set FILE_SEARCH_PROVIDER=mock in .env to use the default."
    )


# ── Connector ─────────────────────────────────────────────────────────────────

class FileSearchConnector(BaseConnector):
    """File/document search connector -- thin lifecycle wrapper around a provider.

    ``FileSearchConnector()`` reads ``settings.file_search_provider`` to select
    the backend provider.  Pass *provider* explicitly to override this (useful
    in unit tests or when constructing a connector with a custom backend).

    Parameters
    ----------
    provider:
        File search provider instance.  When *None*, ``_make_file_provider()``
        is called with the current settings.
    timeout:
        Per-attempt timeout in seconds.  Defaults to
        ``settings.connector_timeout_seconds`` (10.0 if not configured).
    max_retries:
        Maximum retry attempts on transient failures.  Defaults to
        ``settings.connector_max_retries`` (2 if not configured).
    """
    name = "file_search"

    def __init__(
        self,
        provider: BaseFileSearchProvider | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
    ) -> None:
        try:
            from apps.api.config import get_settings
            s = get_settings()
            self._timeout = timeout if timeout is not None else s.connector_timeout_seconds
            self._max_retries = max_retries if max_retries is not None else s.connector_max_retries
            self._provider = provider if provider is not None else _make_file_provider(s)
        except Exception as exc:
            if isinstance(exc, ValueError):
                raise
            self._timeout = timeout if timeout is not None else 10.0
            self._max_retries = max_retries if max_retries is not None else 2
            self._provider = provider if provider is not None else MockFileSearchProvider()

    async def search(self, query: str, max_results: int = 5) -> list[EvidenceCandidate]:
        """Run a search via the configured provider.

        Validates the query first, then delegates to the provider.
        Non-``ConnectorError`` provider exceptions are wrapped as
        ``kind=transport_error`` so the retry / error-classification
        lifecycle works identically for mock and real providers.
        """
        if not query.strip():
            raise ConnectorError(
                self.name, "Empty query", query,
                kind=ConnectorErrorKind.schema_error,
            )
        try:
            return await self._provider.search(query, max_results)
        except ConnectorError:
            raise  # already typed; pass through unchanged
        except Exception as exc:
            raise ConnectorError(
                self.name,
                f"Provider error: {exc}",
                query=query,
                kind=ConnectorErrorKind.transport_error,
            ) from exc
