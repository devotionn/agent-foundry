"""
Unit 5 shared helpers.

These helpers keep the assistant runtime contract, session persistence,
and teaching data separate from the interactive CLI and provider calls.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

THIS_DIR = Path(__file__).resolve().parent
ROOT_DIR = THIS_DIR.parents[2]
DATA_DIR = THIS_DIR / "data"
SESSIONS_DIR = DATA_DIR / "sessions"
ASSISTANT_CASES_FILE = DATA_DIR / "assistant_cases.json"
DEMO_QUESTIONS_FILE = DATA_DIR / "demo_questions.json"

SESSIONS_DIR.mkdir(parents=True, exist_ok=True)

REQUIRED_ASSISTANT_CASE_KEYS = {
    "assistant_name",
    "system_prompt",
    "cli_commands",
    "tool_expectations",
    "teaching_notes",
}


def load_assistant_cases(path: str | Path | None = None) -> dict[str, Any]:
    """Load and validate the Unit 5 assistant data file."""
    data_path = Path(path) if path is not None else ASSISTANT_CASES_FILE
    payload = json.loads(data_path.read_text(encoding="utf-8"))
    return validate_assistant_cases(payload)


def validate_assistant_cases(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate the minimum schema needed by Unit 5 runtime and docs."""
    missing = sorted(REQUIRED_ASSISTANT_CASE_KEYS - payload.keys())
    if missing:
        raise ValueError(f"assistant_cases.json missing keys: {', '.join(missing)}")

    if not payload["assistant_name"].strip():
        raise ValueError("assistant_name must not be empty")
    if len(payload["system_prompt"].strip()) < 80:
        raise ValueError("system_prompt should contain enough detail for the lesson")
    if len(payload["cli_commands"]) < 5:
        raise ValueError("cli_commands should contain at least 5 commands")
    if len(payload["tool_expectations"]) < 5:
        raise ValueError("tool_expectations should contain at least 5 items")

    teaching_notes = payload["teaching_notes"]
    if len(teaching_notes.get("core_focus", [])) < 3:
        raise ValueError("teaching_notes.core_focus should contain at least 3 items")
    if len(teaching_notes.get("production_checklist", [])) < 3:
        raise ValueError("teaching_notes.production_checklist should contain at least 3 items")

    return payload


def load_demo_questions(path: str | Path | None = None) -> list[str]:
    """Load and validate the non-interactive demo questions."""
    data_path = Path(path) if path is not None else DEMO_QUESTIONS_FILE
    payload = json.loads(data_path.read_text(encoding="utf-8"))
    if not isinstance(payload, list) or len(payload) < 4:
        raise ValueError("demo_questions.json should contain at least 4 prompts")
    if not all(isinstance(item, str) and item.strip() for item in payload):
        raise ValueError("demo_questions.json must contain non-empty strings")
    return payload


ASSISTANT_CASES = load_assistant_cases()
SYSTEM_PROMPT = ASSISTANT_CASES["system_prompt"]


def fold_tool_call_delta(
    buffer: dict[int, dict[str, str]],
    index: int,
    tool_call_id: str | None = None,
    name_part: str | None = None,
    arguments_part: str | None = None,
) -> dict[str, str]:
    """Accumulate streaming tool-call fragments into a stable buffer."""
    entry = buffer.setdefault(index, {"id": "", "name": "", "arguments": ""})
    if tool_call_id:
        entry["id"] = tool_call_id
    if name_part:
        entry["name"] += name_part
    if arguments_part:
        entry["arguments"] += arguments_part
    return entry


def compact_tool_call_buffer(buffer: dict[int, dict[str, str]]) -> list[dict[str, Any]]:
    """Convert the streaming buffer into the final tool_calls payload."""
    if not buffer:
        raise ValueError("tool call buffer is empty")

    tool_calls: list[dict[str, Any]] = []
    for index, entry in sorted(buffer.items()):
        if not entry["id"]:
            raise ValueError(f"tool call at index {index} is missing an id")
        if not entry["name"]:
            raise ValueError(f"tool call at index {index} is missing a function name")
        tool_calls.append(
            {
                "id": entry["id"],
                "type": "function",
                "function": {
                    "name": entry["name"],
                    "arguments": entry["arguments"],
                },
            }
        )
    return tool_calls


