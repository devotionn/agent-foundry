"""unit12_shared.py — Unit 12 纯逻辑层

RAG 管道六层的所有可测试函数集中在此，供 demo 脚本和测试直接导入。
不包含任何 print() 或演示逻辑，不依赖 API Key。

§1  常量与数据契约
§2  数据类（Dataclass）
§3  数据加载 & 校验
§4  切块（Chunking）
§5  检索（Retrieval）
§6  上下文组装（Context Assembly）
§7  Prompt 与答案生成
§8  调试视图（Debug Snapshot）
§9  统计
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

PHASE2_ROOT = Path(__file__).resolve().parents[1]
if str(PHASE2_ROOT) not in sys.path:
    sys.path.insert(0, str(PHASE2_ROOT))

from shared.data_utils import load_json, read_source_documents
from shared.local_embeddings import LocalEmbeddings

DATA_DIR = Path(__file__).parent / "data"
SOURCE_DOCS_DIR = DATA_DIR / "source_docs"

# ─────────────────────────────────────────────────────────────
# §1  常量与数据契约
# ─────────────────────────────────────────────────────────────

REQUIRED_QUESTION_CASE_KEYS: frozenset[str] = frozenset({
    "case_id", "question", "expected_source_ids",
})

REQUIRED_RETRIEVAL_CASE_KEYS: frozenset[str] = frozenset({
    "case_id", "query", "expected_top_source",
})

REQUIRED_CHUNK_CASE_KEYS: frozenset[str] = frozenset({
    "case_id", "text", "chunk_size", "chunk_overlap", "expected_chunk_count",
})

VALID_SOURCE_IDS: frozenset[str] = frozenset({
    "rag-basics", "langchain-lcel", "langgraph-workflow",
})

# Grounded Prompt 里必须包含的约束短语（供测试断言使用）
GROUNDED_CONSTRAINT_PHRASE: str = "只根据"

DEFAULT_CHUNK_SIZE: int = 200
DEFAULT_CHUNK_OVERLAP: int = 40

# ─────────────────────────────────────────────────────────────
# §2  数据类（Dataclass）
# ─────────────────────────────────────────────────────────────


@dataclass
class SourceDocument:
    """一篇从磁盘读入的原始文档，带完整 metadata。"""

    id: str           # 文件名去掉 .md，如 "rag-basics"
    title: str        # 文档标题（第一行 # 标题解析而来）
    source: str       # 完整文件名，如 "rag-basics.md"
    content: str      # 完整文本
    char_count: int   # 字符数

    @classmethod
    def from_dict(cls, d: dict[str, str]) -> "SourceDocument":
        content = d.get("content", "")
        first_line = content.strip().splitlines()[0] if content.strip() else ""
        title = first_line.lstrip("#").strip() if first_line.startswith("#") else d.get("id", "")
        return cls(
            id=d["id"],
            title=title,
            source=d["source"],
            content=content,
            char_count=len(content),
        )


@dataclass
class ChunkRecord:
    """文档切块后的单个片段，带完整位置与来源 metadata。

    关键教学点：
    - start_offset / end_offset 记录块在原文的字符位置，支持溯源
    - chunk_id 格式 "source_id#序号" 全局唯一，不仅仅是索引数字
    - source_title 让检索结果直接可读，无需二次查询
    """

    chunk_id: str       # 如 "rag-basics#0"
    source_id: str      # 文档 id，如 "rag-basics"
    source_file: str    # 文件名，如 "rag-basics.md"
    source_title: str   # 文档标题，如 "RAG 基础"
    start_offset: int   # 在原文档中的字符起始位置
    end_offset: int     # 在原文档中的字符结束位置（不含）
    char_count: int     # 本块字符数
    content: str        # 本块文本

    def content_preview(self, n: int = 60) -> str:
        return self.content[:n].replace("\n", " ")


@dataclass
class RetrievalHit:
    """检索结果中的一条命中记录，含排名、得分和完整来源信息。

    教学注意：
    - score 是 LocalEmbeddings 词频余弦值，0 表示无共同词，不等于"语义无关"
    - rank 从 1 开始，与 Top-K 中的位置一一对应
    """

    rank: int
    chunk_id: str
    source_id: str
    source_file: str
    source_title: str
    score: float
    content: str

    def content_preview(self, n: int = 60) -> str:
        return self.content[:n].replace("\n", " ")


@dataclass
class ContextBlock:
    """检索命中整合成的上下文块，供 Prompt 使用。"""

    question: str
    hits: list[RetrievalHit]
    formatted_text: str      # 供 Prompt 使用的格式化文本（含来源标记）
    source_citations: list[str]   # ["rag-basics.md#0", ...] citation 列表


@dataclass
class GroundedAnswerResult:
    """问答结果，含答案来源与是否成功命中。

    has_hits=False 时 fallback_reason 说明原因，answer 是退路答案。
    """

    question: str
    answer: str
    source_citations: list[str]
    has_hits: bool
    fallback_reason: str = ""


# ─────────────────────────────────────────────────────────────
# §3  数据加载 & 校验
# ─────────────────────────────────────────────────────────────


def load_question_cases(path: str | Path | None = None) -> list[dict[str, Any]]:
    """加载 questions.json，返回包含契约字段的案例列表。"""
    return load_json(path or DATA_DIR / "questions.json")


def validate_question_cases(cases: list[dict[str, Any]]) -> None:
    """校验 question cases 结构，不合规则抛 ValueError。"""
    if not cases:
        raise ValueError("question cases 列表为空")
    for i, c in enumerate(cases):
        missing = REQUIRED_QUESTION_CASE_KEYS - c.keys()
        if missing:
            raise ValueError(f"question case[{i}] 缺少字段: {sorted(missing)}")
        if not isinstance(c.get("expected_source_ids"), list):
            raise ValueError(f"question case[{i}] expected_source_ids 必须是列表")


def load_retrieval_cases(path: str | Path | None = None) -> list[dict[str, Any]]:
    """加载 retrieval_cases.json。"""
    return load_json(path or DATA_DIR / "retrieval_cases.json")


def validate_retrieval_cases(cases: list[dict[str, Any]]) -> None:
    if not cases:
        raise ValueError("retrieval cases 列表为空")
    for i, c in enumerate(cases):
        missing = REQUIRED_RETRIEVAL_CASE_KEYS - c.keys()
        if missing:
            raise ValueError(f"retrieval case[{i}] 缺少字段: {sorted(missing)}")


def load_chunk_cases(path: str | Path | None = None) -> list[dict[str, Any]]:
    """加载 chunk_cases.json。"""
    return load_json(path or DATA_DIR / "chunk_cases.json")


def validate_chunk_cases(cases: list[dict[str, Any]]) -> None:
    if not cases:
        raise ValueError("chunk cases 列表为空")
    for i, c in enumerate(cases):
        missing = REQUIRED_CHUNK_CASE_KEYS - c.keys()
        if missing:
            raise ValueError(f"chunk case[{i}] 缺少字段: {sorted(missing)}")


def load_source_documents(directory: str | Path | None = None) -> list[SourceDocument]:
    """加载 source_docs 目录下所有 .md 文件，返回 SourceDocument 列表。"""
    raw = read_source_documents(directory or SOURCE_DOCS_DIR)
    return [SourceDocument.from_dict(d) for d in raw]


def load_raw_source_documents(directory: str | Path | None = None) -> list[dict[str, str]]:
    """返回原始 dict 列表（与 shared.data_utils 兼容格式）。"""
    return read_source_documents(directory or SOURCE_DOCS_DIR)


# ─────────────────────────────────────────────────────────────
# §4  切块（Chunking）
# ─────────────────────────────────────────────────────────────


def chunk_text(
    text: str,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> list[str]:
    """将文本按字符切成有重叠的块列表。

    核心取舍：
    - chunk_size 越大 → 每块信息越完整，但噪声越多、检索精准度越低
    - chunk_size 越小 → 检索越精准，但关键信息可能被拆断
    - chunk_overlap → 保护跨块边界的句子，代价是相邻块内容重叠

    Args:
        text: 输入文本（空文本返回 []）
        chunk_size: 每块最大字符数（必须 > 0）
        chunk_overlap: 相邻块的重叠字符数（必须满足 0 <= overlap < chunk_size）

    Returns:
        切块后的字符串列表，相邻两块共享 chunk_overlap 个字符的前缀/后缀
    """
    if chunk_size <= 0:
        raise ValueError("chunk_size 必须大于 0")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap 必须满足 0 <= overlap < chunk_size")

    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(len(text), start + chunk_size)
        chunks.append(text[start:end])
        if end == len(text):
            break
        start = end - chunk_overlap
    return chunks


def build_chunk_records(
    doc: SourceDocument,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> list[ChunkRecord]:
    """将一篇 SourceDocument 切成 ChunkRecord 列表，每块带完整 metadata。

    关键教学点：
    - start_offset / end_offset 精确记录块在原文的位置，用于溯源与调试
    - chunk_id 格式 "source_id#N" 全局唯一（不同文档不会冲突）
    - source_title 直接嵌入 ChunkRecord，检索结果无需额外查询
    """
    text = doc.content
    records: list[ChunkRecord] = []
    start = 0
    idx = 0
    while start < len(text):
        end = min(len(text), start + chunk_size)
        piece = text[start:end]
        records.append(ChunkRecord(
            chunk_id=f"{doc.id}#{idx}",
            source_id=doc.id,
            source_file=doc.source,
            source_title=doc.title,
            start_offset=start,
            end_offset=end,
            char_count=len(piece),
            content=piece,
        ))
        if end == len(text):
            break
        start = end - chunk_overlap
        idx += 1
    return records


def chunk_all_documents(
    docs: list[SourceDocument],
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> list[ChunkRecord]:
    """将所有文档切块，返回合并后的 ChunkRecord 列表。"""
    result: list[ChunkRecord] = []
    for doc in docs:
        result.extend(build_chunk_records(doc, chunk_size, chunk_overlap))
    return result


# ─────────────────────────────────────────────────────────────
# §5  检索（Retrieval）
# ─────────────────────────────────────────────────────────────


def rank_chunks(
    query: str,
    chunks: list[ChunkRecord],
    top_k: int = 3,
    embedding_model: LocalEmbeddings | None = None,
) -> list[RetrievalHit]:
    """对 ChunkRecord 列表按与 query 的相似度排名，返回 Top-K RetrievalHit。

    教学注意：
    - LocalEmbeddings.similarity() 使用词频余弦，score=0 意味着无共同词
    - score=0 不等于"内容无关"——只是词频匹配失败（换真实 Embedding 后这类情况大幅减少）
    - 生产环境换成真实 Embedding 后，函数签名和返回类型完全不变
    """
    model = embedding_model or LocalEmbeddings()
    scored: list[tuple[float, ChunkRecord]] = []
    for chunk in chunks:
        score = round(model.similarity(query, chunk.content), 4)
        scored.append((score, chunk))
    scored.sort(key=lambda x: x[0], reverse=True)

    hits: list[RetrievalHit] = []
    for rank, (score, chunk) in enumerate(scored[:top_k], start=1):
        hits.append(RetrievalHit(
            rank=rank,
            chunk_id=chunk.chunk_id,
            source_id=chunk.source_id,
            source_file=chunk.source_file,
            source_title=chunk.source_title,
            score=score,
            content=chunk.content,
        ))
    return hits


# ─────────────────────────────────────────────────────────────
# §6  上下文组装（Context Assembly）
# ─────────────────────────────────────────────────────────────


def format_context_block(hits: list[RetrievalHit]) -> str:
    """把 RetrievalHit 列表格式化成 Prompt 里的参考片段文本。

    格式：[来源: source_file  |  source_title] 片段内容

    教学点：带来源标记是 source attribution 的最小实现——
    让模型在答案里可以引用 "根据 rag-basics.md"，也让人工核查有据可查。
    """
    lines = []
    for hit in hits:
        header = f"[来源: {hit.source_file} | {hit.source_title}]"
        lines.append(f"{header}\n{hit.content.strip()}")
    return "\n\n".join(lines)


def build_context_block(question: str, hits: list[RetrievalHit]) -> ContextBlock:
    """构建完整 ContextBlock，包含格式化文本和 citation 列表。"""
    citations = [f"{hit.source_file}#{hit.rank - 1}" for hit in hits]
    return ContextBlock(
        question=question,
        hits=hits,
        formatted_text=format_context_block(hits),
        source_citations=citations,
    )


# ─────────────────────────────────────────────────────────────
# §7  Prompt 与答案生成
# ─────────────────────────────────────────────────────────────


def build_grounded_prompt(question: str, hits: list[RetrievalHit]) -> str:
    """构建 Grounded Prompt，明确要求模型只根据检索片段回答。

    关键设计：
    - GROUNDED_CONSTRAINT_PHRASE（"只根据"）明确告诉模型不能使用片段之外的知识
    - 这是抑制幻觉的最小手段，但不能完全消除幻觉
    - 如果检索片段本身就无关，grounding 约束也救不了答案质量
    - 当 hits 为空时，参考片段显示"（无相关片段）"，迫使模型诚实表达无法回答
    """
    ctx = format_context_block(hits) if hits else "（无相关片段）"
    constraint = "你必须只根据以下检索片段回答，不得添加片段之外的任何内容。"
    fallback_instruction = "如果片段中没有答案，请回答『当前参考片段中没有足够信息』。"
    return (
        f"{constraint}\n"
        f"{fallback_instruction}\n\n"
        f"【参考片段】\n{ctx}\n\n"
        f"【问题】{question}"
    )


def build_fallback_answer(question: str, reason: str = "no_hits") -> str:
    """当检索没有命中时返回退路答案。

    Fallback 的教学意义：诚实地说"不知道"比强行编造内容更重要。
    RAG 系统在知识库里没有答案时，应该明确告知用户，而不是凭空生成。
    """
    reason_messages: dict[str, str] = {
        "no_hits": "检索片段为空，当前无法给出可靠回答。",
        "low_score": "检索到的片段相关度过低，无法给出可靠回答。",
        "missing_source": "相关文档不在当前知识库中，无法给出可靠回答。",
    }
    msg = reason_messages.get(reason, "当前知识库中没有相关内容。")
    return f"[无法回答] {question}\n原因：{msg}"


def build_grounded_answer(
    question: str,
    hits: list[RetrievalHit],
    min_score: float = 0.01,
) -> GroundedAnswerResult:
    """构建离线 grounded answer，区分命中和 fallback 两条路径。

    两条路径：
    - 有命中且 top 分数 >= min_score → 基于检索构建答案，带 citation
    - 无命中或分数过低 → 返回 fallback answer，has_hits=False
    """
    valid_hits = [h for h in hits if h.score >= min_score]
    if not valid_hits:
        reason = "no_hits" if not hits else "low_score"
        return GroundedAnswerResult(
            question=question,
            answer=build_fallback_answer(question, reason),
            source_citations=[],
            has_hits=False,
            fallback_reason=reason,
        )

    citations = [f"{h.source_file}#{h.rank - 1}" for h in valid_hits]
    summary_parts = [h.content.strip()[:60] for h in valid_hits[:2]]
    summary = "；".join(summary_parts)
    answer = f"根据 {', '.join(citations[:2])} 等片段，与『{question}』最相关的信息是：{summary}"
    return GroundedAnswerResult(
        question=question,
        answer=answer,
        source_citations=citations,
        has_hits=True,
    )


# ─────────────────────────────────────────────────────────────
# §8  调试视图（Debug Snapshot）
# ─────────────────────────────────────────────────────────────


def build_citation_preview(hits: list[RetrievalHit]) -> list[str]:
    """生成引用预览行列表，用于教学展示 source attribution。

    Citation 的价值：
    - 让答案可溯源——读者可以核查原始文档
    - 在 RAG 评估中，citation accuracy（引用准确率）是重要指标
    - 为 hallucination 检测提供基础：答案和 citation 片段内容是否一致
    """
    lines = []
    for hit in hits:
        lines.append(
            f"  #{hit.rank} [{hit.score:.4f}] {hit.source_id}  \"{hit.content_preview(50)}\""
        )
    return lines


def build_retrieval_debug_snapshot(
    question: str,
    all_chunks: list[ChunkRecord],
    hits: list[RetrievalHit],
) -> dict[str, Any]:
    """构建检索调试快照，展示 retrieval pipeline 每层的输入输出。

    包含：总块数、命中数、top score、每条 hit 的详情、无信号警告。
    """
    return {
        "question": question,
        "total_chunks_searched": len(all_chunks),
        "hits_returned": len(hits),
        "top_score": hits[0].score if hits else 0.0,
        "has_signal": any(h.score > 0 for h in hits),
        "hits": [
            {
                "rank": h.rank,
                "chunk_id": h.chunk_id,
                "source_id": h.source_id,
                "score": h.score,
                "preview": h.content_preview(60),
            }
            for h in hits
        ],
        "warning": (
            "LocalEmbeddings 词频余弦：score=0 表示无共同词，不等于内容无关"
            if hits and all(h.score == 0 for h in hits)
            else ""
        ),
    }


def render_retrieval_debug_snapshot(snapshot: dict[str, Any]) -> list[str]:
    """将调试快照渲染为人类可读的行列表。"""
    lines = [
        f"  问题: {snapshot['question']}",
        f"  检索了 {snapshot['total_chunks_searched']} 个块 → 返回 {snapshot['hits_returned']} 个命中",
        f"  Top 分数: {snapshot['top_score']:.4f}  "
        f"有信号: {'是' if snapshot['has_signal'] else '否（score 全为 0）'}",
    ]
    for hit in snapshot.get("hits", []):
        lines.append(
            f"    #{hit['rank']} [{hit['score']:.4f}] {hit['chunk_id']}: {hit['preview']!r}"
        )
    if snapshot.get("warning"):
        lines.append(f"  [!] {snapshot['warning']}")
    return lines


# ─────────────────────────────────────────────────────────────
# §9  统计
# ─────────────────────────────────────────────────────────────


def session_stats(
    docs_loaded: int,
    chunks_built: int,
    cases_validated: int,
) -> dict[str, Any]:
    return {
        "docs_loaded": docs_loaded,
        "chunks_built": chunks_built,
        "cases_validated": cases_validated,
        "avg_chunks_per_doc": round(chunks_built / docs_loaded, 1) if docs_loaded else 0,
    }
