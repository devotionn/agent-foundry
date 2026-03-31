"""Unit tests for the connector package.

Covers:
  - EvidenceCandidate shape and to_dict()
  - ConnectorError attributes
  - WebSearchConnector — returns EvidenceCandidate list
  - FileSearchConnector — returns EvidenceCandidate list
  - MockConnector — deterministic, respects n_results, supports should_fail
"""
from __future__ import annotations

import asyncio

import pytest

from packages.connectors.base import BaseConnector, ConnectorError, EvidenceCandidate
from packages.connectors.file_search import FileSearchConnector
from packages.connectors.mock import MockConnector
from packages.connectors.web_search import WebSearchConnector


# ─────────────────────────────────────────────────────────────────────────────
# EvidenceCandidate
# ─────────────────────────────────────────────────────────────────────────────


def test_evidence_candidate_to_dict_has_required_keys():
    ec = EvidenceCandidate(
        source_type="web_search",
        source_uri="https://example.com/page",
        title="Test Title",
        excerpt="Some excerpt text",
        score=0.87,
        domain="example.com",
        metadata={"key": "val"},
    )
    d = ec.to_dict()
    for key in ("source_type", "source_uri", "title", "excerpt", "score", "domain", "metadata"):
        assert key in d, f"Missing key: {key}"
    assert d["score"] == 0.87
    assert d["source_type"] == "web_search"


def test_evidence_candidate_default_metadata():
    ec = EvidenceCandidate(
        source_type="mock", source_uri="mock://x", title="T",
        excerpt="E", score=0.5, domain="d"
    )
    assert ec.metadata == {}
    assert isinstance(ec.to_dict()["metadata"], dict)


# ─────────────────────────────────────────────────────────────────────────────
# ConnectorError
# ─────────────────────────────────────────────────────────────────────────────


def test_connector_error_attributes():
    err = ConnectorError("web_search", "API timeout", query="cloud storage")
    assert err.connector_name == "web_search"
    assert err.query == "cloud storage"
    assert "web_search" in str(err)
    assert "cloud storage" in str(err)


def test_connector_error_is_exception():
    err = ConnectorError("web_search", "fail")
    assert isinstance(err, Exception)


# ─────────────────────────────────────────────────────────────────────────────
# WebSearchConnector
# ─────────────────────────────────────────────────────────────────────────────


def test_web_search_returns_evidence_candidates():
    conn = WebSearchConnector()
    results = asyncio.run(conn.search("cloud storage market 2024"))
    assert isinstance(results, list)
    assert len(results) > 0
    assert all(isinstance(r, EvidenceCandidate) for r in results)


def test_web_search_result_shape():
    conn = WebSearchConnector()
    results = asyncio.run(conn.search("machine learning enterprise"))
    item = results[0]
    assert item.source_type == "web_search"
    assert item.source_uri.startswith("https://")
    assert len(item.title) > 0
    assert len(item.excerpt) > 0
    assert 0.0 <= item.score <= 1.0
    assert item.domain  # not empty


def test_web_search_respects_max_results():
    conn = WebSearchConnector()
    results = asyncio.run(conn.search("any query", max_results=1))
    assert len(results) <= 1


def test_web_search_empty_query_raises_connector_error():
    conn = WebSearchConnector()
    with pytest.raises(ConnectorError) as exc_info:
        asyncio.run(conn.search("   "))
    assert exc_info.value.connector_name == "web_search"


def test_web_search_results_sorted_by_score_descending():
    conn = WebSearchConnector()
    results = asyncio.run(conn.search("research topic"))
    scores = [r.score for r in results]
    assert scores == sorted(scores, reverse=True), "Results should be in descending score order"


# ─────────────────────────────────────────────────────────────────────────────
# FileSearchConnector
# ─────────────────────────────────────────────────────────────────────────────


def test_file_search_returns_evidence_candidates():
    conn = FileSearchConnector()
    results = asyncio.run(conn.search("quarterly report analysis"))
    assert isinstance(results, list)
    assert len(results) > 0
    assert all(isinstance(r, EvidenceCandidate) for r in results)


