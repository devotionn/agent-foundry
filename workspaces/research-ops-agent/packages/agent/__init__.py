"""LangGraph research workflow package.

Public surface:
    build_graph()    — compile and return the StateGraph
    initial_state()  — construct a clean starting ResearchState
    ResearchState    — the shared state TypedDict
"""
from packages.agent.workflow import build_graph, initial_state
from packages.agent.state import ResearchState

__all__ = ["build_graph", "initial_state", "ResearchState"]
