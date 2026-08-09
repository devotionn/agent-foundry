"""Phase 3 / Unit 17: evidence-driven engineering decisions (offline).

TEACHING-ONLY
Purpose: practise protocol boundaries, workflow decomposition, resilience and ADRs.
Simulates: deterministic tool discovery and role hand-offs.
Does not simulate: a real MCP SDK, real model quality or production reliability.
Upgrade: verify current official specifications, pin versions and run an integration test.

This module is intentionally import-safe and performs no network calls.
"""

from __future__ import annotations

import ast
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable


DATA_DIR = Path(__file__).parent / "data"


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    description: str
    handler: Callable[..., Any]


class TeachingToolCatalog:
    """A tiny local catalog for learning discovery/call boundaries.

    It is deliberately not named MCPServer: a Python method call does not prove
    conformance with a rapidly evolving external protocol.
    """

    def __init__(self) -> None:
        self._tools: dict[str, ToolDefinition] = {}

    def register(self, tool: ToolDefinition) -> None:
        if not tool.name or tool.name in self._tools:
            raise ValueError("tool name must be non-empty and unique")
        self._tools[tool.name] = tool

    def list_tools(self) -> list[dict[str, str]]:
        return [
            {"name": tool.name, "description": tool.description}
            for tool in self._tools.values()
        ]

    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        tool = self._tools.get(name)
        if tool is None:
            return {"ok": False, "error_type": "unknown_tool", "error": name}
        try:
            return {"ok": True, "result": tool.handler(**arguments)}
        except (TypeError, ValueError) as exc:
            return {"ok": False, "error_type": "invalid_arguments", "error": str(exc)}
        except Exception as exc:  # boundary: convert provider failure to data
            return {"ok": False, "error_type": "tool_error", "error": str(exc)}


_BINARY_OPERATORS: dict[type[ast.operator], Callable[[float, float], float]] = {
    ast.Add: lambda a, b: a + b,
    ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b,
    ast.Div: lambda a, b: a / b,
    ast.Pow: lambda a, b: a**b,
}
_UNARY_OPERATORS: dict[type[ast.unaryop], Callable[[float], float]] = {
    ast.UAdd: lambda value: value,
    ast.USub: lambda value: -value,
}


def safe_calculate(expression: str) -> float:
    """Evaluate arithmetic via an allow-listed AST; never execute Python code."""
    if len(expression) > 100:
        raise ValueError("expression too long")
    tree = ast.parse(expression, mode="eval")

    def visit(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return visit(node.body)
        if isinstance(node, ast.Constant) and type(node.value) in {int, float}:
            return float(node.value)
        if isinstance(node, ast.BinOp) and type(node.op) in _BINARY_OPERATORS:
            return _BINARY_OPERATORS[type(node.op)](visit(node.left), visit(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPERATORS:
            return _UNARY_OPERATORS[type(node.op)](visit(node.operand))
        raise ValueError(f"unsupported expression node: {type(node).__name__}")

    result = visit(tree)
    if abs(result) > 1e100:
        raise ValueError("result outside teaching limit")
    return result


@dataclass(frozen=True)
class ProjectState:
    brief: str
    requirements: tuple[str, ...] = ()
    architecture: tuple[str, ...] = ()
    risks: tuple[str, ...] = ()


def product_step(state: ProjectState) -> ProjectState:
    requirements = (
        "define one observable user success criterion",
        "define failure and refusal behaviour",
        "capture latency, cost and quality evidence",
    )
    return ProjectState(state.brief, requirements, state.architecture, state.risks)


def architecture_step(state: ProjectState) -> ProjectState:
    if not state.requirements:
        raise ValueError("requirements must be produced before architecture")
    architecture = (
        "separate HTTP, workflow and provider boundaries",
        "persist durable state before background execution",
        "make authentication and data ownership explicit",
    )
    return ProjectState(state.brief, state.requirements, architecture, state.risks)


def review_step(state: ProjectState) -> ProjectState:
    if not state.architecture:
        raise ValueError("architecture must be produced before review")
    risks = (
        "mock success may hide provider failure",
        "evaluation data may not represent real traffic",
        "untrusted content may cross tool or rendering boundaries",
    )
    return ProjectState(state.brief, state.requirements, state.architecture, risks)


def run_offline_workflow(brief: str) -> ProjectState:
    state = ProjectState(brief=brief.strip())
    if not state.brief:
        raise ValueError("brief must not be empty")
    return review_step(architecture_step(product_step(state)))


@dataclass(frozen=True)
class DecisionOption:
    name: str
    evidence: tuple[str, ...]
    risks: tuple[str, ...]
    experiment: str


def validate_decision_option(option: DecisionOption) -> None:
    """Reject star ratings and demand reproducible evidence for comparisons."""
    if not option.evidence:
        raise ValueError(f"{option.name}: at least one evidence item is required")
    if not option.risks:
        raise ValueError(f"{option.name}: at least one risk is required")
    if not option.experiment.strip():
        raise ValueError(f"{option.name}: a falsifiable experiment is required")


def build_adr(title: str, context: str, options: list[DecisionOption], decision: str) -> str:
    if len(options) < 2:
        raise ValueError("compare at least two options")
    for option in options:
        validate_decision_option(option)
    names = {option.name for option in options}
    if decision not in names:
        raise ValueError("decision must name one compared option")

    lines = [f"# ADR: {title}", "", "## Context", context.strip(), "", "## Options"]
    for option in options:
        lines.extend([
            "",
            f"### {option.name}",
            f"Evidence: {'; '.join(option.evidence)}",
            f"Risks: {'; '.join(option.risks)}",
            f"Experiment: {option.experiment}",
        ])
    lines.extend(["", "## Decision", decision, "", "## Revisit when", "Constraints or experiment results change."])
    return "\n".join(lines)


def demo() -> None:
    catalog = TeachingToolCatalog()
    catalog.register(ToolDefinition("calculate", "Allow-listed arithmetic", safe_calculate))
    print("[Tool catalog]")
    print(json.dumps(catalog.list_tools(), ensure_ascii=False, indent=2))
    print(catalog.call_tool("calculate", {"expression": "(12 + 8) / 4"}))

    state = run_offline_workflow("Build a cited internal knowledge assistant")
    print("\n[Workflow evidence]")
    print(json.dumps(asdict(state), ensure_ascii=False, indent=2))

    options = [
        DecisionOption(
            "manual state machine",
            ("small benchmark covers all required branches",),
            ("custom persistence and tracing work",),
            "implement three branches and measure failure diagnosis time",
        ),
        DecisionOption(
            "graph framework",
            ("prototype demonstrates explicit state and replay",),
            ("dependency and migration cost",),
            "repeat the same benchmark with pinned framework version",
        ),
    ]
    report = build_adr("Workflow orchestration", state.brief, options, "manual state machine")
    print("\n[ADR]\n" + report)


if __name__ == "__main__":
    demo()
