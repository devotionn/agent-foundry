"""MockConnector — deterministic zero-dependency connector for tests.

Returns exactly ``n_results`` items regardless of query.
Useful for testing HITL trigger logic (set n_results=0 or 1)
and for offline unit tests that must be fully deterministic.

All calls go through ``search_safe()`` (inherited from BaseConnector) so
the execution path and error model are identical to production connectors.
"""
from __future__ import annotations

from packages.connectors.base import BaseConnector, ConnectorError, ConnectorErrorKind, EvidenceCandidate


class MockConnector(BaseConnector):
    """Returns a fixed, deterministic number of evidence candidates.

    Parameters
    ----------
    n_results : int
        How many results to return. Default 2.
    score : float
        Score assigned to every result. Default 0.9.
    should_fail : bool
        If True, raises ConnectorError instead of returning results.
    fail_kind : ConnectorErrorKind
        The error kind to use when ``should_fail=True``.
        Defaults to ``transport_error`` (transient — will be retried).
        Use ``schema_error`` or ``empty_result`` to test non-retried failures.
    """
    name = "mock"

    def __init__(
        self,
        n_results: int = 2,
        score: float = 0.9,
        should_fail: bool = False,
        fail_kind: ConnectorErrorKind = ConnectorErrorKind.transport_error,
    ) -> None:
        self._n = n_results
        self._score = score
        self._should_fail = should_fail
        self._fail_kind = fail_kind

    async def search(self, query: str, max_results: int = 5) -> list[EvidenceCandidate]:
        if self._should_fail:
            raise ConnectorError(self.name, "Simulated connector failure", query,
                                 kind=self._fail_kind)
        return [
            EvidenceCandidate(
                source_type=self.name,
                source_uri=f"mock://results/{i}",
                title=f"Mock Result {i} for: {query[:40]}",
                excerpt=f"Mock excerpt {i}. This is deterministic content for testing purposes.",
                score=self._score,
                domain="mock",
                metadata={"index": i, "query": query},
            )
            for i in range(1, min(self._n, max_results) + 1)
        ]
