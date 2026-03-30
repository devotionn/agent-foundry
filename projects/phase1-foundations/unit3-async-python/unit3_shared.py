"""
Unit 3 shared helpers.

These helpers stay free of network I/O so the async lesson can explain
control flow separately from provider calls and can be tested offline.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

THIS_DIR = Path(__file__).resolve().parent
ROOT_DIR = THIS_DIR.parents[2]
DATA_FILE = THIS_DIR / "data" / "async_cases.json"

REQUIRED_CASE_KEYS = {
    "season_prompts",
    "gather_questions",
    "streaming_case",
    "batch_tasks",
    "summary_article",
    "summary_styles",
    "demo_settings",
    "teaching_notes",
}


def load_async_cases(path: str | Path | None = None) -> dict[str, Any]:
    """Load and validate the Unit 3 data file."""
    data_path = Path(path) if path is not None else DATA_FILE
    payload = json.loads(data_path.read_text(encoding="utf-8"))
    return validate_async_cases(payload)


def validate_async_cases(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate the minimum schema needed by Unit 3 demos and docs."""
    missing = sorted(REQUIRED_CASE_KEYS - payload.keys())
    if missing:
        raise ValueError(f"async_cases.json missing keys: {', '.join(missing)}")

    if len(payload["season_prompts"]) < 4:
        raise ValueError("season_prompts should contain at least 4 prompts")
    if len(payload["summary_styles"]) < 3:
        raise ValueError("summary_styles should contain at least 3 styles")

    streaming_case = payload["streaming_case"]
    if not streaming_case.get("system_prompt") or not streaming_case.get("user_prompt"):
        raise ValueError("streaming_case requires system_prompt and user_prompt")

    settings = payload["demo_settings"]
    for key in ("sync_vs_async_concurrency", "main_concurrency", "batch_timeout_seconds"):
        value = settings.get(key)
        if not isinstance(value, (int, float)) or value <= 0:
            raise ValueError(f"demo_settings.{key} must be a positive number")

    checklist = payload["teaching_notes"].get("production_checklist", [])
    if len(checklist) < 3:
        raise ValueError("teaching_notes.production_checklist should contain at least 3 items")

    return payload


def compute_speedup(sync_time: float, async_time: float) -> float:
    """Compute speedup while avoiding division-by-zero cases."""
    if async_time <= 0:
        return 0.0
    return round(sync_time / async_time, 2)


def estimate_batch_rounds(total_tasks: int, max_concurrency: int) -> int:
    """
    Estimate how many scheduling rounds are needed to let all tasks enter
    the protected API section at least once.
    """
    if total_tasks <= 0 or max_concurrency <= 0:
        return 0
    return math.ceil(total_tasks / max_concurrency)


def describe_concurrency_plan(total_tasks: int, max_concurrency: int) -> str:
    """Render a beginner-friendly sentence that explains semaphore behavior."""
    rounds = estimate_batch_rounds(total_tasks, max_concurrency)
    return (
        f"{total_tasks} 个任务配合 Semaphore({max_concurrency})，"
        f"至少需要 {rounds} 轮才能全部进入 API 调用区。"
    )


def build_user_messages(prompt: str, system_prompt: str | None = None) -> list[dict[str, str]]:
    """Build the smallest useful chat message payload."""
    messages: list[dict[str, str]] = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})
    return messages


def build_summary_messages(article: str, style: str) -> list[dict[str, str]]:
    """Build prompt messages for the multi-style summary demo."""
    return build_user_messages(article, system_prompt=f"用{style}风格总结下文，30字以内。")


def classify_batch_result(result: Any) -> str:
    """Classify demo outputs so logs can distinguish success from degradations."""
    if isinstance(result, Exception):
        return "ERR"

    text = str(result)
    if text.startswith("[超时") or text.startswith("[错误"):
        return "WARN"
    return "OK"


def format_batch_result(task: str, result: Any) -> str:
    """Render a stable one-line batch result for logs and tests."""
    status = classify_batch_result(result)
    if isinstance(result, Exception):
        detail = f"{type(result).__name__}: {result}"
    else:
        detail = str(result)
    return f"[{status}] {task} -> {detail}"
