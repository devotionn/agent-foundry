"""retrieval_basics.py — Unit 12 / 离线检索轨 demo 入口

三个演示：
  Demo 1: 分块演示（chunk_text + build_chunk_records metadata）
  Demo 2: 检索演示（rank_chunks + retrieval_cases.json 逐案例验证）
  Demo 3: 调试视图（build_retrieval_debug_snapshot 展示每层数据）

同时保留向后兼容的函数接口（返回 dict 格式），供测试和 local_rag_qa 使用。
"""
from __future__ import annotations

import sys
from pathlib import Path

PHASE2_ROOT = Path(__file__).resolve().parents[1]
UNIT12_DIR = Path(__file__).resolve().parent
for path in (PHASE2_ROOT, UNIT12_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from shared.data_utils import load_json, read_source_documents
from shared.local_embeddings import LocalEmbeddings, rank_texts
from unit12_shared import (
    DATA_DIR,
    ChunkRecord,
    RetrievalHit,
    SourceDocument,
    build_chunk_records,
    build_citation_preview,
    build_retrieval_debug_snapshot,
    chunk_all_documents,
    chunk_text,
    load_question_cases,
    load_retrieval_cases,
    load_source_documents as _load_source_documents_typed,
    rank_chunks,
    render_retrieval_debug_snapshot,
)

# ─────────────────────────────────────────────────────────────
# 向后兼容接口（返回 dict 格式，供测试 / local_rag_qa 调用）
# ─────────────────────────────────────────────────────────────


def load_source_documents(directory: str | Path | None = None) -> list[dict[str, str]]:
    """向后兼容：返回原始 dict 列表 {id, source, content}。"""
    return read_source_documents(directory or DATA_DIR / "source_docs")


def chunk_documents(
    documents: list[dict[str, str]],
    *,
    chunk_size: int = 140,
    chunk_overlap: int = 30,
) -> list[dict[str, str | int]]:
    """向后兼容：把文档 dict 列表切块，返回 {source, doc_id, chunk_id, content} dict 列表。"""
    result: list[dict[str, str | int]] = []
    for d in documents:
        doc = SourceDocument.from_dict(d)
        records = build_chunk_records(doc, chunk_size, chunk_overlap)
        for rec in records:
            idx = int(rec.chunk_id.split("#")[-1])
            result.append({
                "source": rec.source_file,
                "doc_id": rec.source_id,
                "chunk_id": idx,
                "content": rec.content,
            })
    return result


def retrieve_chunks(
    query: str,
    chunks: list[dict[str, str | int]],
    *,
    top_k: int = 3,
    embedding_model: LocalEmbeddings | None = None,
) -> list[dict[str, str | int | float]]:
    """向后兼容：接受 dict 格式 chunks，返回带 score 的 dict 列表。"""
    model = embedding_model or LocalEmbeddings()
    text_ready = [
        {
            "source": str(c["source"]),
            "doc_id": str(c["doc_id"]),
            "chunk_id": int(c["chunk_id"]),
            "content": str(c["content"]),
        }
        for c in chunks
    ]
    return rank_texts(query, text_ready, top_k=top_k, embedding_model=model)


# ─────────────────────────────────────────────────────────────
# Demo 入口
# ─────────────────────────────────────────────────────────────


def _run_demo_chunking(docs: list[SourceDocument]) -> None:
    """Demo 1: 展示分块结果和 ChunkRecord metadata。"""
    print("\n【Demo 1】分块演示 — chunk_size=200, overlap=40")
    print("─" * 52)
    for doc in docs[:2]:
        records = build_chunk_records(doc)
        print(f"\n  {doc.source}  ({doc.char_count} 字) → {len(records)} 块")
        for rec in records[:2]:
            print(f"    [{rec.chunk_id}] offset={rec.start_offset}~{rec.end_offset} "
                  f"chars={rec.char_count}")
            print(f"      preview: {rec.content_preview(55)!r}")

    print("\n  chunk_overlap 的意义：相邻块共享末尾/开头若干字，")
    print("  保护跨块边界的句子不被截断——代价是相邻块得分可能相近。")


def _run_demo_retrieval(
    all_chunks: list[ChunkRecord],
    cases: list[dict],
) -> None:
    """Demo 2: 逐案例检索，对照 expected_top_source 判断命中。"""
    print("\n【Demo 2】检索演示 — LocalEmbeddings 词频余弦，top_k=3")
    print("─" * 52)
    pass_count = 0
    for case in cases:
        query = case["query"]
        expected = case.get("expected_top_source", "")
        is_no_hit = case.get("is_no_hit", False)

        hits = rank_chunks(query, all_chunks, top_k=3)
        top_source = hits[0].source_id if hits else ""
        match = (top_source == expected) or (is_no_hit and hits[0].score == 0)
        if match:
            pass_count += 1
        mark = "[OK]" if match else "[--]"
        print(f"\n  {mark} [{case['case_id']}] Q: {query}")
        if is_no_hit:
            print(f"    预期：无命中  top_score={hits[0].score if hits else 0:.4f}")
        else:
            print(f"    预期来源：{expected}  实际：{top_source}")
        for hit in hits[:2]:
            print(f"    #{hit.rank} [{hit.score:.4f}] {hit.chunk_id}: "
                  f"{hit.content_preview(45)!r}")

    total = len(cases)
    print(f"\n  结果：{pass_count}/{total} 案例命中预期")
    print("  [!] score=0 是正常现象（词频余弦无共同词），不等于检索失败")


def _run_demo_debug_snapshot(all_chunks: list[ChunkRecord]) -> None:
    """Demo 3: 调试快照，展示 retrieval pipeline 每层的输入输出。"""
    print("\n【Demo 3】调试快照 — build_retrieval_debug_snapshot()")
    print("─" * 52)
    query = "RAG 的标准流程是什么"
    hits = rank_chunks(query, all_chunks, top_k=3)
    snapshot = build_retrieval_debug_snapshot(query, all_chunks, hits)
    for line in render_retrieval_debug_snapshot(snapshot):
        print(line)
    print("\n  Citation 预览（source attribution）：")
    for line in build_citation_preview(hits):
        print(line)


def run_demo() -> None:
    docs_typed = _load_source_documents_typed()
    all_chunks = chunk_all_documents(docs_typed)

    print("=" * 52)
    print("Unit 12 / 离线检索轨 — retrieval_basics.py")
    print("=" * 52)
    print(f"文档数：{len(docs_typed)}  总块数（200/40）：{len(all_chunks)}")
    for doc in docs_typed:
        recs = build_chunk_records(doc)
        print(f"  {doc.source}  [{doc.char_count} 字 → {len(recs)} 块]  title: {doc.title!r}")

    _run_demo_chunking(docs_typed)

    retrieval_cases = load_retrieval_cases()
    _run_demo_retrieval(all_chunks, retrieval_cases)

    _run_demo_debug_snapshot(all_chunks)

    print("\n" + "=" * 52)
    print("下一步：python local_rag_qa.py — 查看 RAG 问答整合轨")


if __name__ == "__main__":
    run_demo()
