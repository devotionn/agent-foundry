"""Connector base types — shared contract for all tool adapters.

Every connector that provides evidence must implement ``BaseConnector``
and return ``list[EvidenceCandidate]``.  Typed errors must use (or
subclass) ``ConnectorError`` so the agent can distinguish tool failures
from logic errors.

Error classification
--------------------
``ConnectorError.kind`` carries one of five canonical values:

  timeout         — the search did not complete within the allotted time
  transport_error — network / HTTP failure (connection refused, 4xx/5xx)
  schema_error    — the response body could not be parsed or is malformed
  empty_result    — the search succeeded but returned zero items
  rate_limited    — the upstream API rejected the request due to quota

Mock → Real upgrade path
------------------------
Replace the concrete connector class body while keeping the same
``BaseConnector`` interface.  The agent nodes import connectors by name;
no graph changes are required when switching from mock to real.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


# ── Error classification ──────────────────────────────────────────────────────

class ConnectorErrorKind(str, Enum):
    """Canonical error categories for connector failures.

    Using ``str, Enum`` makes the value JSON-serialisable without extra work.
    """
    timeout         = "timeout"
    transport_error = "transport_error"
    schema_error    = "schema_error"
    empty_result    = "empty_result"
    rate_limited    = "rate_limited"


# ── Call metadata ─────────────────────────────────────────────────────────────

@dataclass
class ConnectorCallMeta:
    """Metadata returned alongside results from ``search_safe()``.

    Attributes
    ----------
    retry_count:
        Number of retries performed (0 = succeeded on first attempt).
    error_type:
        ``None`` for successful calls; set to the ``ConnectorErrorKind`` value
        by callers that convert errors into soft failures.
    """
    retry_count: int
    error_type: str | None = None


# ── Value object ──────────────────────────────────────────────────────────────

@dataclass
class EvidenceCandidate:
    """A candidate evidence item returned by a connector search.

    After the graph completes, the worker persists these as EvidenceItem rows.
    The order of items in the list determines the citation index [1], [2], ...
    used in the report draft.
    """
    source_type: str        # web_search | file_search | mock
    source_uri: str         # URL, file path, or identifier
    title: str
    excerpt: str            # relevant text excerpt (max ~500 chars)
    score: float            # relevance score 0.0–1.0
    domain: str             # hostname or category
    metadata: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "source_type": self.source_type,
            "source_uri": self.source_uri,
            "title": self.title,
            "excerpt": self.excerpt,
            "score": self.score,
            "domain": self.domain,
            "metadata": self.metadata,
        }


# ── Error type ────────────────────────────────────────────────────────────────

class ConnectorError(Exception):
    """Raised by a connector when a search fails.

    Callers should catch ``ConnectorError``, log it as a tool_error in state,
    and continue rather than aborting the entire run.

    Parameters
    ----------
    connector_name:
        Stable string identifier of the connector (e.g. "web_search").
    message:
        Human-readable description of the failure.
    query:
        The query that caused the failure (for auditability).
    kind:
        One of ``ConnectorErrorKind``.  Defaults to ``transport_error``.
    retry_count:
        Number of retry attempts made before this error was raised.
        Set automatically by ``search_with_retry``; callers should not
        set this manually.
    """
    def __init__(
        self,
        connector_name: str,
        message: str,
        query: str = "",
        kind: ConnectorErrorKind = ConnectorErrorKind.transport_error,
        retry_count: int = 0,
    ) -> None:
        self.connector_name = connector_name
        self.query = query
        self.kind = kind
        self.retry_count = retry_count
        super().__init__(f"[{connector_name}] {message} (query={query!r})")


# ── Abstract base ─────────────────────────────────────────────────────────────

class BaseConnector:
    """Abstract interface for all evidence connectors.

    Subclasses must implement ``search()``.
    The ``name`` class attribute must be unique and stable (used in EvidenceItem.source_type).

    Lifecycle hooks
    ---------------
    ``search_with_timeout``  — adds wall-clock deadline enforcement
    ``search_with_retry``    — adds exponential back-off retry on transient failures
    ``search_safe``          — canonical entry point used by all agent nodes;
                               combines timeout + retry, returns
                               ``(candidates, ConnectorCallMeta)`` so callers can
                               record retry counts and error types in governance logs.

    Configuration
    -------------
    ``_timeout``     — per-attempt deadline in seconds (default 10.0)
    ``_max_retries`` — maximum retry attempts on transient failures (default 2)
    Subclasses that load settings should set these in ``__init__``.
    """
    name: str = "base"
    _DEFAULT_TIMEOUT: float = 10.0
    _DEFAULT_MAX_RETRIES: int = 2

    async def search(self, query: str, max_results: int = 5) -> list[EvidenceCandidate]:
        raise NotImplementedError(
            f"{type(self).__name__} must implement search()"
        )

    async def search_with_timeout(
        self,
        query: str,
        max_results: int = 5,
        timeout: float = 10.0,
    ) -> list[EvidenceCandidate]:
        """Call ``search()`` with a hard wall-clock timeout.

        Raises ``ConnectorError(kind=timeout)`` if the search does not
        complete within *timeout* seconds.
        """
        try:
            return await asyncio.wait_for(
                self.search(query, max_results), timeout=timeout
            )
        except asyncio.TimeoutError:
            raise ConnectorError(
                self.name,
                f"search timed out after {timeout}s",
                query=query,
                kind=ConnectorErrorKind.timeout,
            )

    async def search_with_retry(
        self,
        query: str,
        max_results: int = 5,
        timeout: float = 10.0,
        max_retries: int = 2,
    ) -> tuple[list[EvidenceCandidate], int]:
        """Call ``search_with_timeout()`` with exponential back-off retry.

        Only retries on ``ConnectorErrorKind.transport_error``,
        ``ConnectorErrorKind.timeout``, and ``ConnectorErrorKind.rate_limited``
        (transient failures).  ``schema_error`` and ``empty_result`` are NOT retried.

        Returns
        -------
        ``(results, retry_count)`` on success, where ``retry_count`` is the
        number of retries performed (0 = succeeded on first attempt).

        Raises the last ``ConnectorError`` when all retries are exhausted;
        the raised error has ``retry_count`` set to the number of attempts made.
        """
        last_error: ConnectorError | None = None
        for attempt in range(max_retries + 1):
            try:
                results = await self.search_with_timeout(query, max_results, timeout)
                if not results:
                    err = ConnectorError(
                        self.name,
                        "search returned zero results",
                        query=query,
                        kind=ConnectorErrorKind.empty_result,
                        retry_count=attempt,
                    )
                    raise err
                return results, attempt
            except ConnectorError as exc:
                exc.retry_count = attempt  # always stamp current attempt count
                last_error = exc
                # Do not retry non-transient errors
                if exc.kind in (ConnectorErrorKind.schema_error,
                                ConnectorErrorKind.empty_result):
                    raise
                if attempt < max_retries:
                    backoff = 0.1 * (2 ** attempt)  # 0.1s, 0.2s, …
                    await asyncio.sleep(backoff)
        raise last_error  # type: ignore[misc]

    async def search_safe(
        self,
        query: str,
        max_results: int = 5,
    ) -> tuple[list[EvidenceCandidate], ConnectorCallMeta]:
        """Canonical safe entry point for all agent node calls.

        Combines timeout + retry using ``_timeout`` / ``_max_retries`` instance
        attributes (falling back to class-level defaults when not set by the
        subclass ``__init__``).

        Returns
        -------
        ``(candidates, meta)`` where *meta* carries ``retry_count`` and
        ``error_type`` (always ``None`` on the success path).  On failure,
        raises a typed ``ConnectorError`` with ``retry_count`` set.

        Usage in nodes
        --------------
        >>> candidates, meta = await connector.search_safe(query)
        >>> # meta.retry_count > 0 means the call needed retries to succeed
        """
        timeout = getattr(self, "_timeout", self._DEFAULT_TIMEOUT)
        max_retries = getattr(self, "_max_retries", self._DEFAULT_MAX_RETRIES)
        candidates, retry_count = await self.search_with_retry(
            query,
            max_results=max_results,
            timeout=timeout,
            max_retries=max_retries,
        )
        return candidates, ConnectorCallMeta(retry_count=retry_count, error_type=None)
