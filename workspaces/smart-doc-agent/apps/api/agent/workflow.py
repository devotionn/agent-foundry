"""
LangGraph RAG workflow.

Graph topology:
  START → retrieve → grade_documents → generate → END

State definition:
  AgentState carries everything the nodes need; nodes mutate and return it.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph

from agent.prompts import (
    GRADING_PROMPT_TEMPLATE,
    QA_PROMPT_TEMPLATE,
    SYSTEM_PROMPT,
)
from core.config import settings
from core.exceptions import LLMError
from core.logging import get_logger
from rag.retriever import retrieve
from rag.vectorstore import SearchResult

logger = get_logger(__name__)


# ── State ──────────────────────────────────────────────────────────────────────

@dataclass
class Citation:
    doc_id: str
    filename: str
    excerpt: str
    chunk_index: int
    score: float


@dataclass
class AgentState:
    session_id: str
    query: str
    knowledge_base_id: str = "default"
    history: list[dict[str, str]] = field(default_factory=list)
    documents: list[SearchResult] = field(default_factory=list)
    answer: str = ""
    citations: list[Citation] = field(default_factory=list)
    is_grounded: bool = False
    latency_ms: int = 0


# ── LLM client ────────────────────────────────────────────────────────────────

def _get_llm() -> ChatOpenAI:
    return ChatOpenAI(
        model=settings.DEFAULT_MODEL,
        api_key=settings.DASHSCOPE_API_KEY,
        base_url=settings.BASE_URL,
        temperature=0.1,
    )


# ── Node functions ─────────────────────────────────────────────────────────────

async def retrieve_node(state: AgentState) -> AgentState:
    """Retrieve relevant document chunks for the user query."""
    results = await retrieve(
        query=state.query,
        knowledge_base_id=state.knowledge_base_id,
        top_k=settings.TOP_K_RETRIEVAL,
    )
    state.documents = results
    logger.info(
        "retrieve_node_done",
        session_id=state.session_id,
        docs_found=len(results),
    )
    return state


async def grade_documents_node(state: AgentState) -> AgentState:
    """
    Lightweight relevance filter — drop any chunk whose similarity is
    below the minimum threshold (already enforced in vectorstore, but we
    add a secondary LLM-free gate here for cheap additional filtering).
    """
    state.documents = [
        d for d in state.documents
        if d.score >= settings.MIN_RELEVANCE_SCORE
    ]
    return state


async def generate_node(state: AgentState) -> AgentState:
    """
    Generate the final answer using the LLM and grade groundedness.
    """
    llm = _get_llm()

    # Build context block
    context_parts: list[str] = []
    for doc in state.documents:
        context_parts.append(
            f"[Source ID:{doc.doc_id} | File:{doc.filename} | Chunk:{doc.chunk_index}]\n"
            f"{doc.excerpt}"
        )
    context = "\n\n---\n\n".join(context_parts) if context_parts else "(no relevant documents found)"

    # Build conversation history string
    history_lines: list[str] = []
    for turn in state.history[-(settings.MAX_CONTEXT_TURNS * 2):]:
        role = turn.get("role", "user").capitalize()
        history_lines.append(f"{role}: {turn.get('content', '')}")
    history = "\n".join(history_lines) if history_lines else "(new conversation)"

    qa_prompt = QA_PROMPT_TEMPLATE.format(
        history=history,
        context=context,
        query=state.query,
    )

    messages: list[Any] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": qa_prompt},
    ]

    try:
        import asyncio
        response = await asyncio.to_thread(llm.invoke, messages)
        answer = response.content if hasattr(response, "content") else str(response)
    except Exception as exc:
        logger.error("generate_node_llm_error", error=str(exc))
        raise LLMError(f"LLM call failed: {exc}") from exc

    state.answer = answer

    # Build citations from retrieved docs
    state.citations = [
        Citation(
            doc_id=doc.doc_id,
            filename=doc.filename,
            excerpt=doc.excerpt[:200],
            chunk_index=doc.chunk_index,
            score=doc.score,
        )
        for doc in state.documents
    ]

    # Grade groundedness
    state.is_grounded = await _grade_groundedness(llm, context, answer)

    logger.info(
        "generate_node_done",
        session_id=state.session_id,
        answer_len=len(answer),
        is_grounded=state.is_grounded,
    )
    return state


async def _grade_groundedness(llm: ChatOpenAI, context: str, answer: str) -> bool:
    """Ask the LLM to self-assess if the answer is grounded in context."""
    prompt = GRADING_PROMPT_TEMPLATE.format(context=context[:2000], answer=answer[:1000])
    try:
        import asyncio
        response = await asyncio.to_thread(
            llm.invoke,
            [{"role": "user", "content": prompt}],
        )
        text = response.content if hasattr(response, "content") else str(response)
        obj = json.loads(text.strip())
        return bool(obj.get("grounded", False))
    except Exception:
        # Grounding check is best-effort; default to True on failure
        return True


# ── Graph assembly ─────────────────────────────────────────────────────────────

def build_workflow() -> Any:
    """Compile and return the LangGraph StateGraph."""
    builder: StateGraph = StateGraph(AgentState)

    builder.add_node("retrieve", retrieve_node)
    builder.add_node("grade_documents", grade_documents_node)
    builder.add_node("generate", generate_node)

    builder.add_edge(START, "retrieve")
    builder.add_edge("retrieve", "grade_documents")
    builder.add_edge("grade_documents", "generate")
    builder.add_edge("generate", END)

    return builder.compile()


# ── Singleton ──────────────────────────────────────────────────────────────────

_workflow: Any = None


def get_workflow() -> Any:
    global _workflow
    if _workflow is None:
        _workflow = build_workflow()
    return _workflow