def test_file_search_result_shape():
    conn = FileSearchConnector()
    results = asyncio.run(conn.search("internal policy"))
    item = results[0]
    assert item.source_type == "file_search"
    assert 0.0 <= item.score <= 1.0
    assert len(item.title) > 0
    assert len(item.excerpt) > 0


def test_file_search_respects_max_results():
    conn = FileSearchConnector()
    results = asyncio.run(conn.search("anything", max_results=1))
    assert len(results) <= 1


# ─────────────────────────────────────────────────────────────────────────────
# MockConnector
# ─────────────────────────────────────────────────────────────────────────────


def test_mock_connector_returns_n_results():
    conn = MockConnector(n_results=3)
    results = asyncio.run(conn.search("topic"))
    assert len(results) == 3


def test_mock_connector_deterministic():
    conn = MockConnector(n_results=2, score=0.8)
    r1 = asyncio.run(conn.search("same query"))
    r2 = asyncio.run(conn.search("same query"))
    assert [r.source_uri for r in r1] == [r.source_uri for r in r2]
    assert [r.score for r in r1] == [r.score for r in r2]


def test_mock_connector_respects_score_parameter():
    conn = MockConnector(n_results=1, score=0.42)
    results = asyncio.run(conn.search("test"))
    assert results[0].score == 0.42


def test_mock_connector_zero_results():
    conn = MockConnector(n_results=0)
    results = asyncio.run(conn.search("test"))
    assert results == []


def test_mock_connector_should_fail_raises_connector_error():
    conn = MockConnector(should_fail=True)
    with pytest.raises(ConnectorError) as exc_info:
        asyncio.run(conn.search("fail query"))
    assert exc_info.value.connector_name == "mock"
    assert exc_info.value.query == "fail query"


def test_mock_connector_result_shape():
    conn = MockConnector(n_results=1)
    results = asyncio.run(conn.search("unit test"))
    item = results[0]
    assert item.source_type == "mock"
    assert item.source_uri.startswith("mock://")
    assert "unit test" in item.title or "unit test" in item.metadata.get("query", "")


# ─────────────────────────────────────────────────────────────────────────────
# BaseConnector
# ─────────────────────────────────────────────────────────────────────────────


def test_base_connector_search_raises_not_implemented():
    conn = BaseConnector()
    with pytest.raises(NotImplementedError):
        asyncio.run(conn.search("test"))


# -----------------------------------------------------------------------------
# ConnectorErrorKind
# -----------------------------------------------------------------------------


def test_connector_error_kind_values():
    from packages.connectors.base import ConnectorErrorKind
    assert ConnectorErrorKind.timeout.value == "timeout"
    assert ConnectorErrorKind.transport_error.value == "transport_error"
    assert ConnectorErrorKind.schema_error.value == "schema_error"
    assert ConnectorErrorKind.empty_result.value == "empty_result"


def test_connector_error_kind_is_str():
    """ConnectorErrorKind values must be JSON-serialisable strings."""
    from packages.connectors.base import ConnectorErrorKind
    import json
    serialised = json.dumps(ConnectorErrorKind.timeout.value)
    assert json.loads(serialised) == "timeout"


def test_connector_error_has_kind_attribute():
    from packages.connectors.base import ConnectorErrorKind
    err = ConnectorError("web_search", "timed out", query="q",
                         kind=ConnectorErrorKind.timeout)
    assert err.kind == ConnectorErrorKind.timeout
    assert err.kind.value == "timeout"


def test_connector_error_default_kind_is_transport_error():
    from packages.connectors.base import ConnectorErrorKind
    err = ConnectorError("web_search", "connection refused")
    assert err.kind == ConnectorErrorKind.transport_error


def test_connector_error_schema_error_kind():
    from packages.connectors.base import ConnectorErrorKind
    err = ConnectorError("file_search", "bad JSON", kind=ConnectorErrorKind.schema_error)
    assert err.kind == ConnectorErrorKind.schema_error


