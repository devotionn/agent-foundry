"""
Unit 2 shared helpers.

These helpers are intentionally kept free of network calls so the
teaching scripts and offline tests can reuse them.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

THIS_DIR = Path(__file__).resolve().parent
ROOT_DIR = THIS_DIR.parents[2]
DATA_FILE = THIS_DIR / "data" / "prompt_cases.json"


def load_prompt_cases(path: str | Path | None = None) -> dict[str, Any]:
    """Load the Unit 2 data file."""
    data_path = Path(path) if path is not None else DATA_FILE
    return json.loads(data_path.read_text(encoding="utf-8"))


def extract_json_text(raw_text: str) -> str:
    """
    Extract the JSON-looking body from an LLM response.

    Handles the two most common failure modes:
    1. JSON wrapped in ```json fences
    2. JSON preceded/followed by explanatory text
    """
    text = (raw_text or "").strip()
    if not text:
        return ""

    if "```" in text:
        code_blocks = re.findall(r"```(?:json)?\s*([\s\S]*?)```", text, flags=re.IGNORECASE)
        for block in code_blocks:
            candidate = block.strip()
            if candidate:
                text = candidate
                break

    if not text.startswith("{") and not text.startswith("["):
        match = re.search(r"(\{[\s\S]*\}|\[[\s\S]*\])", text)
        if match:
            text = match.group(1).strip()

    return text.strip()


def parse_json_response(raw_text: str) -> Any:
    """Parse a JSON response after applying common cleanup rules."""
    return json.loads(extract_json_text(raw_text))


def format_history_as_text(history: list[dict[str, str]], include_system: bool = False) -> str:
    """Render conversation history into plain text for analysis prompts."""
    lines = []
    for message in history:
        role = message.get("role", "")
        if not include_system and role == "system":
            continue
        lines.append(f"{role}: {message.get('content', '')}")
    return "\n".join(lines)


def count_turns(history: list[dict[str, str]]) -> int:
    """Count visible user/assistant turns."""
    visible_count = len([m for m in history if m.get("role") in {"user", "assistant"}])
    return visible_count // 2
