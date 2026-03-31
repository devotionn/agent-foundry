"""WebSearchConnector -- web search evidence provider.

Architecture
------------
The connector class (``WebSearchConnector``) provides the lifecycle contract:
timeout enforcement, exponential-back-off retry, and typed ``ConnectorError``
propagation.  The *search logic itself* is delegated to a provider object that
implements ``BaseWebSearchProvider``.

Providers
---------
``MockWebSearchProvider``  (default)
    Deterministic keyword-based results.  Used in all tests and when
    ``settings.web_search_provider == "mock"`` (the default).

Real providers (planned, not yet implemented):
    "serper"  -- Serper.dev Google Search API
    "brave"   -- Brave Search API

To add a real provider:
1. Subclass ``BaseWebSearchProvider`` and implement ``search()``.
2. Register it in ``_make_web_provider()`` with its settings key.
3. Add ``web_search_api_key`` (and any other keys) to ``.env``.
4. Set ``WEB_SEARCH_PROVIDER=<key>`` in ``.env``.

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


# ── Keyword helper ────────────────────────────────────────────────────────────

def _extract_keywords(text: str, max_kw: int = 4) -> list[str]:
    stops = {"the", "a", "an", "and", "or", "of", "in", "to", "for", "with",
             "on", "at", "by", "from", "is", "are", "what", "how", "why"}
    words = re.findall(r"[a-zA-Z]{3,}", text.lower())
    seen: set[str] = set()
    result = []
    for w in words:
        if w not in stops and w not in seen:
            seen.add(w)
            result.append(w)
        if len(result) >= max_kw:
            break
    return result


# ── Provider interface ────────────────────────────────────────────────────────

class BaseWebSearchProvider:
    """Abstract base for web search backends.

    Subclasses implement ``search()`` which must:
    - Return a non-empty list of ``EvidenceCandidate`` on success.
    - Raise ``ConnectorError`` with an appropriate ``kind`` on failure.
    - Raise ``ConnectorError(kind=schema_error)`` for empty/invalid queries.

    Non-``ConnectorError`` exceptions bubble up to ``WebSearchConnector.search()``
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


class MockWebSearchProvider(BaseWebSearchProvider):
    """Deterministic keyword-based mock provider.

    Returns ``min(len(_TEMPLATES), max_results)`` items per query.
    Results are sorted by score descending (highest first).
    """

    _TEMPLATES = [
        (
            "https://research-insights.example.com/{slug}/overview",
            "{kw1} Market Overview 2024",
            "Analysis of {kw1} reveals significant growth trends. Key finding: {kw2} "
            "plays a critical role with approximately 34% market penetration.",
            0.92,
        ),
        (
            "https://industry-reports.example.com/analysis/{slug}",
            "Competitive Landscape: {kw1} and {kw2}",
            "Leading players in {kw1} demonstrate strong performance. "
            "{kw2} differentiates through pricing strategy and channel partnerships.",
            0.84,
        ),
        (
            "https://data-sources.example.com/q4-{slug}",
            "Q4 Report: {kw1} Sector Trends",
            "Market data indicates {kw1} sector grew 18% YoY. {kw2} adoption "
            "is accelerating with 42% of enterprises piloting solutions.",
            0.76,
        ),
    ]

    async def search(
        self,
        query: str,
        max_results: int = 5,
    ) -> list[EvidenceCandidate]:
        kws = _extract_keywords(query) or ["research", "analysis"]
        kw1 = kws[0] if kws else "research"
        kw2 = kws[1] if len(kws) > 1 else "market"
        slug = "-".join(kws[:2])

        candidates = []
        for url_tmpl, title_tmpl, excerpt_tmpl, score in self._TEMPLATES[:max_results]:
            candidates.append(
                EvidenceCandidate(
                    source_type="web_search",
                    source_uri=url_tmpl.format(slug=slug),
                    title=title_tmpl.format(kw1=kw1, kw2=kw2),
                    excerpt=excerpt_tmpl.format(kw1=kw1, kw2=kw2),
                    score=score,
                    domain=url_tmpl.split("/")[2],
                    metadata={"query": query, "provider": "web_search_mock"},
                )
            )
        return candidates


# ── Provider factory ──────────────────────────────────────────────────────────

def _make_web_provider(settings: Any | None = None) -> BaseWebSearchProvider:
    """Instantiate the configured web search provider.

    Parameters
    ----------
    settings:
        A ``Settings`` object.  When *None*, ``get_settings()`` is called
        lazily so this can be invoked outside the app context.

    Raises
    ------
    ValueError
        When ``settings.web_search_provider`` names an unrecognised or
        not-yet-implemented provider.
    """
    if settings is None:
        try:
            from apps.api.config import get_settings
            settings = get_settings()
        except Exception:
            return MockWebSearchProvider()

    provider_name = getattr(settings, "web_search_provider", "mock")

    if provider_name == "mock":
        return MockWebSearchProvider()

    # ── Future real providers (not yet implemented) ───────────────────────
    # When adding a new provider, implement a subclass of BaseWebSearchProvider
    # and add a branch here.  Do NOT silently fall back to mock -- raise
    # ValueError so the misconfiguration is loud.
    raise ValueError(
        f"web_search_provider={provider_name!r} is not supported. "
        "Currently only 'mock' is implemented. Planned: 'serper', 'brave'. "
        "Set WEB_SEARCH_PROVIDER=mock in .env to use the default."
    )


# ── Connector ─────────────────────────────────────────────────────────────────

class WebSearchConnector(BaseConnector):
    """Web search connector -- thin lifecycle wrapper around a provider.

    ``WebSearchConnector()`` reads ``settings.web_search_provider`` to select
    the backend provider.  Pass *provider* explicitly to override this (useful
    in unit tests or when constructing a connector with a custom backend).

    Parameters
    ----------
    provider:
        Web search provider instance.  When *None*, ``_make_web_provider()``
        is called with the current settings.
    timeout:
        Per-attempt timeout in seconds.  Defaults to
        ``settings.connector_timeout_seconds`` (10.0 if not configured).
    max_retries:
        Maximum retry attempts on transient failures.  Defaults to
        ``settings.connector_max_retries`` (2 if not configured).
    """
    name = "web_search"

    def __init__(
        self,
        provider: BaseWebSearchProvider | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
    ) -> None:
        try:
            from apps.api.config import get_settings
            s = get_settings()
            self._timeout = timeout if timeout is not None else s.connector_timeout_seconds
            self._max_retries = max_retries if max_retries is not None else s.connector_max_retries
            self._provider = provider if provider is not None else _make_web_provider(s)
        except Exception as exc:
            # Fall back gracefully when settings are not available (bare unit tests).
            # Re-raise ValueError from _make_web_provider so bad provider names
            # are never silently swallowed.
            if isinstance(exc, ValueError):
                raise
            self._timeout = timeout if timeout is not None else 10.0
            self._max_retries = max_retries if max_retries is not None else 2
            self._provider = provider if provider is not None else MockWebSearchProvider()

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