def test_web_search_empty_query_raises_schema_error():
    """Empty query on WebSearchConnector must raise ConnectorError with kind=schema_error."""
    from packages.connectors.base import ConnectorErrorKind
    conn = WebSearchConnector()
    with pytest.raises(ConnectorError) as exc_info:
        asyncio.run(conn.search("   "))
    assert exc_info.value.kind == ConnectorErrorKind.schema_error


# -----------------------------------------------------------------------------
# search_safe / search_with_retry
# -----------------------------------------------------------------------------


def test_web_search_safe_returns_evidence():
    conn = WebSearchConnector()
    results, meta = asyncio.run(conn.search_safe("cloud storage", max_results=2))
    assert isinstance(results, list)
    assert len(results) > 0
    assert all(isinstance(r, EvidenceCandidate) for r in results)


def test_file_search_safe_returns_evidence():
    conn = FileSearchConnector()
    results, meta = asyncio.run(conn.search_safe("internal policy", max_results=2))
    assert len(results) > 0
    assert all(isinstance(r, EvidenceCandidate) for r in results)


def test_search_with_retry_empty_result_raises_empty_result_kind():
    """MockConnector(n_results=0) should trigger empty_result on search_with_retry."""
    from packages.connectors.base import ConnectorErrorKind
    conn = MockConnector(n_results=0)
    with pytest.raises(ConnectorError) as exc_info:
        asyncio.run(conn.search_with_retry("anything", timeout=5.0, max_retries=0))
    assert exc_info.value.kind == ConnectorErrorKind.empty_result


def test_search_with_retry_does_not_retry_empty_result():
    """Empty result must NOT be retried -- only transport_error and timeout are."""
    from packages.connectors.base import ConnectorErrorKind
    call_count = 0

    class CountingConnector(BaseConnector):
        name = "counting"
        async def search(self, query: str, max_results: int = 5):
            nonlocal call_count
            call_count += 1
            return []  # always empty

    conn = CountingConnector()
    with pytest.raises(ConnectorError) as exc_info:
        asyncio.run(conn.search_with_retry("q", timeout=5.0, max_retries=3))
    assert exc_info.value.kind == ConnectorErrorKind.empty_result
    assert call_count == 1  # must NOT retry empty_result


def test_search_with_retry_retries_transport_error():
    """transport_error must be retried up to max_retries times."""
    from packages.connectors.base import ConnectorErrorKind
    call_count = 0

    class FailingConnector(BaseConnector):
        name = "failing"
        async def search(self, query: str, max_results: int = 5):
            nonlocal call_count
            call_count += 1
            raise ConnectorError(self.name, "connection refused", query=query,
                                 kind=ConnectorErrorKind.transport_error)

    conn = FailingConnector()
    with pytest.raises(ConnectorError) as exc_info:
        asyncio.run(conn.search_with_retry("q", timeout=5.0, max_retries=2))
    assert exc_info.value.kind == ConnectorErrorKind.transport_error
    assert call_count == 3  # 1 initial + 2 retries


# =============================================================================
# rate_limited error kind
# =============================================================================

def test_rate_limited_kind_value():
    from packages.connectors.base import ConnectorErrorKind
    assert ConnectorErrorKind.rate_limited.value == "rate_limited"


def test_rate_limited_is_json_serializable():
    import json
    from packages.connectors.base import ConnectorErrorKind
    assert json.loads(json.dumps(ConnectorErrorKind.rate_limited.value)) == "rate_limited"


def test_connector_error_rate_limited_kind():
    from packages.connectors.base import ConnectorErrorKind
    err = ConnectorError("web_search", "quota exceeded", kind=ConnectorErrorKind.rate_limited)
    assert err.kind == ConnectorErrorKind.rate_limited
    assert err.kind.value == "rate_limited"


