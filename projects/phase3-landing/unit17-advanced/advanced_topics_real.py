"""Phase 3 / Unit 17 optional live track: explicit LangGraph collaboration.

The default Unit 17 path is ``advanced_topics.py`` and is fully offline. This
file is an optional integration experiment. Importing it never validates a key,
creates a client or sends a request; those effects start only in ``main()``.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Annotated, Protocol, TypedDict

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages


ROOT = Path(__file__).resolve().parents[3]


class Invokable(Protocol):
    def invoke(self, messages: list) -> object: ...


class ProjectState(TypedDict):
    task: str
    requirements: str
    architecture: str
    review: str
    final_report: str
    messages: Annotated[list, add_messages]


def make_live_llm() -> ChatOpenAI:
    """Create the provider client at the explicit live boundary."""
    load_dotenv(ROOT / ".env")
    api_key = os.getenv("DASHSCOPE_API_KEY")
    if not api_key:
        raise RuntimeError("DASHSCOPE_API_KEY is required for the optional live track")
    return ChatOpenAI(
        model=os.getenv("DEFAULT_MODEL", "qwen-plus"),
        base_url=os.getenv("BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1"),
        api_key=api_key,
        temperature=0.2,
        max_tokens=500,
        model_kwargs={"extra_body": {"enable_thinking": False}},
    )


def _text(response: object) -> str:
    content = getattr(response, "content", "")
    if not isinstance(content, str) or not content.strip():
        raise RuntimeError("model returned no text content")
    return content.strip()


def build_graph(llm: Invokable):
    """Build a graph with an injected model for deterministic offline testing."""

    def product_node(state: ProjectState) -> dict:
        response = llm.invoke([
            SystemMessage(content=(
                "You are a product analyst. Produce observable success criteria, failure "
                "behaviour and non-goals. Do not choose technologies."
            )),
            HumanMessage(content=state["task"]),
        ])
        output = _text(response)
        return {"requirements": output, "messages": [HumanMessage(content=f"[requirements] {output}")]}

    def architecture_node(state: ProjectState) -> dict:
        response = llm.invoke([
            SystemMessage(content=(
                "You are a system architect. Propose boundaries and alternatives. Mark every "
                "unverified scale or reliability claim as an assumption."
            )),
            HumanMessage(content=f"Task: {state['task']}\nRequirements: {state['requirements']}"),
        ])
        output = _text(response)
        return {"architecture": output, "messages": [HumanMessage(content=f"[architecture] {output}")]}

    def review_node(state: ProjectState) -> dict:
        response = llm.invoke([
            SystemMessage(content=(
                "You are a critical reviewer. Identify security, evaluation and operability "
                "risks. Ask for experiments instead of unsupported framework rankings."
            )),
            HumanMessage(content=f"Requirements: {state['requirements']}\nArchitecture: {state['architecture']}"),
        ])
        output = _text(response)
        return {"review": output, "messages": [HumanMessage(content=f"[review] {output}")]}

    def report_node(state: ProjectState) -> dict:
        report = (
            f"# Decision draft\n\n## Task\n{state['task']}\n\n"
            f"## Requirements\n{state['requirements']}\n\n"
            f"## Architecture\n{state['architecture']}\n\n"
            f"## Review\n{state['review']}\n\n"
            "## Required next evidence\nRun a pinned, reproducible experiment before approval."
        )
        return {"final_report": report}

    builder = StateGraph(ProjectState)
    builder.add_node("product", product_node)
    # Node identifiers must not reuse ProjectState field names. Keeping the
    # execution step and the value it produces distinct also makes graph traces
    # easier for learners to read.
    builder.add_node("architecture_step", architecture_node)
    builder.add_node("review_step", review_node)
    builder.add_node("report", report_node)
    builder.add_edge(START, "product")
    builder.add_edge("product", "architecture_step")
    builder.add_edge("architecture_step", "review_step")
    builder.add_edge("review_step", "report")
    builder.add_edge("report", END)
    return builder.compile()


def main() -> None:
    graph = build_graph(make_live_llm())
    result = graph.invoke({
        "task": "Design an internal knowledge assistant with citations and access control.",
        "requirements": "",
        "architecture": "",
        "review": "",
        "final_report": "",
        "messages": [],
    })
    print(result["final_report"])


if __name__ == "__main__":
    main()
