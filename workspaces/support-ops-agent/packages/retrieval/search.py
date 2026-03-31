"""
KB search -- hybrid retrieval with rerank.

Pipeline:
  1. Vector search  -- DashScope embedding -> ChromaDB cosine ANN
  2. Keyword search -- ChromaDB built-in text query (BM25-style)
  3. RRF merge      -- Reciprocal Rank Fusion (k=60) produces a de-duped
                       candidate list ranked by combined evidence
  4. LLM rerank     -- cross-encoder style: score each candidate against the
                       query using a strict JSON schema output; falls back to
                       RRF order when in test mode or LLM is unavailable.
                       Failures are classified into:
                         rerank_failure   — transport/API error (LLM unreachable)
                         schema_failure   — LLM responded but output did not
                                           conform to the expected schema
                         test_skip        — test mode (no LLM key available)

Returns: list[Chunk], ordered by descending rerank / fusion score.
Never raises -- returns empty list on any failure.

Each returned Chunk carries extra attributes (plain Python attributes):
    chunk.rrf_score        float  -- reciprocal rank fusion score
    chunk.rerank_score     float  -- LLM rerank score (0.0 when fallback)
    chunk.keyword_rank     int    -- position in keyword result (-1 = absent)
    chunk.vector_rank      int    -- position in vector result (-1 = absent)
    chunk.rerank_status    str    -- 'ok'|'rerank_failure'|'schema_failure'|
                                     'test_skip'|'rrf_fallback'
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from agent.state import Chunk

log = logging.getLogger(__name__)

# ── Rerank result status codes ────────────────────────────────────────────────
# These are stored in each returned chunk as `chunk.rerank_status` and also
# propagated to the aggregate rerank_outcome for observability.
RERANK_OK             = "ok"
RERANK_TEST_SKIP      = "test_skip"     # no real API key (test / dev mode)
RERANK_TRANSPORT_FAIL = "rerank_failure"  # HTTP / network error calling LLM
RERANK_SCHEMA_FAIL    = "schema_failure"  # LLM responded but output invalid
RERANK_RRF_FALLBACK   = "rrf_fallback"   # any other fallback (e.g. disabled)


@dataclass
class RerankOutcome:
    """Structured result from _llm_rerank — used by callers for observability."""
    status: str            # one of RERANK_* constants
    candidates: list[dict]
    error: str | None = None


def _cfg():
    from config import get_settings
    return get_settings()


async def _get_query_embedding(text: str) -> list[float] | None:
    api_key = _cfg().dashscope_api_key
    if not api_key or api_key.startswith("test"):
        return None

    try:
        import httpx
        s = _cfg()
        embedding_model = s.embedding_model
        base_url = s.dashscope_base_url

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


def _rrf_score(rank: int, k: int | None = None) -> float:
    if k is None:
        k = _cfg().retrieval_rrf_k
    return 1.0 / (k + rank + 1)


def _fuse_results(
    vector_results: list[dict],
    keyword_results: list[dict],
    n: int,
) -> list[dict]:
    scores: dict[str, dict] = {}
    for rank, item in enumerate(vector_results):
        cid = item["id"]
        if cid not in scores:
            scores[cid] = {**item, "vector_rank": rank, "keyword_rank": -1, "rrf_score": 0.0}
        scores[cid]["rrf_score"] += _rrf_score(rank)
        scores[cid]["vector_rank"] = rank

    for rank, item in enumerate(keyword_results):
        cid = item["id"]
        if cid not in scores:
            scores[cid] = {**item, "vector_rank": -1, "keyword_rank": rank, "rrf_score": 0.0}
        else:
            scores[cid]["keyword_rank"] = rank
        scores[cid]["rrf_score"] += _rrf_score(rank)

    return sorted(scores.values(), key=lambda x: x["rrf_score"], reverse=True)[:n]


def _apply_rrf_fallback(candidates: list[dict], n: int, status: str) -> RerankOutcome:
    """Fill rerank_score from rrf_score and mark every candidate with the given status."""
    for c in candidates:
        c["rerank_score"] = c.get("rrf_score", 0.0)
        c["rerank_status"] = status
    return RerankOutcome(status=status, candidates=candidates[:n])


def _validate_rerank_schema(raw_scores: object, n_expected: int) -> list[float]:
    """Validate the LLM's rerank output against a strict schema.

    Expected: a JSON list of exactly *n_expected* numbers, each in [0, 10].

    Raises ValueError with a descriptive message on any schema violation so
    the caller can distinguish schema_failure from transport_failure.
    """
    if not isinstance(raw_scores, list):
        raise ValueError(f"expected list, got {type(raw_scores).__name__}")
    if len(raw_scores) != n_expected:
        raise ValueError(
            f"length mismatch: expected {n_expected} scores, got {len(raw_scores)}"
        )
    scores: list[float] = []
    for i, s in enumerate(raw_scores):
        if not isinstance(s, (int, float)):
            raise ValueError(f"score[{i}]={s!r} is not a number")
        v = float(s)
        if not (0.0 <= v <= 10.0):
            raise ValueError(f"score[{i}]={v} out of range [0, 10]")
        scores.append(v)
    return scores


# ── Structured rerank prompt ──────────────────────────────────────────────────
# Asks for a strict JSON object (not a bare array) so the LLM's JSON parser
# can latch onto a named key rather than relying on regex.
_RERANK_SYSTEM = """\
You are a passage relevance scorer. You will be given a user query and a list of
numbered text passages. Your task is to score each passage's relevance to the query.