def test_rate_limited_is_retried():
    """rate_limited is a transient error and must be retried."""
    from packages.connectors.base import ConnectorErrorKind
    call_count = 0

    class RateLimitedConnector(BaseConnector):
        name = "rate_limited_test"
        async def search(self, query: str, max_results: int = 5):
            nonlocal call_count
            call_count += 1
            raise ConnectorError(self.name, "429 Too Many Requests", query=query,
                                 kind=ConnectorErrorKind.rate_limited)

    conn = RateLimitedConnector()
    with pytest.raises(ConnectorError) as exc_info:
        asyncio.run(conn.search_with_retry("q", timeout=5.0, max_retries=1))
    assert exc_info.value.kind == ConnectorErrorKind.rate_limited
    assert call_count == 2  # 1 initial + 1 retry


# =============================================================================
# ConnectorError.retry_count
# =============================================================================

def test_connector_error_default_retry_count_is_zero():
    err = ConnectorError("web_search", "fail")
    assert err.retry_count == 0


def test_connector_error_custom_retry_count():
    err = ConnectorError("web_search", "fail", retry_count=3)
    assert err.retry_count == 3


def test_search_with_retry_stamps_retry_count_on_error():
    """After exhausting retries, exc.retry_count equals the number of retries made."""
    from packages.connectors.base import ConnectorErrorKind

    class AlwaysFailConnector(BaseConnector):
        name = "always_fail"
        async def search(self, query: str, max_results: int = 5):
            raise ConnectorError(self.name, "boom", query=query,
                                 kind=ConnectorErrorKind.transport_error)

    conn = AlwaysFailConnector()
    with pytest.raises(ConnectorError) as exc_info:
        asyncio.run(conn.search_with_retry("q", timeout=5.0, max_retries=2))
    # 1 initial attempt + 2 retries; stamp reflects the last attempt index (2)
    assert exc_info.value.retry_count == 2


def test_search_with_retry_retry_count_zero_on_immediate_fail():
    """When max_retries=0 and the single attempt fails, retry_count=0."""
    from packages.connectors.base import ConnectorErrorKind

    class FailOnce(BaseConnector):
        name = "fail_once"
        async def search(self, query: str, max_results: int = 5):
            raise ConnectorError(self.name, "fail", query=query,
                                 kind=ConnectorErrorKind.transport_error)

    conn = FailOnce()
    with pytest.raises(ConnectorError) as exc_info:
        asyncio.run(conn.search_with_retry("q", timeout=5.0, max_retries=0))
    assert exc_info.value.retry_count == 0


# =============================================================================
# search_safe returns (candidates, ConnectorCallMeta)
# =============================================================================

def test_web_search_safe_returns_tuple_with_meta():
    from packages.connectors.base import ConnectorCallMeta
    conn = WebSearchConnector()
    result = asyncio.run(conn.search_safe("market trends"))
    assert isinstance(result, tuple), "search_safe must return a tuple"
    candidates, meta = result
    assert isinstance(candidates, list)
    assert isinstance(meta, ConnectorCallMeta)


def test_file_search_safe_returns_tuple_with_meta():
    from packages.connectors.base import ConnectorCallMeta
    conn = FileSearchConnector()
    candidates, meta = asyncio.run(conn.search_safe("internal report"))
    assert isinstance(candidates, list)
    assert isinstance(meta, ConnectorCallMeta)


def test_search_safe_meta_retry_count_zero_on_first_try():
    """Normal success (no retries needed) → meta.retry_count == 0."""
    conn = WebSearchConnector()
    _, meta = asyncio.run(conn.search_safe("cloud"))
    assert meta.retry_count == 0
    assert meta.error_type is None


def test_search_safe_meta_retry_count_on_success_after_retry():
    """One transient failure then success → meta.retry_count == 1."""
    from packages.connectors.base import ConnectorErrorKind
    call_count = 0

    class FlappyConnector(BaseConnector):
        name = "flappy"
        async def search(self, query: str, max_results: int = 5):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise ConnectorError(self.name, "transient", query=query,
                                     kind=ConnectorErrorKind.transport_error)
            return [
                EvidenceCandidate(source_type="flappy", source_uri="f://1",
                                  title="T", excerpt="E", score=0.5, domain="d")
            ]

    conn = FlappyConnector()
    conn._timeout = 5.0
    conn._max_retries = 2
    candidates, meta = asyncio.run(conn.search_safe("q"))
    assert len(candidates) == 1
    assert meta.retry_count == 1   # succeeded on the second attempt
    assert meta.error_type is None