def parse_tool_arguments(raw_args: str) -> dict[str, Any]:
    """Parse tool arguments defensively and ensure the result is a dict."""
    text = (raw_args or "").strip()
    if not text:
        return {}

    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{[\s\S]*\}", text)
        if not match:
            raise ValueError("arguments are not valid JSON") from None
        parsed = json.loads(match.group(0))

    if not isinstance(parsed, dict):
        raise ValueError("tool arguments must decode to an object")
    return parsed


def build_assistant_tool_message(text: str | None, tool_calls: list[dict[str, Any]]) -> dict[str, Any]:
    """Build the assistant message that announces tool calls."""
    return {
        "role": "assistant",
        "content": text or None,
        "tool_calls": tool_calls,
    }


def build_tool_result_message(tool_call_id: str, content: str) -> dict[str, str]:
    """Build the role=tool message that closes one tool call."""
    return {
        "role": "tool",
        "tool_call_id": tool_call_id,
        "content": str(content),
    }


def preview_text(text: str, limit: int = 120) -> str:
    """Return a compact one-line preview for CLI logs."""
    single_line = (text or "").replace("\n", " ").strip()
    if len(single_line) <= limit:
        return single_line
    return single_line[: limit - 1] + "…"


def visible_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return only user-facing messages that are meaningful to inspect or export."""
    visible: list[dict[str, Any]] = []
    for message in messages:
        role = message.get("role")
        if role not in {"user", "assistant"}:
            continue
        content = message.get("content")
        if role == "assistant" and not content:
            continue
        visible.append({"role": role, "content": content or ""})
    return visible


def recent_visible_messages(messages: list[dict[str, Any]], n: int = 8) -> list[dict[str, Any]]:
    """Return the latest visible messages for the CLI history command."""
    if n <= 0:
        return []
    return visible_messages(messages)[-n:]


def normalize_session_filename(filename: str | None, session_start: datetime) -> str:
    """Return a safe JSON filename for session export."""
    if not filename:
        filename = f"session_{session_start.strftime('%Y%m%d_%H%M%S')}.json"
    if not filename.endswith(".json"):
        filename += ".json"
    return Path(filename).name


def build_session_payload(
    messages: list[dict[str, Any]],
    model: str,
    session_start: datetime,
    saved_at: datetime | None = None,
) -> dict[str, Any]:
    """Build the JSON payload written to data/sessions."""
    exportable = visible_messages(messages)
    saved_time = saved_at or datetime.now()
    return {
        "saved_at": saved_time.isoformat(),
        "session_start": session_start.isoformat(),
        "model": model,
        "message_count": len(exportable),
        "tool_message_count": sum(1 for item in messages if item.get("role") == "tool"),
        "messages": exportable,
    }


def build_session_stats(
    messages: list[dict[str, Any]],
    session_start: datetime,
    model: str,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Return stable session stats for the CLI status panel."""
    counts = Counter(message.get("role", "?") for message in messages)
    current_time = now or datetime.now()
    elapsed = str(current_time - session_start).split(".")[0]
    assistant_with_tools = sum(1 for item in messages if item.get("role") == "assistant" and item.get("tool_calls"))
    final_responses = sum(1 for item in messages if item.get("role") == "assistant" and item.get("content"))
    return {
        "user_messages": counts.get("user", 0),
        "assistant_messages": counts.get("assistant", 0),
        "final_responses": final_responses,
        "tool_rounds": assistant_with_tools,
        "tool_calls": counts.get("tool", 0),
        "total_messages": len(messages),
        "elapsed": elapsed,
        "model": model,
    }