RESPONSE FORMAT — strict JSON object, no markdown:
{
  "scores": [<float 0-10>, <float 0-10>, ...]
}

Rules:
- Return ONLY the JSON object above, no other text.
- "scores" must be a JSON array with EXACTLY one number per passage.
- Each number must be between 0 and 10 (inclusive), where 10 is perfectly relevant.
- Keep the same passage order — scores[0] corresponds to passage [0], etc.
"""


async def _llm_rerank(query: str, candidates: list[dict], n: int) -> RerankOutcome:
    """LLM cross-encoder rerank with structured schema output.

    Returns a RerankOutcome whose .status is one of:
        RERANK_OK             — LLM scored successfully
        RERANK_TEST_SKIP      — test mode, no LLM key
        RERANK_TRANSPORT_FAIL — HTTP / connection error
        RERANK_SCHEMA_FAIL    — LLM responded but output failed schema validation
        RERANK_RRF_FALLBACK   — any other unexpected error

    The fallback in all non-OK cases is RRF order (rrf_score used as rerank_score).
    Never raises.
    """
    if not candidates:
        return RerankOutcome(status=RERANK_OK, candidates=[])

    api_key = _cfg().dashscope_api_key
    if not api_key or api_key.startswith("test"):
        return _apply_rrf_fallback(candidates, n, RERANK_TEST_SKIP)

    passages_text = "\n\n".join(
        f"[{i}] {c['content'][:300]}" for i, c in enumerate(candidates)
    )
    user = f"Query: {query[:300]}\n\nPassages:\n{passages_text}"

    # ── Transport call ────────────────────────────────────────────────────────
    try:
        from agent.llm_client import llm_call
        result, _meta = await llm_call(
            system=_RERANK_SYSTEM,
            user=user,
            tag="rerank",
            max_tokens=256,
            temperature=0.0,
            parse_json=True,   # now requesting structured JSON object
        )
    except Exception as exc:
        log.warning("rerank transport error: %s", exc)
        out = _apply_rrf_fallback(candidates, n, RERANK_TRANSPORT_FAIL)
        out.error = str(exc)
        return out

    # ── Transport-level failure (LLM returned None) ───────────────────────────
    if result is None:
        log.debug("rerank: LLM returned None, activating RRF fallback")
        out = _apply_rrf_fallback(candidates, n, RERANK_TRANSPORT_FAIL)
        out.error = "llm_returned_none"
        return out

    # ── Schema validation ─────────────────────────────────────────────────────
    try:
        raw_scores = result.get("scores")
        if raw_scores is None:
            raise ValueError("missing 'scores' key in LLM response")
        validated = _validate_rerank_schema(raw_scores, len(candidates))
    except ValueError as schema_exc:
        log.warning("rerank schema_failure q=%r error=%s", query[:60], schema_exc)
        out = _apply_rrf_fallback(candidates, n, RERANK_SCHEMA_FAIL)
        out.error = str(schema_exc)
        return out

    # ── Apply validated scores ────────────────────────────────────────────────
    max_s = max(validated) or 1.0
    for i, c in enumerate(candidates):
        c["rerank_score"] = round(validated[i] / max_s, 4)
        c["rerank_status"] = RERANK_OK
    candidates.sort(key=lambda x: x["rerank_score"], reverse=True)
    log.debug("rerank: ok — scored %d candidates q=%r", len(candidates), query[:60])
    return RerankOutcome(status=RERANK_OK, candidates=candidates[:n])


def _query_results_to_list(results: dict) -> list[dict]:
    ids   = (results.get("ids")       or [[]])[0] or []
    docs  = (results.get("documents") or [[]])[0] or []
    metas = (results.get("metadatas") or [[]])[0] or []
    dists = (results.get("distances") or [[]])[0] or []
    items = []
    for cid, content, meta, dist in zip(ids, docs, metas, dists):
        similarity = max(0.0, min(1.0, 1.0 - float(dist)))
        items.append({
            "id": cid,
            "content": content or "",
            "metadata": meta or {},
            "distance": float(dist),
            "similarity": similarity,
        })
    return items


async def search_kb(
    query: str,
    n_results: int = 6,
    metadata_filter: dict | None = None,
) -> list["Chunk"]:
    """Hybrid KB search: vector + keyword -> RRF fusion -> LLM rerank.

    Returns list[Chunk] ordered by descending relevance.
    Each Chunk has extra attributes: rrf_score, rerank_score, vector_rank, keyword_rank.
    Never raises.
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

    fetch_n = min(n_results * _cfg().retrieval_over_fetch, count)
    where = {k: v for k, v in (metadata_filter or {}).items() if v is not None} or None

    # Channel 1: Vector search
    vector_items: list[dict] = []
    try:
        embedding = await _get_query_embedding(query)
        if embedding is not None:
            vr = col.query(
                query_embeddings=[embedding],
                n_results=fetch_n,
                where=where,
                include=["documents", "metadatas", "distances"],
            )
            vector_items = _query_results_to_list(vr)
            log.debug("vector search: %d results", len(vector_items))
    except Exception as exc:
        log.warning("Vector search failed: %s", exc)

    # Channel 2: Keyword search
    keyword_items: list[dict] = []
    try:
        kr = col.query(
            query_texts=[query],
            n_results=fetch_n,
            where=where,
            include=["documents", "metadatas", "distances"],
        )
        keyword_items = _query_results_to_list(kr)
        log.debug("keyword search: %d results", len(keyword_items))
    except Exception as exc:
        log.warning("Keyword search failed: %s", exc)

    if not vector_items and not keyword_items:
        return []

    # Fusion
    if not vector_items:
        candidates = keyword_items
        for i, c in enumerate(candidates):
            c.update({"vector_rank": -1, "keyword_rank": i, "rrf_score": _rrf_score(i)})
        candidates = candidates[:n_results * 2]
    elif not keyword_items:
        candidates = vector_items
        for i, c in enumerate(candidates):
            c.update({"vector_rank": i, "keyword_rank": -1, "rrf_score": _rrf_score(i)})
        candidates = candidates[:n_results * 2]
    else:
        candidates = _fuse_results(vector_items, keyword_items, n=n_results * 2)

    # Rerank — now returns RerankOutcome instead of bare list
    rerank_outcome = await _llm_rerank(query, candidates, n=n_results)
    if rerank_outcome.status not in (RERANK_OK, RERANK_TEST_SKIP):
        log.warning(
            "rerank %s q=%r error=%s",
            rerank_outcome.status, query[:60], rerank_outcome.error,
        )

    # Build Chunk objects
    chunks: list[Chunk] = []
    for item in rerank_outcome.candidates:
        meta = item.get("metadata") or {}
        chunk = Chunk(
            id=item["id"],
            content=item["content"],
            source=meta.get("source", "unknown"),
            doc_id=meta.get("doc_id", ""),
            chunk_index=int(meta.get("chunk_index", 0)),
            similarity=item.get("similarity", 0.0),
            domain=meta.get("domain", "unknown"),
        )
        chunk.rrf_score     = item.get("rrf_score", 0.0)
        chunk.rerank_score  = item.get("rerank_score", 0.0)
        chunk.vector_rank   = item.get("vector_rank", -1)
        chunk.keyword_rank  = item.get("keyword_rank", -1)
        chunk.rerank_status = item.get("rerank_status", rerank_outcome.status)
        chunks.append(chunk)

    return chunks