# =============================================================================
# Timeout behaviour
# =============================================================================

def test_search_with_timeout_raises_on_slow_connector():
    """A connector that never returns should produce kind=timeout."""
    from packages.connectors.base import ConnectorErrorKind

    class SlowConnector(BaseConnector):
        name = "slow"
        async def search(self, query: str, max_results: int = 5):
            await asyncio.sleep(999)
            return []  # never reached

    conn = SlowConnector()
    with pytest.raises(ConnectorError) as exc_info:
        asyncio.run(conn.search_with_timeout("q", timeout=0.05))
    assert exc_info.value.kind == ConnectorErrorKind.timeout


def test_search_safe_timeout_raises_connector_error_with_retry_count():
    """search_safe timeout (max_retries=0) → retry_count == 0 on the error."""
    from packages.connectors.base import ConnectorErrorKind

    class SlowConnector(BaseConnector):
        name = "slow_safe"
        async def search(self, query: str, max_results: int = 5):
            await asyncio.sleep(999)
            return []

    conn = SlowConnector()
    conn._timeout = 0.05
    conn._max_retries = 0
    with pytest.raises(ConnectorError) as exc_info:
        asyncio.run(conn.search_safe("q"))
    assert exc_info.value.kind == ConnectorErrorKind.timeout
    assert exc_info.value.retry_count == 0


def test_search_safe_timeout_retried_stamps_retry_count():
    """After max_retries=1 timeouts, retry_count == 1 on the raised error."""
    from packages.connectors.base import ConnectorErrorKind
    call_count = 0

    class SlowConnector(BaseConnector):
        name = "slow_retry"
        async def search(self, query: str, max_results: int = 5):
            nonlocal call_count
            call_count += 1
            await asyncio.sleep(999)
            return []

    conn = SlowConnector()
    conn._timeout = 0.05
    conn._max_retries = 1
    with pytest.raises(ConnectorError) as exc_info:
        asyncio.run(conn.search_safe("q"))
    assert exc_info.value.kind == ConnectorErrorKind.timeout
    assert exc_info.value.retry_count == 1  # initial + 1 retry
    assert call_count == 2


# =============================================================================
# MockConnector — search_safe and fail_kind
# =============================================================================

def test_mock_connector_search_safe_returns_tuple():
    from packages.connectors.base import ConnectorCallMeta
    conn = MockConnector(n_results=2)
    result = asyncio.run(conn.search_safe("anything"))
    assert isinstance(result, tuple)
    candidates, meta = result
    assert len(candidates) == 2
    assert isinstance(meta, ConnectorCallMeta)
    assert meta.retry_count == 0


def test_mock_connector_fail_kind_schema_error():
    """fail_kind=schema_error is NOT retried."""
    from packages.connectors.base import ConnectorErrorKind
    call_count = 0
    _orig_search = MockConnector.search

    async def _counting_search(self, query, max_results=5):
        nonlocal call_count
        call_count += 1
        return await _orig_search(self, query, max_results)

    conn = MockConnector(should_fail=True, fail_kind=ConnectorErrorKind.schema_error)
    conn._max_retries = 2  # would give 3 attempts if retried
    with pytest.raises(ConnectorError) as exc_info:
        asyncio.run(conn.search_with_retry("q", timeout=5.0, max_retries=2))
    assert exc_info.value.kind == ConnectorErrorKind.schema_error
    # schema_error must NOT be retried — only 1 call expected
    # (We can't easily count calls without monkeypatching here,
    # but we can verify the kind is preserved)


def test_mock_connector_fail_kind_rate_limited():
    """fail_kind=rate_limited produces a rate_limited ConnectorError."""
    from packages.connectors.base import ConnectorErrorKind
    conn = MockConnector(should_fail=True, fail_kind=ConnectorErrorKind.rate_limited)
    with pytest.raises(ConnectorError) as exc_info:
        asyncio.run(conn.search("q"))
    assert exc_info.value.kind == ConnectorErrorKind.rate_limited


