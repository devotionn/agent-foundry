"""
Unit 5 assistant runtime.

The assistant class owns the message loop, streaming output handling,
function-calling round trips, and session export.
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from openai import AsyncOpenAI
from rich.console import Console

try:
    from unit5_shared import (
        ROOT_DIR,
        SESSIONS_DIR,
        SYSTEM_PROMPT,
        build_assistant_tool_message,
        build_session_payload,
        build_session_stats,
        build_tool_result_message,
        compact_tool_call_buffer,
        fold_tool_call_delta,
        normalize_session_filename,
        parse_tool_arguments,
        preview_text,
        recent_visible_messages,
    )
except ModuleNotFoundError:
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from unit5_shared import (
        ROOT_DIR,
        SESSIONS_DIR,
        SYSTEM_PROMPT,
        build_assistant_tool_message,
        build_session_payload,
        build_session_stats,
        build_tool_result_message,
        compact_tool_call_buffer,
        fold_tool_call_delta,
        normalize_session_filename,
        parse_tool_arguments,
        preview_text,
        recent_visible_messages,
    )

try:
    from tools import TOOL_SCHEMAS, execute_tool
except ModuleNotFoundError:
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from tools import TOOL_SCHEMAS, execute_tool

load_dotenv(dotenv_path=ROOT_DIR / ".env")

DEFAULT_MODEL = os.getenv("DEFAULT_MODEL", "qwen-plus")
DEFAULT_EXTRA_BODY = {"enable_thinking": False}


class SmartAssistant:
    """Interactive assistant that combines streaming and function calling."""

    MAX_TOOL_ROUNDS = 8

    def __init__(
        self,
        console: Console,
        model: str | None = None,
        client: AsyncOpenAI | None = None,
        system_prompt: str | None = None,
    ) -> None:
        self.console = console
        self.model = model or DEFAULT_MODEL
        self.system_prompt = system_prompt or SYSTEM_PROMPT
        self.aclient = client or AsyncOpenAI(
            api_key=os.getenv("DASHSCOPE_API_KEY"),
            base_url=os.getenv("BASE_URL") or "https://dashscope.aliyuncs.com/compatible-mode/v1",
        )
        self.messages: list[dict[str, Any]] = [{"role": "system", "content": self.system_prompt}]
        self._session_start = datetime.now()

    async def chat(self, user_input: str) -> None:
        """Handle one user turn and continue until a final text answer is produced."""
        self.messages.append({"role": "user", "content": user_input})

        for round_index in range(self.MAX_TOOL_ROUNDS):
            has_more = await self._one_round(force_text=round_index == self.MAX_TOOL_ROUNDS - 1)
            if not has_more:
                return

        self.console.print("\n[dim red]工具调用达到最大轮次限制，已强制停止。[/dim red]")

    async def _one_round(self, force_text: bool = False) -> bool:
        """Run a single streaming LLM round. Return True when tool work should continue."""
        try:
            stream = await self.aclient.chat.completions.create(
                model=self.model,
                messages=self.messages,
                tools=TOOL_SCHEMAS,
                tool_choice="none" if force_text else "auto",
                stream=True,
                max_tokens=1500,
                temperature=0.7,
                extra_body=DEFAULT_EXTRA_BODY,
            )
        except Exception as exc:
            self.console.print(f"\n[red]API 请求失败：{exc}[/red]")
            return False

        text_buffer = ""
        tool_buffer: dict[int, dict[str, str]] = {}
        finish_reason = None

        async for chunk in stream:
            if not chunk.choices:
                continue

            choice = chunk.choices[0]
            if choice.finish_reason is not None:
                finish_reason = choice.finish_reason

            delta = choice.delta
            if delta.content:
                text_buffer += delta.content
                self.console.print(delta.content, end="", markup=False)

            for tool_delta in delta.tool_calls or []:
                function = tool_delta.function
                fold_tool_call_delta(
                    tool_buffer,
                    tool_delta.index,
                    tool_call_id=tool_delta.id,
                    name_part=function.name if function else None,
                    arguments_part=function.arguments if function else None,
                )

        if finish_reason == "tool_calls":
            try:
                tool_calls = compact_tool_call_buffer(tool_buffer)
            except ValueError as exc:
                self.console.print(f"\n[red]工具协议错误：{exc}[/red]")
                self.messages.append({"role": "assistant", "content": text_buffer or "工具调用失败。"})
                return False

            self.messages.append(build_assistant_tool_message(text_buffer or None, tool_calls))
            await self._execute_tools(tool_calls)
            return True

        if text_buffer:
            self.console.print()
        self.messages.append({"role": "assistant", "content": text_buffer or "(无回复)"})
        return False

    async def _execute_tools(self, tool_calls: list[dict[str, Any]]) -> None:
        """Execute tool calls, log them in the CLI, and append tool messages."""
        self.console.print()
        for tool_call in tool_calls:
            tool_name = tool_call["function"]["name"]
            raw_args = tool_call["function"]["arguments"]
            try:
                parsed_args = parse_tool_arguments(raw_args)
                result = execute_tool(tool_name, parsed_args)
            except ValueError as exc:
                parsed_args = {}
                result = f"[参数错误] {tool_name}: {exc}"

            joined_args = ", ".join(f"{key}={value!r}" for key, value in parsed_args.items())
            self.console.print(f"  [dim cyan]调用 {tool_name}({joined_args})[/dim cyan]")
            self.console.print(f"  [dim]{preview_text(result)}[/dim]")
            self.messages.append(build_tool_result_message(tool_call["id"], result))
        self.console.print()

    def clear(self) -> None:
        """Reset the conversation while keeping the system prompt."""
        self.messages = [{"role": "system", "content": self.system_prompt}]
        self._session_start = datetime.now()

    def save_session(self, filename: str | None = None) -> Path:
        """Export the visible session history to data/sessions."""
        safe_name = normalize_session_filename(filename, self._session_start)
        payload = build_session_payload(self.messages, self.model, self._session_start)
        file_path = SESSIONS_DIR / safe_name
        file_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return file_path

    def get_recent_history(self, n: int = 8) -> list[dict[str, str]]:
        """Return the latest visible messages for the CLI history command."""
        return recent_visible_messages(self.messages, n=n)

    def get_stats(self) -> dict[str, Any]:
        """Return runtime stats for the CLI status panel."""
        return build_session_stats(self.messages, self._session_start, self.model)
