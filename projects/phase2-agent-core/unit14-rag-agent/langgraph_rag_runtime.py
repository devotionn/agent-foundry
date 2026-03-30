"""
langgraph_rag_runtime.py — Unit 14 LangGraph RAG 运行时
========================================================
教学目标：把 unit14_shared 的三层决策逻辑组装进 LangGraph StateGraph，
         展示真实 Agentic RAG 的节点-边-循环结构。

依赖关系（可选，缺包时降级运行）：
  langchain_core  →  LANGCHAIN_AVAILABLE
  langgraph       →  LANGGRAPH_AVAILABLE
  langchain_openai → LANGCHAIN_OPENAI_AVAILABLE + OPENAI_API_KEY

离线模式：三个 AVAILABLE 标志全部 False 时，build_graph() 返回 None，
         run_demo() 仍可运行并打印 offline stub 输出。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# 路径设置
# ---------------------------------------------------------------------------
UNIT14_DIR = Path(__file__).resolve().parent
PHASE2_ROOT = UNIT14_DIR.parent
for _p in (PHASE2_ROOT, UNIT14_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from unit14_shared import (  # noqa: E402
    choose_next_step,
    format_context_for_prompt,
    load_knowledge_docs,
    render_graph_snapshot,
    route_query,
    should_retry_retrieval,
)

# ---------------------------------------------------------------------------
# 可选框架导入（懒加载，不在模块顶层崩溃）
# ---------------------------------------------------------------------------
LANGCHAIN_AVAILABLE: bool = False
LANGGRAPH_AVAILABLE: bool = False
LANGCHAIN_OPENAI_AVAILABLE: bool = False

try:
    from langchain_core.messages import HumanMessage, SystemMessage  # noqa: F401
    LANGCHAIN_AVAILABLE = True
except ImportError:
    pass

try:
    from langgraph.graph import END, START, StateGraph  # noqa: F401
    LANGGRAPH_AVAILABLE = True
except ImportError:
    pass

try:
    from langchain_openai import ChatOpenAI  # noqa: F401
    LANGCHAIN_OPENAI_AVAILABLE = True
except ImportError:
    pass

# ---------------------------------------------------------------------------
# 共享嵌入模型（测试期间使用 LocalEmbeddings）
# ---------------------------------------------------------------------------
try:
    from shared.local_embeddings import LocalEmbeddings, rank_texts
    _embedder = LocalEmbeddings()
except Exception:
    _embedder = None  # type: ignore[assignment]
    rank_texts = None  # type: ignore[assignment]

# ---------------------------------------------------------------------------
# 文档加载与分块
# ---------------------------------------------------------------------------
_KNOWLEDGE_CACHE: dict[str, list[dict]] = {}


def _load_chunks(route: str) -> list[dict]:
    """懒加载并缓存知识库分块。"""
    if route not in _KNOWLEDGE_CACHE:
        docs = load_knowledge_docs(route)
        chunks: list[dict] = []
        for doc in docs:
            for chunk in _chunk_text(str(doc.get("content", "")), doc.get("source", ""), 300, 50):
                chunks.append(chunk)
        _KNOWLEDGE_CACHE[route] = chunks
    return _KNOWLEDGE_CACHE[route]


def _chunk_text(text: str, source: str, size: int = 300, overlap: int = 50) -> list[dict]:
    """把文本按字符窗口切块，返回带 source/content 字段的列表。"""
    if not text.strip():
        return []
    chunks: list[dict] = []
    step = max(size - overlap, 1)
    start = 0
    idx = 0
    while start < len(text):
        end = min(start + size, len(text))
        chunk_text = text[start:end].strip()
        if chunk_text:
            chunks.append({
                "id": f"{source}#chunk{idx}",
                "source": source,
                "content": chunk_text,
            })
            idx += 1
        start += step
    return chunks


def _retrieve(question: str, route: str, top_k: int = 3) -> list[dict]:
    """本地词频余弦检索，返回带 score 字段的列表。"""
    if rank_texts is None or _embedder is None:
        return []
    chunks = _load_chunks(route)
    if not chunks:
        return []
    return rank_texts(question, chunks, top_k=top_k, embedding_model=_embedder)


# ---------------------------------------------------------------------------
# RagState TypedDict（供 LangGraph StateGraph 使用）
# ---------------------------------------------------------------------------
try:
    from typing import TypedDict  # 3.8+

    class RagState(TypedDict, total=False):
        question: str
        route: str
        hits: list[dict]
        answer: str
        retry_count: int
        max_retries: int

except Exception:
    RagState = dict  # type: ignore[assignment,misc]

# ---------------------------------------------------------------------------
# LangGraph 节点
# ---------------------------------------------------------------------------


def _route_node(state: Any) -> dict:
    """节点 1：路由决策。"""
    question = str(state.get("question", ""))
    return {"route": route_query(question)}


def _retrieve_node(state: Any) -> dict:
    """节点 2：检索 top-K 相关片段。"""
    question = str(state.get("question", ""))
    route = str(state.get("route", "direct"))
    if route == "direct":
        return {"hits": []}
    hits = _retrieve(question, route, top_k=3)
    return {"hits": hits}


def _quality_gate_router(state: Any) -> str:
    """条件边：根据下一步决策返回目标节点名称。"""
    route = str(state.get("route", "direct"))
    hits = list(state.get("hits", []))
    retry_count = int(state.get("retry_count", 0))
    max_retries = int(state.get("max_retries", 1))
    step = choose_next_step(route, hits, retry_count, max_retries)
    if step in ("answer_with_tech_retrieval", "answer_with_career_retrieval"):
        return "answer_from_retrieval"
    if step == "rewrite_query":
        return "rewrite_query"
    return "direct_answer"


def _answer_from_retrieval_node(state: Any) -> dict:
    """节点 3a：基于检索内容生成回答。"""
    question = str(state.get("question", ""))
    route = str(state.get("route", ""))
    hits = list(state.get("hits", []))
    if not hits:
        return {"answer": f"[route={route}] No relevant content found for retrieval-based answer."}

    context = format_context_for_prompt(hits)

    # 尝试用 LLM 生成回答；不可用时用模板回退
    if LANGCHAIN_OPENAI_AVAILABLE and os.getenv("OPENAI_API_KEY"):
        try:
            llm = ChatOpenAI(model="gpt-4o-mini", temperature=0)
            messages = [
                SystemMessage(content=(
                    "You are a helpful assistant. "
                    "Answer based ONLY on the provided context. "
                    "If the context does not contain the answer, say so."
                )),
                HumanMessage(content=f"Context:\n{context}\n\nQuestion: {question}"),
            ]
            result = llm.invoke(messages)
            return {"answer": result.content}
        except Exception as exc:
            return {"answer": f"[LLM error: {exc}] Context preview: {context[:200]}"}

    # 离线模式：返回检索到的上下文摘要
    best_score = max((float(h.get("score", 0.0)) for h in hits), default=0.0)
    preview = hits[0].get("content", "")[:200] if hits else ""
    return {
        "answer": (
            f"[offline-mode route={route} best_score={best_score:.3f}] "
            f"Retrieved {len(hits)} chunk(s). Preview: {preview}"
        )
    }


def _direct_answer_node(state: Any) -> dict:
    """节点 3b：直接回答（fallback 或 direct 路由）。"""
    question = str(state.get("question", ""))
    retry_count = int(state.get("retry_count", 0))

    if LANGCHAIN_OPENAI_AVAILABLE and os.getenv("OPENAI_API_KEY"):
        try:
            llm = ChatOpenAI(model="gpt-4o-mini", temperature=0)
            messages = [
                SystemMessage(content="You are a helpful assistant. Answer the user's question directly."),
                HumanMessage(content=question),
            ]
            result = llm.invoke(messages)
            return {"answer": result.content}
        except Exception as exc:
            return {"answer": f"[LLM error: {exc}] Question: {question}"}

    return {
        "answer": (
            f"[offline-mode direct-answer retry_count={retry_count}] "
            f"Question: {question}"
        )
    }


def _rewrite_query_node(state: Any) -> dict:
    """节点 4：重写查询（增加 retry_count）。"""
    retry_count = int(state.get("retry_count", 0))
    question = str(state.get("question", ""))
    # 简化实现：追加提示词后缀，让关键词更明确
    suffixes = {
        "tech": " technical details explanation",
        "career": " career advice job interview",
    }
    route = str(state.get("route", "direct"))
    suffix = suffixes.get(route, " more details")
    rewritten = question + suffix if retry_count == 0 else question
    return {
        "question": rewritten,
        "retry_count": retry_count + 1,
        "hits": [],  # 清空旧检索结果
    }


# ---------------------------------------------------------------------------
# 图构建
# ---------------------------------------------------------------------------


def build_graph() -> Any:
    """
    构建并编译 LangGraph StateGraph。

    缺少 langgraph 包时返回 None（而非 raise），保证离线测试可以 import 本文件。
    """
    if not LANGGRAPH_AVAILABLE:
        return None

    builder = StateGraph(RagState)

    builder.add_node("router", _route_node)
    builder.add_node("retrieve", _retrieve_node)
    builder.add_node("answer_from_retrieval", _answer_from_retrieval_node)
    builder.add_node("direct_answer", _direct_answer_node)
    builder.add_node("rewrite_query", _rewrite_query_node)

    builder.set_entry_point("router")
    builder.add_edge("router", "retrieve")
    builder.add_conditional_edges(
        "retrieve",
        _quality_gate_router,
        {
            "answer_from_retrieval": "answer_from_retrieval",
            "direct_answer": "direct_answer",
            "rewrite_query": "rewrite_query",
        },
    )
    builder.add_edge("answer_from_retrieval", END)
    builder.add_edge("direct_answer", END)
    builder.add_edge("rewrite_query", "retrieve")  # loop back

    return builder.compile()


# ---------------------------------------------------------------------------
# Demo
# ---------------------------------------------------------------------------


def run_demo() -> None:
    """演示 LangGraph 图执行，无法用 LangGraph 时展示离线节点调用。"""
    from unit14_shared import build_eval_summary, load_eval_cases, render_eval_summary

    print("=" * 60)
    print("Unit 14 / LangGraph RAG runtime demo")
    print("=" * 60)
    print(f"  LANGCHAIN_AVAILABLE      : {LANGCHAIN_AVAILABLE}")
    print(f"  LANGGRAPH_AVAILABLE      : {LANGGRAPH_AVAILABLE}")
    print(f"  LANGCHAIN_OPENAI_AVAILABLE: {LANGCHAIN_OPENAI_AVAILABLE}")
    print(f"  OPENAI_API_KEY set       : {bool(os.getenv('OPENAI_API_KEY'))}")

    demo_questions = [
        "What is the RAG pipeline and how does retrieval work?",
        "How should I prepare for an AI engineer interview?",
        "Hello, nice to meet you!",
    ]

    graph = build_graph()

    for question in demo_questions:
        print(f"\nQ: {question}")
        if graph is not None:
            result = graph.invoke({
                "question": question,
                "retry_count": 0,
                "max_retries": 1,
            })
            route = str(result.get("route", "?"))
            hits = list(result.get("hits", []))
            answer = str(result.get("answer", ""))
            for line in render_graph_snapshot(question, route, hits, answer):
                print(f"  {line}")
        else:
            # 离线演示：直接调用节点函数
            state: dict = {
                "question": question,
                "retry_count": 0,
                "max_retries": 1,
            }
            state.update(_route_node(state))
            state.update(_retrieve_node(state))
            step = _quality_gate_router(state)
            if step == "answer_from_retrieval":
                state.update(_answer_from_retrieval_node(state))
            else:
                state.update(_direct_answer_node(state))
            route = str(state.get("route", "?"))
            hits = list(state.get("hits", []))
            answer = str(state.get("answer", ""))
            for line in render_graph_snapshot(question, route, hits, answer):
                print(f"  {line}")

    # Offline eval
    print("\n" + "=" * 60)
    print("Offline eval (knowledge-keyword coverage)")
    print("=" * 60)
    cases = load_eval_cases()
    summary = build_eval_summary(cases)
    for line in render_eval_summary(summary):
        print(f"  {line}")


if __name__ == "__main__":
    run_demo()