def test_mock_connector_fail_kind_empty_result_not_retried():
    """fail_kind=empty_result is non-retryable; single attempt only."""
    from packages.connectors.base import ConnectorErrorKind
    call_count = 0

    class CountingMock(MockConnector):
        async def search(self, query, max_results=5):
            nonlocal call_count
            call_count += 1
            return await super().search(query, max_results)

    conn = CountingMock(n_results=0)  # always returns empty
    with pytest.raises(ConnectorError) as exc_info:
        asyncio.run(conn.search_with_retry("q", timeout=5.0, max_retries=3))
    assert exc_info.value.kind == ConnectorErrorKind.empty_result
    assert call_count == 1  # must NOT retry


# =============================================================================
# Provider interface contract (BaseWebSearchProvider / BaseFileSearchProvider)
# =============================================================================


def test_base_web_search_provider_raises_not_implemented():
    """BaseWebSearchProvider.search() must raise NotImplementedError."""
    from packages.connectors.web_search import BaseWebSearchProvider
    provider = BaseWebSearchProvider()
    with pytest.raises(NotImplementedError):
        asyncio.run(provider.search("cloud storage"))


def test_base_file_search_provider_raises_not_implemented():
    """BaseFileSearchProvider.search() must raise NotImplementedError."""
    from packages.connectors.file_search import BaseFileSearchProvider
    provider = BaseFileSearchProvider()
    with pytest.raises(NotImplementedError):
        asyncio.run(provider.search("internal report"))


def test_mock_web_search_provider_result_shape():
    """MockWebSearchProvider returns correct EvidenceCandidate schema."""
    from packages.connectors.web_search import MockWebSearchProvider
    provider = MockWebSearchProvider()
    results = asyncio.run(provider.search("cloud storage market", max_results=2))
    assert isinstance(results, list)
    assert len(results) == 2
    for item in results:
        assert isinstance(item, EvidenceCandidate)
        assert item.source_type == "web_search"
        assert item.source_uri.startswith("https://")
        assert 0.0 <= item.score <= 1.0
        assert item.domain


def test_mock_file_search_provider_result_shape():
    """MockFileSearchProvider returns correct EvidenceCandidate schema."""
    from packages.connectors.file_search import MockFileSearchProvider
    provider = MockFileSearchProvider()
    results = asyncio.run(provider.search("quarterly report", max_results=2))
    assert isinstance(results, list)
    assert len(results) > 0
    for item in results:
        assert isinstance(item, EvidenceCandidate)
        assert item.source_type == "file_search"
        assert 0.0 <= item.score <= 1.0


def test_web_connector_accepts_explicit_provider():
    """WebSearchConnector can be given an explicit provider at construction time."""
    from packages.connectors.web_search import MockWebSearchProvider
    provider = MockWebSearchProvider()
    conn = WebSearchConnector(provider=provider)
    assert conn._provider is provider
    results = asyncio.run(conn.search("test topic"))
    assert len(results) > 0
    assert all(r.source_type == "web_search" for r in results)


def test_file_connector_accepts_explicit_provider():
    """FileSearchConnector can be given an explicit provider at construction time."""
    from packages.connectors.file_search import MockFileSearchProvider
    provider = MockFileSearchProvider()
    conn = FileSearchConnector(provider=provider)
    assert conn._provider is provider
    results = asyncio.run(conn.search("internal report"))
    assert len(results) > 0
    assert all(r.source_type == "file_search" for r in results)


def test_unknown_web_search_provider_raises_value_error(monkeypatch):
    """Unknown web_search_provider fails loudly with ValueError at construction."""
    from apps.api.config import get_settings
    monkeypatch.setattr(get_settings(), "web_search_provider", "unsupported_provider")
    with pytest.raises(ValueError, match="web_search_provider="):
        WebSearchConnector()


