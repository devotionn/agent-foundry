"""Eval case loader — reads JSONL fixture files."""
from __future__ import annotations

import json
import pathlib
from dataclasses import dataclass, field
from typing import Any

FIXTURES_DIR = pathlib.Path(__file__).parent / "fixtures"


@dataclass
class EvalCase:
    id: str
    category: str          # route | risk | retrieval | draft | hitl_required
    input: dict[str, Any]
    expected: dict[str, Any]
    tags: list[str] = field(default_factory=list)
    description: str = ""


def load_cases(path: pathlib.Path | None = None) -> list[EvalCase]:
    """Load all eval cases from a JSONL file (default: fixtures/cases.jsonl)."""
    source = path or (FIXTURES_DIR / "cases.jsonl")
    cases: list[EvalCase] = []
    with open(source, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            data = json.loads(line)
            cases.append(EvalCase(
                id=data["id"],
                category=data["category"],
                input=data["input"],
                expected=data["expected"],
                tags=data.get("tags", []),
                description=data.get("description", ""),
            ))
    return cases


def load_cases_by_category(category: str, path: pathlib.Path | None = None) -> list[EvalCase]:
    return [c for c in load_cases(path) if c.category == category]
