"""
Support Ops Agent — LangGraph workflow.
Phase 4: structured LLM nodes, per-node telemetry, prompt versioning.

Architecture:
  - LLM nodes: normalize / classify / score_priority / score_risk / draft_response
    each call llm_client.llm_call() and fall back to deterministic rules on failure.
  - Every LLM node appends a StepLog to state["step_logs"] (append reducer).
  - Prompt text lives exclusively in agent.prompts — no inline strings here.
  - Config comes from config.get_settings() — no os.getenv calls anywhere.
  - apply_human_review has an explicit state contract for future checkpoint/resume.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timezone

from langgraph.graph import END, StateGraph

from agent.llm_client import LLMCallMeta, llm_call
from agent.prompts import (
    CLASSIFY_PROMPT_VERSION,
    CLASSIFY_SYSTEM,
    CLASSIFY_USER,
    DRAFT_PROMPT_VERSION,
    DRAFT_SYSTEM,
    DRAFT_USER,
    NORMALIZE_PROMPT_VERSION,
    NORMALIZE_SYSTEM,
    NORMALIZE_USER,
    PRIORITY_PROMPT_VERSION,
    PRIORITY_SYSTEM,
    PRIORITY_USER,
    REWRITE_PROMPT_VERSION,
    REWRITE_SYSTEM,
    REWRITE_USER,
    RISK_PROMPT_VERSION,
    RISK_SYSTEM,
    RISK_USER,
)
from agent.state import GradedChunk, StepLog, TicketState

log = logging.getLogger(__name__)

# ── Compiled regex patterns (deterministic fallback layer) ─────────────────────

_URGENT_RE = re.compile(
    r"\b(urgent|critical|emergency|asap|immediately|outage|cannot login|locked out)\b", re.I
)
_HIGH_RE = re.compile(
    r"\b(important|issue|problem|error|fail|not working|billing|charge|refund|payment)\b", re.I
)
_LEGAL_RE = re.compile(
    r"\b(sue|lawsuit|legal action|attorney|lawyer|court|fraud|chargeback)\b", re.I
)
_PII_RE = re.compile(
    r"\b(\d{3}-\d{2}-\d{4}|\d{16}|password|ssn|social security)\b", re.I
)

_CAT_MAP: dict[str, list[str]] = {
    "billing":   ["billing", "invoice", "charge", "payment", "refund", "subscription", "fee"],
    "account":   ["login", "password", "account", "access", "locked", "reset", "2fa"],
    "technical": ["error", "bug", "crash", "broken", "not working", "fail", "outage", "slow"],
    "shipping":  ["shipping", "delivery", "package", "order", "track", "lost"],
}

_STOP_WORDS = frozenset({
    "the", "a", "an", "is", "are", "was", "were", "be", "been",
    "i", "my", "me", "we", "our", "you", "your", "it", "its",
    "to", "for", "in", "on", "at", "with", "and", "or", "but", "not",
    "of", "this", "that", "have", "has", "do", "does", "did", "will",
    "can", "could", "would", "should", "may", "about",
})


# ── StepLog helper ─────────────────────────────────────────────────────────────

def _make_step_log(
    node_name: str,
    sequence_order: int,
    started_at: datetime,
    input_summary: dict,
    output_summary: dict,
    meta: LLMCallMeta | None = None,
    full_prompt: str | None = None,
) -> StepLog:
    duration_ms = int((datetime.now(timezone.utc) - started_at).total_seconds() * 1000)
    return StepLog(
        node_name=node_name,
        sequence_order=sequence_order,
        started_at=started_at,
        duration_ms=duration_ms,
        input_summary=input_summary,
        output_summary=output_summary,
        llm_model=meta.model if meta else None,
        prompt_tokens=meta.prompt_tokens if meta else None,
        completion_tokens=meta.completion_tokens if meta else None,
        error=meta.error if meta else None,
        prompt_version=meta.prompt_version if meta else "",
        temperature=meta.temperature if meta else None,
        max_tokens=meta.max_tokens if meta else None,
        error_type=meta.error_type if meta else None,
        full_prompt=full_prompt,
    )


def _capture_full_prompt(system: str, user: str) -> str | None:
    """Return sanitized system+user prompt if store_full_prompt is enabled; else None."""
    try:
        from config import get_settings
        if not get_settings().store_full_prompt:
            return None
        from agent.sanitize import sanitize_for_storage
        return sanitize_for_storage(f"[SYSTEM]\n{system}\n\n[USER]\n{user}")
    except Exception:
        return None


def _extract_excerpt(content: str, query_words: set[str], max_len: int = 300) -> str:
    """Return the best matching span of *content* containing query terms.

    Finds the earliest position where a query word occurs, then returns
    a window of up to *max_len* chars centred on that match.
    Falls back to the first *max_len* chars if no query term found.
    """
    if not content:
        return ""
    content_lower = content.lower()
    best_pos = len(content)
    for word in query_words:
        p = content_lower.find(word)
        if 0 <= p < best_pos:
            best_pos = p
    if best_pos == len(content):
        return content[:max_len]
    half = max_len // 2
    start = max(0, best_pos - half // 2)
    return content[start: start + max_len]


def _validate_schema(result: dict, required_keys: set[str], tag: str, meta: LLMCallMeta) -> dict | None:
    """Validate that result contains all required_keys.

    On violation: sets meta.error and meta.error_type, returns None so callers
    fall through to their deterministic fallback path.
    """
    missing = required_keys - result.keys()
    if missing:
        msg = f"schema_violation: missing keys {sorted(missing)}"
        log.warning("llm[%s] %s", tag, msg)
        meta.error = msg
        meta.error_type = "schema_violation"
        return None
    return result


# ── Sequence numbers (written into StepLog.sequence_order) ────────────────────

SEQ = {
    "ingest_ticket":          1,
    "normalize_ticket":       2,
    "classify_ticket":        3,
    "score_priority":         4,
    "score_risk":             5,
    "merge_scores":           6,
    "route_knowledge_domain": 7,
    "retrieve_knowledge":     8,
    "grade_retrieval":        9,
    "rewrite_query_if_needed": 10,
    "draft_response":         11,
    "suggest_actions":        12,
    "policy_check":           13,
    "decide_next_step":       14,
    "pause_for_human_review": 15,
    "apply_human_review":     16,
    "finalize_ticket":        17,
    "escalate_case":          18,
    "record_audit_event":     19,
    "record_eval_signal":     20,
}


# ── Deterministic helper ───────────────────────────────────────────────────────

def _detect_category(subject: str, body: str) -> tuple[str, str, float]:
    text = f"{subject} {body}".lower()
    best_cat, best_sub, best_score = "general", "inquiry", 0
    for cat, keywords in _CAT_MAP.items():
        score = sum(1 for kw in keywords if kw in text)
        if score > best_score:
            best_score, best_cat, best_sub = score, cat, keywords[0]
    confidence = min(0.5 + best_score * 0.1, 0.9) if best_cat != "general" else 0.3
    return best_cat, best_sub, confidence


# ── Nodes ──────────────────────────────────────────────────────────────────────

async def ingest_ticket(state: TicketState) -> dict:
    """Validate and sanitize pipeline inputs."""
    started = datetime.now(timezone.utc)
    log.info("ingest_ticket ticket=%s run=%s", state["ticket_id"], state["run_id"])

    if not state.get("subject") or not state.get("body"):
        sl = _make_step_log("ingest_ticket", SEQ["ingest_ticket"], started,
                            {}, {"error": "missing_input"})
        return {"pipeline_status": "failed", "pipeline_error": "subject and body are required",
                "step_logs": [sl]}

    from agent.sanitize import sanitize_fields
    cleaned, warnings = sanitize_fields(
        subject=state.get("subject", ""),
        body=state.get("body", ""),
    )
    if warnings:
        log.warning("ingest_ticket sanitizer warnings ticket=%s warnings=%s",
                    state["ticket_id"], warnings)

    updates: dict = {"pipeline_status": "running"}
    if cleaned.get("subject"):
        updates["subject"] = cleaned["subject"]
    if cleaned.get("body"):
        updates["body"] = cleaned["body"]
    if warnings:
        updates["risk_flags"] = [w for w in warnings if "INJECTION" in w]

    sl = _make_step_log("ingest_ticket", SEQ["ingest_ticket"], started,
                        {"subject_len": len(state.get("subject", ""))},
                        {"warnings": warnings})
    updates["step_logs"] = [sl]
    return updates


async def normalize_ticket(state: TicketState) -> dict:
    """LLM: detect language, clean text, summarise intent. Falls back to rule-based."""
    started = datetime.now(timezone.utc)
    subject = state["subject"].strip()
    body    = state["body"].strip()

    user_content = NORMALIZE_USER.format(subject=subject[:500], body=body[:1500])
    result, meta = await llm_call(
        system=NORMALIZE_SYSTEM,
        user=user_content,
        tag="normalize",
        prompt_version=NORMALIZE_PROMPT_VERSION,
        max_tokens=512,
        temperature=0.1,
    )

    if result is not None:
        result = _validate_schema(
            result,
            {"normalized_subject", "normalized_body", "intent_summary", "detected_language"},
            "normalize",
            meta,
        )

    full_prompt = _capture_full_prompt(NORMALIZE_SYSTEM, user_content)

    if result is not None:
        norm_subject = str(result.get("normalized_subject") or subject)[:200]
        norm_body    = str(result.get("normalized_body")    or body)[:2000]
        intent       = str(result.get("intent_summary")     or subject[:150])[:150]
        lang         = result.get("detected_language", "en")
        if lang not in ("zh", "en", "other"):
            lang = "en"
        skipped = False
    else:
        # Deterministic fallback
        has_cjk = bool(re.search(r"[\u4e00-\u9fff\u3040-\u30ff]", f"{subject} {body}"))
        norm_subject = subject
        norm_body    = body
        intent       = subject[:150]
        lang         = "zh" if has_cjk else "en"
        skipped      = True

    sl = _make_step_log(
        "normalize_ticket", SEQ["normalize_ticket"], started,
        {"subject_len": len(subject), "body_len": len(body)},
        {"lang": lang, "skipped": skipped, "prompt_version": NORMALIZE_PROMPT_VERSION},
        meta,
        full_prompt,
    )
    return {
        "normalized_subject":      norm_subject,
        "normalized_body":         norm_body,
        "intent_summary":          intent,
        "detected_language":       lang,
        "normalize_skipped":       skipped,
        "step_logs":               [sl],
        "total_prompt_tokens":     meta.prompt_tokens,
        "total_completion_tokens": meta.completion_tokens,
    }


async def classify_ticket(state: TicketState) -> dict:
    """LLM: structured category/confidence output. Falls back to keyword rules."""
    started  = datetime.now(timezone.utc)
    subject  = state.get("normalized_subject") or state["subject"]
    body_txt = state.get("normalized_body")    or state["body"]

    user_content = CLASSIFY_USER.format(subject=subject[:300], body=body_txt[:1200])
    result, meta = await llm_call(
        system=CLASSIFY_SYSTEM,
        user=user_content,
        tag="classify",
        prompt_version=CLASSIFY_PROMPT_VERSION,
        max_tokens=256,
        temperature=0.1,
    )

    if result is not None:
        result = _validate_schema(
            result,
            {"category", "sub_category", "confidence", "reasoning"},
            "classify",
            meta,
        )

    full_prompt = _capture_full_prompt(CLASSIFY_SYSTEM, user_content)

    if result is not None:
        cat = str(result.get("category", "general"))
        if cat not in _CAT_MAP and cat != "general":
            cat = "general"
        sub  = str(result.get("sub_category") or "inquiry")[:64]
        conf = float(result.get("confidence", 0.5))
        conf = max(0.0, min(1.0, conf))
        rsn  = str(result.get("reasoning") or f"LLM classification: {cat}")[:300]
        failed = False
    else:
        cat, sub, conf = _detect_category(subject, body_txt)
        rsn    = f"Rule-based fallback: matched category {cat!r}"
        failed = False

    sl = _make_step_log(
        "classify_ticket", SEQ["classify_ticket"], started,
        {"subject_len": len(subject)},
        {"category": cat, "confidence": conf, "prompt_version": CLASSIFY_PROMPT_VERSION,
         "llm_used": result is not None},
        meta,
        full_prompt,
    )
    return {
        "category":                   cat,
        "sub_category":               sub,
        "classification_confidence":  conf,
        "classification_reasoning":   rsn,
        "classify_failed":            failed,
        "step_logs":                  [sl],
        "total_prompt_tokens":        meta.prompt_tokens,
        "total_completion_tokens":    meta.completion_tokens,
    }


async def score_priority(state: TicketState) -> dict:
    """LLM: structured priority output. Falls back to regex rules."""
    started  = datetime.now(timezone.utc)
    subject  = state.get("normalized_subject") or state["subject"]
    body_txt = state.get("normalized_body")    or state["body"]
    category = state.get("category", "general")

    user_content = PRIORITY_USER.format(category=category, subject=subject[:300], body=body_txt[:800])
    result, meta = await llm_call(
        system=PRIORITY_SYSTEM,
        user=user_content,
        tag="priority",
        prompt_version=PRIORITY_PROMPT_VERSION,
        max_tokens=128,
        temperature=0.1,
    )

    if result is not None:
        result = _validate_schema(result, {"priority", "urgency_reason"}, "priority", meta)

    full_prompt = _capture_full_prompt(PRIORITY_SYSTEM, user_content)

    if result is not None:
        prio = str(result.get("priority", "LOW")).upper()
        if prio not in ("LOW", "MEDIUM", "HIGH", "URGENT"):
            prio = "LOW"
        rsn    = str(result.get("urgency_reason") or f"LLM priority: {prio}")[:200]
        method = "llm"
    else:
        text = f"{subject} {body_txt}"
        if _URGENT_RE.search(text):
            prio, rsn = "URGENT", "Urgent keyword detected"
        elif _HIGH_RE.search(text):
            prio, rsn = "HIGH", "High-priority keyword detected"
        elif (state.get("classification_confidence") or 0) > 0.7:
            prio, rsn = "MEDIUM", "High-confidence classification"
        else:
            prio, rsn = "LOW", "No urgency signals"
        method = "rule"

    sl = _make_step_log(
        "score_priority", SEQ["score_priority"], started,
        {"category": category},
        {"priority": prio, "method": method, "prompt_version": PRIORITY_PROMPT_VERSION,
         "llm_used": result is not None},
        meta,
        full_prompt,
    )
    return {
        "priority":                prio,
        "urgency_reason":          rsn,
        "priority_method":         method,
        "step_logs":               [sl],
        "total_prompt_tokens":     meta.prompt_tokens,
        "total_completion_tokens": meta.completion_tokens,
    }


async def score_risk(state: TicketState) -> dict:
    """LLM: structured risk flags. Falls back to regex rules."""
    started  = datetime.now(timezone.utc)
    subject  = state.get("normalized_subject") or state["subject"]
    body_txt = state.get("normalized_body")    or state["body"]
    category = state.get("category", "general")
    priority = state.get("priority", "LOW")

    ALLOWED_FLAGS = frozenset({
        "LEGAL_THREAT", "PII_DETECTED", "URGENT_PRIORITY", "PROFANITY",
        "FRAUD_SUSPICION", "SENSITIVE_DATA", "ACCOUNT_COMPROMISE", "REPEATED_CONTACT",
    })

    user_content = RISK_USER.format(category=category, priority=priority,
                                    subject=subject[:300], body=body_txt[:800])
    result, meta = await llm_call(
        system=RISK_SYSTEM,
        user=user_content,
        tag="risk",
        prompt_version=RISK_PROMPT_VERSION,
        max_tokens=256,
        temperature=0.0,
    )

    if result is not None:
        result = _validate_schema(result, {"risk_flags", "risk_level", "requires_human"}, "risk", meta)

    full_prompt = _capture_full_prompt(RISK_SYSTEM, user_content)

    if result is not None:
        raw_flags = result.get("risk_flags") or []
        flags = [f for f in raw_flags if f in ALLOWED_FLAGS]
        rl    = str(result.get("risk_level", "NONE")).upper()
        if rl not in ("NONE", "LOW", "MEDIUM", "HIGH"):
            rl = "NONE"
        rh  = bool(result.get("requires_human", False))
        rsm = str(result.get("risk_summary") or f"LLM risk: {rl}")[:200]
    else:
        text = f"{subject} {body_txt}"
        flags = []
        if _LEGAL_RE.search(text):
            flags.append("LEGAL_THREAT")
        if _PII_RE.search(text):
            flags.append("PII_DETECTED")
        if priority == "URGENT":
            flags.append("URGENT_PRIORITY")
        if "LEGAL_THREAT" in flags or "PII_DETECTED" in flags:
            rl, rh = "HIGH", True
        elif "URGENT_PRIORITY" in flags:
            rl, rh = "MEDIUM", True
        elif flags:
            rl, rh = "LOW", False
        else:
            rl, rh = "NONE", False
        rsm = f"Rule-based fallback: flags={flags}" if flags else "No risk flags"

    sl = _make_step_log(
        "score_risk", SEQ["score_risk"], started,
        {"priority": priority},
        {"risk_level": rl, "flags": flags, "prompt_version": RISK_PROMPT_VERSION,
         "llm_used": result is not None},
        meta,
        full_prompt,
    )
    return {
        "risk_flags":              flags,
        "risk_level":              rl,
        "requires_human":          rh,
        "risk_summary":            rsm,
        "step_logs":               [sl],
        "total_prompt_tokens":     meta.prompt_tokens,
        "total_completion_tokens": meta.completion_tokens,
    }


async def merge_scores(state: TicketState) -> dict:
    return {}


# ── Retrieval helpers ─────────────────────────────────────────────────────────

# Category-specific expansion terms used to augment the retrieval query.
_CAT_EXPANSION: dict[str, str] = {
    "billing":   "payment invoice charge refund subscription fee cancel",
    "account":   "login access password authentication account 2fa reset",
    "technical": "error problem issue troubleshoot fix bug crash",
    "shipping":  "delivery tracking package order status arrived",
    "general":   "",
}


def _build_retrieval_query(state: TicketState) -> str:
    """Build the best first-pass retrieval query for this ticket.

    Strategy (priority):
    1. Use LLM-generated *intent_summary* as the semantic anchor (precise).
    2. Augment with category-specific expansion terms for better recall.
    3. Fall back to subject + expansion when intent_summary is absent.

    Returns a query string ≤ 500 chars.
    """
    intent = (state.get("intent_summary") or "").strip()
    subject = (state.get("normalized_subject") or state.get("subject", "")).strip()
    category = state.get("category") or "general"
    expansion = _CAT_EXPANSION.get(category, "")

    if intent:
        parts = [intent, expansion] if expansion else [intent]
    else:
        parts = [p for p in [subject, expansion] if p]

    return " ".join(parts)[:500].strip()


async def route_knowledge_domain(state: TicketState) -> dict:
    """Map ticket category to knowledge domain + ChromaDB metadata filter."""
    cat = state.get("category") or "general"
    domain_map = {
        "billing": "billing",
        "account": "account",
        "technical": "technical",
        "shipping": "shipping",
        "general": "general",
    }
    domain = domain_map.get(cat, "general")
    return {
        "knowledge_domain": domain,
        "metadata_filter": {"domain": domain},
    }


async def retrieve_knowledge(state: TicketState) -> dict:
    """Hybrid KB search (vector + keyword + rerank).

    First pass: uses *_build_retrieval_query* (intent + category expansion).
    Retry pass: uses *rewritten_query* produced by *rewrite_query_if_needed*.

    Emits a retrieval_trace record per pass so the full hybrid search
    provenance is queryable.  Never blocks the pipeline — returns [] on error.
    """
    started = datetime.now(timezone.utc)
    is_rewrite = bool(state.get("rewritten_query")) and (state.get("rewrite_count") or 0) > 0

    if is_rewrite:
        query = state["rewritten_query"]  # type: ignore[index]
    else:
        query = _build_retrieval_query(state)

    metadata_filter = state.get("metadata_filter")

    try:
        from config import get_settings
        n = get_settings().kb_retrieval_n_results
    except Exception:
        n = 6

    chunks = []
    try:
        from retrieval.search import search_kb
        chunks = await search_kb(query=query, n_results=n, metadata_filter=metadata_filter)
        log.debug(
            "retrieve_knowledge pass=%s chunks=%d query=%r",
            "rewrite" if is_rewrite else "first",
            len(chunks),
            query[:60],
        )
    except Exception as exc:
        log.warning("retrieve_knowledge failed: %s", exc)

    # Build per-pass trace record for full hybrid search provenance
    trace_record: dict = {
        "pass": "rewrite" if is_rewrite else "first",
        "query": query,
        "domain": state.get("knowledge_domain"),
        "n_requested": n,
        "n_returned": len(chunks),
        "top_chunks": [
            {
                "chunk_id": c.id,
                "source": c.source,
                "similarity": round(c.similarity, 4),
                "rrf_score": round(getattr(c, "rrf_score", 0.0), 4),
                "rerank_score": round(getattr(c, "rerank_score", 0.0), 4),
                "vector_rank": getattr(c, "vector_rank", -1),
                "keyword_rank": getattr(c, "keyword_rank", -1),
                "excerpt": c.content[:150],
            }
            for c in chunks[:5]
        ],
    }

    sl = _make_step_log(
        "retrieve_knowledge", SEQ["retrieve_knowledge"], started,
        {"query": query[:120], "is_rewrite": is_rewrite, "domain": state.get("knowledge_domain")},
        {"chunks_returned": len(chunks), "top_rerank": trace_record["top_chunks"][:2]},
    )
    return {
        "retrieved_chunks": chunks,
        "retrieval_query": query,
        "retrieval_queries": [query],
        "retrieval_trace": [trace_record],
        "step_logs": [sl],
    }


async def grade_retrieval(state: TicketState) -> dict:
    """Score, deduplicate, and classify the quality of retrieved chunks.

    Scoring formula (per chunk):
        base  = 0.65 × cosine_similarity + 0.35 × idf_keyword_overlap
        score = base
                + 0.05  (bonus: matching terms appear in first third of chunk)
                − 0.15  (penalty: chunk domain ≠ expected knowledge domain)
                − 0.10  (penalty: very short chunk < 50 chars)

    De-duplication: chunks sharing a *chunk_id* or with Jaccard word-overlap
    > 0.85 to an already-accepted chunk are dropped.

    Quality tiers (based on best score):
        good       ≥ 0.65  — high-confidence evidence
        acceptable ≥ 0.40  — usable with caution
        poor       > 0.00  — below threshold, trigger rewrite
        empty            — no chunks returned

    *first_retrieval_quality* is written only on the first grading pass so
    the eval layer can compare pre-rewrite vs post-rewrite quality.
    """
    started = datetime.now(timezone.utc)
    chunks = state.get("retrieved_chunks") or []

    if not chunks:
        sl = _make_step_log(
            "grade_retrieval", SEQ["grade_retrieval"], started,
            {"chunks_in": 0}, {"quality": "empty"},
        )
        out: dict = {
            "graded_chunks": [],
            "retrieval_quality": "empty",
            "grade_skipped": False,
            "step_logs": [sl],
        }
        if state.get("first_retrieval_quality") is None:
            out["first_retrieval_quality"] = "empty"
        return out

    subject = (state.get("normalized_subject") or state.get("subject", "")).lower()
    body_text = (state.get("normalized_body") or state.get("body", "")).lower()
    query_words = set(f"{subject} {body_text}".split()) - _STOP_WORDS
    expected_domain = state.get("knowledge_domain") or "general"

    # IDF-style weight: longer, rarer terms count more
    def _idf_overlap(chunk_content: str) -> float:
        content_words = set(chunk_content.lower().split()) - _STOP_WORDS
        if not query_words:
            return 0.0
        matches = query_words & content_words
        # Weight by term length as a proxy for specificity
        weighted = sum(len(w) for w in matches)
        total = sum(len(w) for w in query_words)
        return weighted / max(total, 1)

    def _position_bonus(chunk_content: str) -> float:
        """Bonus when matching terms appear early in the chunk (topic sentence)."""
        first_third = chunk_content[: max(len(chunk_content) // 3, 50)].lower()
        first_words = set(first_third.split()) - _STOP_WORDS
        return 0.05 if bool(query_words & first_words) else 0.0

    # De-duplicate: keep first seen chunk_id, skip near-duplicates by Jaccard
    seen_ids: set[str] = set()
    seen_word_sets: list[set[str]] = []
    deduped: list = []

    for chunk in chunks:
        if chunk.id in seen_ids:
            continue
        cwords = set(chunk.content.lower().split()) - _STOP_WORDS
        # Check Jaccard against already-accepted chunks
        is_dup = any(
            len(cwords & existing) / max(len(cwords | existing), 1) > 0.85
            for existing in seen_word_sets
        )
        if is_dup:
            log.debug("grade_retrieval: dedup chunk %s", chunk.id)
            continue
        seen_ids.add(chunk.id)
        seen_word_sets.append(cwords)
        deduped.append(chunk)

    graded: list[GradedChunk] = []
    try:
        from config import get_settings
        min_rel = get_settings().kb_grade_min_relevance
    except Exception:
        min_rel = 0.4

    for i, chunk in enumerate(deduped):
        overlap = _idf_overlap(chunk.content)
        pos_bonus = _position_bonus(chunk.content)

        # Hybrid scoring: rerank_score (when available) replaces heuristic similarity
        chunk_rerank = getattr(chunk, "rerank_score", None)
        chunk_rrf    = getattr(chunk, "rrf_score", None)
        if chunk_rerank is not None and chunk_rerank > 0.0:
            # Trust the LLM reranker; blend with overlap for local relevance
            base = 0.70 * chunk_rerank + 0.30 * overlap
            reason_parts = [
                f"rerank={chunk_rerank:.2f}",
                f"rrf={chunk_rrf:.4f}" if chunk_rrf is not None else "",
                f"idf_overlap={overlap:.2f}",
            ]
        else:
            # Fallback to heuristic (no rerank available — test mode or API skip)
            base = 0.65 * chunk.similarity + 0.35 * overlap
            reason_parts = [f"sim={chunk.similarity:.2f}", f"idf_overlap={overlap:.2f}"]

        # Domain mismatch penalty
        chunk_domain = getattr(chunk, "domain", "unknown")
        domain_penalty = 0.15 if (
            chunk_domain not in ("unknown", expected_domain)
            and expected_domain != "general"
        ) else 0.0

        # Very short chunk penalty (likely a heading or fragment)
        length_penalty = 0.10 if len(chunk.content.strip()) < 50 else 0.0

        if pos_bonus:
            reason_parts.append("early_match")
        if domain_penalty:
            reason_parts.append(f"domain_mismatch({chunk_domain}≠{expected_domain})")
        if length_penalty:
            reason_parts.append("short_chunk")

        score = max(0.0, min(1.0, base + pos_bonus - domain_penalty - length_penalty))

        # Extract best-matching excerpt (first 300 chars containing a query term)
        excerpt = _extract_excerpt(chunk.content, query_words)

        label = chr(65 + min(i, 25))  # A … Z
        graded.append(
            GradedChunk(
                chunk_id=chunk.id,
                content=chunk.content,
                source=chunk.source,
                similarity=chunk.similarity,
                relevance_score=round(score, 4),
                relevance_reason=", ".join(p for p in reason_parts if p),
                citation_label=label,
                excerpt=excerpt,
                rerank_score=round(chunk_rerank or 0.0, 4),
                rrf_score=round(chunk_rrf or 0.0, 4),
                vector_rank=getattr(chunk, "vector_rank", -1),
                keyword_rank=getattr(chunk, "keyword_rank", -1),
            )
        )

    graded.sort(key=lambda c: c.relevance_score, reverse=True)

    top = graded[0].relevance_score if graded else 0.0
    if top >= 0.65:
        quality = "good"
    elif top >= min_rel:
        quality = "acceptable"
    elif graded:
        # Chunks were returned but scored too low — trigger rewrite
        quality = "poor"
    else:
        quality = "empty"

    sl = _make_step_log(
        "grade_retrieval", SEQ["grade_retrieval"], started,
        {"chunks_in": len(chunks), "after_dedup": len(deduped)},
        {"quality": quality, "top_score": top, "graded": len(graded)},
    )
    out = {
        "graded_chunks": graded,
        "retrieval_quality": quality,
        "grade_skipped": False,
        "step_logs": [sl],
    }
    # Record first-pass quality before any rewrite
    if state.get("first_retrieval_quality") is None:
        out["first_retrieval_quality"] = quality
    return out


async def rewrite_query_if_needed(state: TicketState) -> dict:
    """LLM-based query rewrite with deterministic fallback.

    Called only when grade_retrieval returns 'poor' or 'empty'.
    Attempts an LLM reformulation (semantic expansion / paraphrase) first;
    falls back to a deterministic category-expansion rewrite on failure.

    Appends the new query to *retrieval_queries* via the append reducer.
    """
    started = datetime.now(timezone.utc)
    subject  = state.get("normalized_subject") or state.get("subject", "")
    body_text = state.get("normalized_body")   or state.get("body", "")
    category  = state.get("category", "general")
    domain    = state.get("knowledge_domain", "general")
    intent    = state.get("intent_summary") or subject
    original  = state.get("retrieval_query") or _build_retrieval_query(state)
    quality   = state.get("retrieval_quality") or "poor"

    rewritten: str | None = None
    strategy  = "deterministic_fallback"
    meta = LLMCallMeta()

    # Include operator hint (from reject) when present
    hint = state.get("operator_hint") or ""
    hint_line = f"\nOperator hint: {hint}" if hint else ""

    # ── LLM rewrite attempt ──────────────────────────────────────────────────
    user_content = REWRITE_USER.format(
        domain=domain,
        category=category,
        intent=intent[:150],
        original_query=original[:200],
        quality=quality,
    ) + hint_line
    result, meta = await llm_call(
        system=REWRITE_SYSTEM,
        user=user_content,
        tag="rewrite",
        prompt_version=REWRITE_PROMPT_VERSION,
    )

    if result is not None:
        result = _validate_schema(result, {"query"}, "rewrite", meta)

    full_prompt = _capture_full_prompt(REWRITE_SYSTEM, user_content)

    if result and result.get("query") and len(result["query"].strip()) > 10:
        rewritten = result["query"].strip()[:500]
        strategy  = result.get("strategy", "llm_rewrite")

    # ── Deterministic fallback ───────────────────────────────────────────────
    if not rewritten:
        expansion = _CAT_EXPANSION.get(category, "")
        sentences = [
            s.strip()
            for s in body_text.replace("\n", ". ").split(".")
            if len(s.strip()) > 20
        ]
        body_excerpt = " ".join(sentences[:2])[:200]
        parts = [p for p in [intent, expansion, body_excerpt] if p]
        rewritten = " ".join(parts)[:500]
        strategy   = "deterministic_expansion"

    new_count = (state.get("rewrite_count") or 0) + 1
    sl = _make_step_log(
        "rewrite_query_if_needed", SEQ["rewrite_query_if_needed"], started,
        {"original_query": original[:80], "quality": quality, "strategy": strategy},
        {"rewritten_query": rewritten[:80], "rewrite_count": new_count},
        meta,
        full_prompt,
    )
    return {
        "rewrite_count":    new_count,
        "rewritten_query":  rewritten,
        "rewrite_reasoning": f"strategy={strategy!r}",
        "retrieval_queries": [rewritten],
        "step_logs": [sl],
        "total_prompt_tokens":     meta.prompt_tokens,
        "total_completion_tokens": meta.completion_tokens,
    }


async def draft_response(state: TicketState) -> dict:
    """LLM draft with citation references. Falls back to template on failure."""
    started   = datetime.now(timezone.utc)
    cat       = state.get("category", "general")
    subject   = state.get("normalized_subject") or state.get("subject", "your inquiry")
    body_text = state.get("normalized_body")    or state.get("body", "")
    graded    = state.get("graded_chunks") or []

    try:
        from config import get_settings
        threshold = get_settings().kb_grade_min_relevance
    except Exception:
        threshold = 0.4

    useful = [c for c in graded if c.relevance_score >= threshold][:3]
    citations: list[dict] = []
    context_parts: list[str] = []
    for chunk in useful:
        citations.append({
            "citation_label":  chunk.citation_label,
            "source":          chunk.source,
            "chunk_id":        chunk.chunk_id,
            "excerpt":         chunk.excerpt or chunk.content[:300],
            "relevance_score": round(chunk.relevance_score, 4),
            "rerank_score":    round(chunk.rerank_score,    4),
            "rrf_score":       round(chunk.rrf_score,       4),
            "vector_rank":     chunk.vector_rank,
            "keyword_rank":    chunk.keyword_rank,
        })
        context_parts.append(f"[{chunk.citation_label}] {chunk.content}")

    context_text = "\n\n".join(context_parts)
    draft_text: str | None = None
    draft_type = "template"
    meta = LLMCallMeta()

    # Include operator hint (from reject) in draft prompt when present
    hint_line = ""
    hint = state.get("operator_hint") or ""
    if hint:
        hint_line = f"\n\nOperator instruction: {hint}"

    if context_text:
        user_content = DRAFT_USER.format(
            subject=subject[:300], body=body_text[:800],
            category=cat, context_text=context_text[:2000],
        ) + hint_line
        result, meta = await llm_call(
            system=DRAFT_SYSTEM,
            user=user_content,
            tag="draft",
            prompt_version=DRAFT_PROMPT_VERSION,
            max_tokens=600,
            temperature=0.3,
            parse_json=False,
        )
        full_prompt = _capture_full_prompt(DRAFT_SYSTEM, user_content)
        if result is not None:
            draft_text = result.get("content", "").strip() or None
            if draft_text:
                draft_type = "llm"
    else:
        full_prompt = None

    # Template fallback
    if not draft_text:
        if useful:
            cit_refs   = " ".join(f"[{c.citation_label}]" for c in useful)
            draft_text = (
                f"Thank you for contacting us regarding: {subject}.\n\n"
                f"Based on our knowledge base {cit_refs}, we can address your {cat} inquiry. "
                "Our team will review your request and follow up within 1-2 business days.\n\n"
                "Best regards,\nSupport Team"
            )
        else:
            draft_text = (
                f"Thank you for contacting us regarding: {subject}.\n\n"
                f"We have received your {cat} request and our team is reviewing it. "
                "We will respond within 1-2 business days.\n\n"
                "Best regards,\nSupport Team"
            )
        draft_type = "template"

    sl = _make_step_log(
        "draft_response", SEQ["draft_response"], started,
        {"category": cat, "useful_chunks": len(useful)},
        {"draft_type": draft_type, "char_count": len(draft_text or ""),
         "citations": len(citations), "prompt_version": DRAFT_PROMPT_VERSION},
        meta,
        full_prompt,
    )
    return {
        "draft_content":           draft_text,
        "draft_citations":         citations,
        "draft_char_count":        len(draft_text),
        "draft_failed":            False,
        "draft_type":              draft_type,
        "step_logs":               [sl],
        "total_prompt_tokens":     meta.prompt_tokens,
        "total_completion_tokens": meta.completion_tokens,
    }


async def suggest_actions(state: TicketState) -> dict:
    """Suggest primary operator action based on risk and pipeline state."""
    started = datetime.now(timezone.utc)
    requires_human = state.get("requires_human") or state.get("risk_level") in ("HIGH", "MEDIUM")
    action = "ESCALATE" if requires_human else "SEND_REPLY"
    sl = _make_step_log(
        "suggest_actions", SEQ["suggest_actions"], started,
        {"risk_level": state.get("risk_level"), "requires_human": state.get("requires_human")},
        {"primary_action": action},
    )
    return {"primary_action": action, "secondary_actions": [], "action_reasoning": "Rule-based", "step_logs": [sl]}


async def policy_check(state: TicketState) -> dict:
    """Separate blocking flags (force HITL) from warning flags (advisory)."""
    started = datetime.now(timezone.utc)
    all_flags = state.get("risk_flags") or []
    blocking = [f for f in all_flags if f in ("LEGAL_THREAT", "PII_DETECTED")]
    warnings = [f for f in all_flags if f not in blocking]
    passed = len(blocking) == 0
    sl = _make_step_log(
        "policy_check", SEQ["policy_check"], started,
        {"risk_flags": all_flags},
        {"blocking_flags": blocking, "policy_passed": passed},
    )
    return {
        "policy_flags": all_flags,
        "blocking_flags": blocking,
        "warning_flags": warnings,
        "policy_passed": passed,
        "step_logs": [sl],
    }


async def decide_next_step(state: TicketState) -> dict:
    """HITL vs AUTO_DRAFT decision matrix from workflow.md."""
    started = datetime.now(timezone.utc)
    reasons: list[str] = []

    if not state.get("policy_passed", True):
        reasons.append(f"Policy violation: {state.get('blocking_flags')}")
    if state.get("requires_human"):
        reasons.append(f"Risk={state.get('risk_level')}: {state.get('risk_summary')}")
    if state.get("classify_failed"):
        reasons.append("Classification failed")

    conf = state.get("classification_confidence") or 0.0
    try:
        from config import get_settings
        threshold = get_settings().hitl_confidence_threshold
    except Exception:
        threshold = 0.75

    if conf < threshold:
        reasons.append(f"Low confidence: {conf:.2f} < threshold {threshold:.2f}")

    next_step = "HITL" if reasons else "AUTO_DRAFT"
    hitl_reason = reasons[0] if reasons else None
    sl = _make_step_log(
        "decide_next_step", SEQ["decide_next_step"], started,
        {"confidence": conf, "requires_human": state.get("requires_human"), "policy_passed": state.get("policy_passed")},
        {"next_step": next_step, "hitl_reason": hitl_reason},
    )
    if reasons:
        return {
            "next_step": "HITL",
            "hitl_reason": hitl_reason,
            "secondary_hitl_reasons": reasons[1:],
            "step_logs": [sl],
        }
    return {"next_step": "AUTO_DRAFT", "hitl_reason": None, "secondary_hitl_reasons": [], "step_logs": [sl]}


async def pause_for_human_review(state: TicketState) -> dict:
    """HITL: pipeline hands off to operator.

    State contract on exit:
      - next_step == 'HITL'
      - hitl_reason is set
      - pipeline_status == 'completed'
    Worker sets ticket.status = 'PENDING_REVIEW'.
    """
    started = datetime.now(timezone.utc)
    log.info(
        "HITL pause ticket=%s reason=%r blocking=%s",
        state["ticket_id"], state.get("hitl_reason"), state.get("blocking_flags"),
    )
    sl = _make_step_log(
        "pause_for_human_review", SEQ["pause_for_human_review"], started,
        {"hitl_reason": state.get("hitl_reason"), "blocking_flags": state.get("blocking_flags")},
        {"pipeline_status": "completed"},
    )
    return {"pipeline_status": "completed", "step_logs": [sl]}


async def apply_human_review(state: TicketState) -> dict:
    """Re-entry point after operator review decision (checkpoint/resume contract).

    State contract:
      INPUT  —  state["review_action"]:  'approved' | 'rejected' | 'escalated'
                state["reject_context"]: optional dict:
                  { reject_reason: str,
                    resume_from:   'draft_response' | 'retrieve_knowledge' | 'rewrite_query_if_needed',
                    operator_hint: str }   ← fed into next rewrite/draft attempt

      OUTPUT (approved / escalated)  — pipeline_status: 'completed'
      OUTPUT (rejected, draft-only)  — clears draft fields only; keeps retrieval.
      OUTPUT (rejected, full-rerun)  — clears retrieval + draft + rewrite state.
    """
    review_action: str  = state.get("review_action", "approved")  # type: ignore[attr-defined]
    reject_ctx: dict    = state.get("reject_context") or {}
    resume_from: str    = reject_ctx.get("resume_from", "draft_response")
    operator_hint: str  = reject_ctx.get("operator_hint", "")

    log.info(
        "apply_human_review ticket=%s action=%s resume_from=%s",
        state["ticket_id"], review_action, resume_from,
    )

    if review_action == "rejected":
        updates: dict = {
            "pipeline_status": "running",
            "operator_hint":   operator_hint,
        }
        if resume_from in ("retrieve_knowledge", "rewrite_query_if_needed"):
            # Full retrieval redo — clear everything downstream
            updates.update({
                "retrieved_chunks":       [],
                "graded_chunks":          [],
                "retrieval_quality":      None,
                "first_retrieval_quality": None,
                "rewrite_count":          0,
                "rewritten_query":        None,
                "draft_content":          None,
                "draft_citations":        [],
                "draft_char_count":       0,
                "draft_failed":           False,
            })
        else:
            # draft_response redo — keep retrieval, regenerate draft only
            updates.update({
                "draft_content":    None,
                "draft_citations":  [],
                "draft_char_count": 0,
                "draft_failed":     False,
            })
        return updates

    # approved or escalated → pipeline complete
    return {"pipeline_status": "completed"}


async def finalize_ticket(state: TicketState) -> dict:
    """AUTO_DRAFT path: pipeline complete, draft is ready for automated send."""
    started = datetime.now(timezone.utc)
    citations = state.get("draft_citations") or []
    log.info(
        "AUTO_DRAFT ticket=%s draft_type=%s citations=%d",
        state["ticket_id"],
        state.get("draft_type"),
        len(citations),
    )
    sl = _make_step_log(
        "finalize_ticket", SEQ["finalize_ticket"], started,
        {"draft_type": state.get("draft_type"), "citation_count": len(citations)},
        {"pipeline_status": "completed"},
    )
    return {"pipeline_status": "completed", "step_logs": [sl]}


async def escalate_case(state: TicketState) -> dict:
    """
    Escalation node — sets escalation reason for persistence by worker.
    Called when blocking policy flags are found during decide_next_step.
    Currently routes through pause_for_human_review; here for documentation.
    """
    reason = state.get("hitl_reason") or "Policy violation"
    return {"risk_summary": f"ESCALATED: {reason}", "pipeline_status": "completed"}


async def record_audit_event(state: TicketState) -> dict:
    """Side-effect: DB writes are handled by agent_worker post-processing."""
    started = datetime.now(timezone.utc)
    sl = _make_step_log(
        "record_audit_event", SEQ["record_audit_event"], started,
        {"ticket_id": state.get("ticket_id")},
        {},
    )
    return {"step_logs": [sl]}


async def record_eval_signal(state: TicketState) -> dict:
    """Collect eval metrics from final pipeline state → state["eval_signal"].

    The worker reads state["eval_signal"] after ainvoke() and persists to
    eval_results table.

    Retrieval metrics added here to support HITL-rate analysis:
      first_hit_quality   — quality before any rewrite attempt
      final_hit_quality   — quality after all rewrites
      rewrite_attempted   — whether the rewrite path was taken
      rewrite_count       — how many rewrites were performed
      queries_tried       — ordered list of all queries attempted
      chunk_sources       — distinct sources cited in the draft
      domain_mismatches   — how many graded chunks came from wrong domain

    Governance metrics (Phase 6):
      prompt_version      — CLASSIFY_PROMPT_VERSION (canonical version)
      model_name          — model used in classify node
      temperature         — temperature used in classify node
      max_tokens          — max_tokens used in classify node
      total_duration_ms   — sum of all step log durations
      llm_call_count      — successful LLM calls (model set, no error)
      schema_error_count  — schema validation violations across run
    """
    import json

    chunks  = state.get("retrieved_chunks") or []
    graded  = state.get("graded_chunks") or []
    citations = state.get("draft_citations") or []
    queries   = state.get("retrieval_queries") or []
    expected_domain = state.get("knowledge_domain") or "general"

    # Distinct sources from final draft citations
    chunk_sources = list({c.get("source", "unknown") for c in citations})

    # Domain mismatch count in final graded chunks
    raw_domain_map = {ch.id: getattr(ch, "domain", "unknown") for ch in chunks}
    domain_mismatches = sum(
        1 for gc in graded
        if raw_domain_map.get(gc.chunk_id, expected_domain) not in (expected_domain, "unknown")
        and expected_domain != "general"
    )

    first_quality  = state.get("first_retrieval_quality") or state.get("retrieval_quality")
    final_quality  = state.get("retrieval_quality")
    rewrite_count  = state.get("rewrite_count") or 0

    # ── Governance: aggregate from step_logs ─────────────────────────────────
    step_logs = state.get("step_logs") or []

    total_duration_ms = sum(getattr(sl, "duration_ms", 0) or 0 for sl in step_logs)
    llm_call_count    = sum(1 for sl in step_logs if getattr(sl, "llm_model", None) and not getattr(sl, "error", None))
    schema_error_count = sum(1 for sl in step_logs if getattr(sl, "error_type", None) == "schema_violation")

    # Use classify_ticket step for canonical model/temperature/max_tokens
    classify_sl = next((sl for sl in step_logs if getattr(sl, "node_name", "") == "classify_ticket"), None)
    model_name   = getattr(classify_sl, "llm_model", None) if classify_sl else None
    temperature  = getattr(classify_sl, "temperature", None) if classify_sl else None
    max_tokens_v = getattr(classify_sl, "max_tokens", None) if classify_sl else None
    # Fallback: first step with a model set
    if not model_name:
        first_llm = next((sl for sl in step_logs if getattr(sl, "llm_model", None)), None)
        model_name = getattr(first_llm, "llm_model", None) if first_llm else None

    eval_signal: dict = {
        # Classification
        "predicted_category":     state.get("category"),
        "predicted_sub_category": state.get("sub_category"),
        "classify_confidence":    state.get("classification_confidence"),
        # Retrieval quality — first vs final
        "first_hit_quality":  first_quality,
        "final_hit_quality":  final_quality,
        "rewrite_attempted":  rewrite_count > 0,
        "rewrite_count":      rewrite_count,
        "queries_tried":      json.dumps(queries),
        # Evidence quality
        "chunks_retrieved":   len(chunks),
        "max_similarity":     max((getattr(c, "similarity", 0.0) for c in chunks), default=None),
        "retrieval_quality":  final_quality,
        "domain_mismatches":  domain_mismatches,
        "chunk_sources":      json.dumps(chunk_sources),
        # Draft quality
        "draft_type":         state.get("draft_type"),
        "draft_char_count":   len(state.get("draft_content") or ""),
        "citation_count":     len(citations),
        # Risk / routing
        "risk_flags":         json.dumps(state.get("risk_flags") or []),
        "policy_flags":       json.dumps(state.get("policy_flags") or []),
        "hitl_triggered":     state.get("next_step") == "HITL",
        "hitl_reason":        state.get("hitl_reason"),
        # Governance (Phase 6)
        "prompt_version":      CLASSIFY_PROMPT_VERSION,
        "model_name":          model_name,
        "temperature":         temperature,
        "max_tokens":          max_tokens_v,
        "total_duration_ms":   total_duration_ms,
        "llm_call_count":      llm_call_count,
        "schema_error_count":  schema_error_count,
    }

    return {"eval_signal": eval_signal}


# ── Conditional routing functions ─────────────────────────────────────────────

def _should_skip_retrieval(state: TicketState) -> str:
    """After route_knowledge_domain: skip retrieval for draft-only resume.

    When the operator chose 'draft_response' resume strategy AND the worker
    has pre-populated graded_chunks from the previous run's citations, we can
    go straight to draft_response — producing an observable different trace
    (no retrieve_knowledge or grade_retrieval steps).
    """
    reject_ctx = state.get("reject_context") or {}
    if (
        reject_ctx.get("resume_from") == "draft_response"
        and state.get("graded_chunks")
    ):
        return "skip"   # → draft_response (reuse evidence)
    return "retrieve"   # → retrieve_knowledge (normal path)


def _should_rewrite(state: TicketState) -> str:
    """After grading: retry retrieval once if quality is poor/empty.

    Also forces a rewrite on the first pass when the operator chose
    'rewrite_query_if_needed' as the resume strategy — this makes the
    rewrite step observable even when the initial retrieval quality is 'ok'.
    """
    quality = state.get("retrieval_quality", "good")
    count = state.get("rewrite_count") or 0
    try:
        from config import get_settings
        max_rewrites = get_settings().query_rewrite_max_attempts
    except Exception:
        max_rewrites = 1
    # Force rewrite on first pass if operator requested it
    reject_ctx = state.get("reject_context") or {}
    if reject_ctx.get("resume_from") == "rewrite_query_if_needed" and count == 0:
        return "rewrite"
    return "rewrite" if quality in ("poor", "empty") and count < max_rewrites else "draft"


def _hitl_or_auto(state: TicketState) -> str:
    return "hitl" if state.get("next_step") == "HITL" else "auto"


# ── Graph construction ────────────────────────────────────────────────────────

def build_graph() -> StateGraph:
    g = StateGraph(TicketState)

    for fn in [
        ingest_ticket, normalize_ticket, classify_ticket,
        score_priority, score_risk, merge_scores,
        route_knowledge_domain, retrieve_knowledge, grade_retrieval,
        rewrite_query_if_needed, draft_response, suggest_actions,
        policy_check, decide_next_step,
        pause_for_human_review, apply_human_review, finalize_ticket,
        escalate_case, record_audit_event, record_eval_signal,
    ]:
        g.add_node(fn.__name__, fn)

    g.set_entry_point("ingest_ticket")
    g.add_edge("ingest_ticket", "normalize_ticket")
    g.add_edge("normalize_ticket", "classify_ticket")
    g.add_edge("classify_ticket", "score_priority")
    g.add_edge("score_priority", "score_risk")
    g.add_edge("score_risk", "merge_scores")
    g.add_edge("merge_scores", "route_knowledge_domain")
    # After routing: skip retrieval entirely for draft-only resume (operator injected evidence)
    g.add_conditional_edges(
        "route_knowledge_domain",
        _should_skip_retrieval,
        {"retrieve": "retrieve_knowledge", "skip": "draft_response"},
    )
    g.add_edge("retrieve_knowledge", "grade_retrieval")
    g.add_conditional_edges(
        "grade_retrieval",
        _should_rewrite,
        {"rewrite": "rewrite_query_if_needed", "draft": "draft_response"},
    )
    g.add_edge("rewrite_query_if_needed", "retrieve_knowledge")
    g.add_edge("draft_response", "suggest_actions")
    g.add_edge("suggest_actions", "policy_check")
    g.add_edge("policy_check", "decide_next_step")
    g.add_conditional_edges(
        "decide_next_step",
        _hitl_or_auto,
        {"hitl": "pause_for_human_review", "auto": "finalize_ticket"},
    )
    g.add_edge("pause_for_human_review", "record_audit_event")
    g.add_edge("finalize_ticket", "record_audit_event")
    g.add_edge("record_audit_event", "record_eval_signal")
    g.add_edge("record_eval_signal", END)
    return g


workflow = build_graph().compile()
