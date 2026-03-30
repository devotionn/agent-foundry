"""local_rag_qa.py -- Unit 12 RAG QA pipeline demo.

Three demos:
  Demo 1: Context assembly (build_context_block)
  Demo 2: Grounded Prompt (build_grounded_prompt)
  Demo 3: Full QA pipeline (questions.json cases with grounded answer + fallback)

Backward-compat functions (dict-format chunks) kept for tests.
"""
from __future__ import annotations

import sys
from pathlib import Path

PHASE2_ROOT = Path(__file__).resolve().parents[1]
UNIT12_DIR = Path(__file__).resolve().parent
for path in (PHASE2_ROOT, UNIT12_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from unit12_shared import (
    DATA_DIR,
    build_citation_preview,
    build_context_block,
    build_grounded_answer,
    build_grounded_prompt as _build_grounded_prompt_typed,
    chunk_all_documents,
    load_question_cases,
    load_source_documents as _load_source_documents_typed,
    rank_chunks,
)

# -------------------------------------------------------
# Backward-compat interface (accepts dict chunks from retrieval_basics)
# -------------------------------------------------------


def load_questions(path=None):
    """Backward-compat: load questions.json."""
    return load_question_cases(path)


def format_context(chunks):
    """Backward-compat: format dict-format chunks into context text."""
    lines = []
    for item in chunks:
        src = str(item["source"])
        cid = item["chunk_id"]
        text = str(item["content"]).strip()
        lines.append(f"[{src}#{cid}] {text}")
    return "\n".join(lines)


def build_grounded_prompt(question, chunks):
    """Backward-compat: build grounded prompt from dict-format chunks.
    Contains the key constraint phrase so tests can assert 'assertIn("参考片段", prompt)'.
    """
    return (
        "\u4f60\u5fc5\u987b\u53ea\u6839\u636e\u68c0\u7d22\u7247\u6bb5\u56de\u7b54\u3002\n"
        f"\u95ee\u9898\uff1a{question}\n"
        f"\u53c2\u8003\u7247\u6bb5\uff1a\n{format_context(chunks)}"
    )


def build_offline_answer(question, chunks):
    """Backward-compat: offline template answer (no LLM call)."""
    if not chunks:
        return "\u53c2\u8003\u7247\u6bb5\u4e3a\u7a7a\uff0c\u5f53\u524d\u4e0d\u80fd\u7ed9\u51fa\u53ef\u9760\u56de\u7b54\u3002"
    sources = "\u3001".join(
        f"{item['source']}#{item['chunk_id']}" for item in chunks
    )
    summary = "\uff1b".join(
        str(item["content"]).strip()[:50] for item in chunks[:2]
    )
    return (
        f"\u6839\u636e {sources}\uff0c\u4e0e{question!r}\u6700\u76f8\u5173\u7684"
        f"\u4fe1\u606f\u662f\uff1a{summary}"
    )


# -------------------------------------------------------
# Demo helpers
# -------------------------------------------------------


def _demo_context_assembly(all_chunks):
    query = "RAG \u7684\u6807\u51c6\u6d41\u7a0b\u662f\u4ec0\u4e48"
    hits = rank_chunks(query, all_chunks, top_k=3)
    ctx = build_context_block(query, hits)
    print("\n[Demo 1] \u4e0a\u4e0b\u6587\u7ec4\u88c5 -- build_context_block()")
    print("-" * 52)
    print(f"  \u95ee\u9898: {query}")
    print(f"  \u547d\u4e2d\u6570: {len(ctx.hits)}  citations: {ctx.source_citations}")
    print("  \u683c\u5f0f\u5316\u7247\u6bb5\uff08\u524d 6 \u884c\uff09:")
    for line in ctx.formatted_text.split("\n")[:6]:
        print(f"    {line}")
    print(
        "  \u6559\u5b66\uff1a[\u6765\u6e90: xxx | \u6807\u9898] "
        "\u6807\u7b7e\u662f citation \u7684\u6700\u5c0f\u5b9e\u73b0\uff0c"
        "\u8ba9\u7b54\u6848\u53ef\u6eaf\u6e90\u9a8c\u8bc1"
    )


def _demo_grounded_prompt(all_chunks):
    query = "LangGraph \u9002\u5408\u89e3\u51b3\u4ec0\u4e48\u7c7b\u578b\u7684\u95ee\u9898"
    hits = rank_chunks(query, all_chunks, top_k=2)
    prompt = _build_grounded_prompt_typed(query, hits)
    print("\n[Demo 2] Grounded Prompt -- \u7ea6\u675f\u6a21\u578b\u53ea\u6839\u636e\u7247\u6bb5\u56de\u7b54")
    print("-" * 52)
    print(f"  \u95ee\u9898: {query}")
    print("  Prompt \u524d 8 \u884c:")
    for line in prompt.split("\n")[:8]:
        print(f"    {line}")
    print("    ...")
    print(
        "  \u6559\u5b66\uff1a\u53ea\u6839\u636e\u7ea6\u675f\u4e0d\u52a0\u65f6"
        "\u6a21\u578b\u4f1a\u6df7\u7528\u8bad\u7ec3\u8bb0\u5fc6\u548c\u68c0\u7d22\u7247\u6bb5"
    )
    empty_prompt = _build_grounded_prompt_typed(
        "Python async await \u8bed\u6cd5", []
    )
    print(f"  fallback prompt \u524d 80 \u5b57: {empty_prompt[:80]!r}")


def _demo_full_pipeline(all_chunks, cases):
    print("\n[Demo 3] \u5b8c\u6574\u95ee\u7b54\u7ba1\u9053 -- questions.json \u9010\u6848\u4f8b")
    print("-" * 52)
    for case in cases:
        q = case["question"]
        is_no_hit = case.get("is_no_hit", False)
        hits = rank_chunks(q, all_chunks, top_k=3)
        result = build_grounded_answer(q, hits)
        print(f"\n  [{case['case_id']}] {q}")
        if result.has_hits:
            print(f"  citations: {result.source_citations}")
            print(f"  \u7b54\u6848: {result.answer[:70]}...")
        else:
            mark = "OK" if is_no_hit else "WARN"
            print(f"  [{mark}] fallback reason={result.fallback_reason}")
            print(f"  \u7b54\u6848: {result.answer}")
        for line in build_citation_preview(hits)[:2]:
            print(line)


def run_demo():
    docs = _load_source_documents_typed()
    all_chunks = chunk_all_documents(docs)
    cases = load_question_cases()

    print("=" * 52)
    print("Unit 12 / \u95ee\u7b54\u6574\u5408\u8f68 -- local_rag_qa.py")
    print("=" * 52)
    print(
        f"\u6587\u6863\u6570\uff1a{len(docs)}  "
        f"\u603b\u5757\u6570\uff08200/40\uff09\uff1a{len(all_chunks)}  "
        f"\u6d4b\u8bd5\u95ee\u9898\u6570\uff1a{len(cases)}"
    )

    _demo_context_assembly(all_chunks)
    _demo_grounded_prompt(all_chunks)
    _demo_full_pipeline(all_chunks, cases)

    print("\n" + "=" * 52)
    print(
        "\u751f\u4ea7\u5347\u7ea7\uff1a\u628a build_offline_answer() "
        "\u66ff\u6362\u4e3a llm.invoke(build_grounded_prompt(...))"
    )


if __name__ == "__main__":
    run_demo()