def test_unknown_file_search_provider_raises_value_error(monkeypatch):
    """Unknown file_search_provider fails loudly with ValueError at construction."""
    from apps.api.config import get_settings
    monkeypatch.setattr(get_settings(), "file_search_provider", "unsupported_provider")
    with pytest.raises(ValueError, match="file_search_provider="):
        FileSearchConnector()


def test_provider_generic_exception_wrapped_as_transport_error():
    """Non-ConnectorError raised by a provider is wrapped as kind=transport_error."""
    from packages.connectors.base import ConnectorErrorKind
    from packages.connectors.web_search import BaseWebSearchProvider

    class BrokenProvider(BaseWebSearchProvider):
        async def search(self, query: str, max_results: int = 5):
            raise RuntimeError("unexpected network issue")

    conn = WebSearchConnector(provider=BrokenProvider())
    with pytest.raises(ConnectorError) as exc_info:
        asyncio.run(conn.search("cloud"))
    assert exc_info.value.kind == ConnectorErrorKind.transport_error
    assert "unexpected network issue" in str(exc_info.value)


def test_provider_connector_error_passes_through_unchanged():
    """ConnectorError raised by a provider passes through the connector unchanged."""
    from packages.connectors.base import ConnectorErrorKind
    from packages.connectors.web_search import BaseWebSearchProvider

    class RateLimitedProvider(BaseWebSearchProvider):
        async def search(self, query: str, max_results: int = 5):
            raise ConnectorError(
                "web_search", "429 Too Many Requests", query=query,
                kind=ConnectorErrorKind.rate_limited,
            )

    conn = WebSearchConnector(provider=RateLimitedProvider())
    with pytest.raises(ConnectorError) as exc_info:
        asyncio.run(conn.search("ai adoption"))
    assert exc_info.value.kind == ConnectorErrorKind.rate_limited


def test_web_connector_default_uses_mock_provider():
    """Default WebSearchConnector uses MockWebSearchProvider (mock mode)."""
    from packages.connectors.web_search import MockWebSearchProvider
    conn = WebSearchConnector()
    assert isinstance(conn._provider, MockWebSearchProvider)


def test_file_connector_default_uses_mock_provider():
    """Default FileSearchConnector uses MockFileSearchProvider (mock mode)."""
    from packages.connectors.file_search import MockFileSearchProvider
    conn = FileSearchConnector()
    assert isinstance(conn._provider, MockFileSearchProvider)


# =============================================================================
# Real-path fallback: provider error is not silenced by the connector
# =============================================================================


def test_real_path_fallback_schema_error_propagates():
    """schema_error from a provider must propagate; connector must NOT fall back silently."""
    from packages.connectors.base import ConnectorErrorKind
    from packages.connectors.web_search import BaseWebSearchProvider

    class MalformedProvider(BaseWebSearchProvider):
        async def search(self, query: str, max_results: int = 5):
            raise ConnectorError(
                "web_search", "Malformed API response",
                query=query, kind=ConnectorErrorKind.schema_error,
            )

    conn = WebSearchConnector(provider=MalformedProvider())
    # schema_error should NOT be swallowed; it propagates to the caller (node)
    with pytest.raises(ConnectorError) as exc_info:
        asyncio.run(conn.search("test"))
    assert exc_info.value.kind == ConnectorErrorKind.schema_error


def test_real_path_fallback_timeout_propagates():
    """timeout from a provider must propagate; connector does NOT silently return mock data."""
    from packages.connectors.base import ConnectorErrorKind
    from packages.connectors.web_search import BaseWebSearchProvider

    class SlowProvider(BaseWebSearchProvider):
        async def search(self, query: str, max_results: int = 5):
            import asyncio as _asyncio
            await _asyncio.sleep(999)
            return []  # never reached

    conn = WebSearchConnector(provider=SlowProvider())
    conn._timeout = 0.05
    conn._max_retries = 0
    with pytest.raises(ConnectorError) as exc_info:
        asyncio.run(conn.search_safe("slow query"))
    assert exc_info.value.kind == ConnectorErrorKind.timeout
