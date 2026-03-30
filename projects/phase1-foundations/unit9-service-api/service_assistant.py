"""
Phase 1 / Unit 9 — ApiAssistantService 运行时层（service_assistant.py）
=========================================================================
这个文件是 Unit 9 的 service 核心：把前面几个单元的能力（记忆、工具调用、日志）
整合成一个可以被 FastAPI 调用的 service 对象。

职责边界：
    "纯逻辑"都在 unit9_shared.py：
        - SessionState 数据契约
        - build_messages()        — 构建发给模型的 messages 列表
        - should_compress()       — 是否需要压缩历史
        - split_for_compression() — 切分旧消息和窗口消息
        - build_summary_messages() — 构建摘要请求 messages
        - fallback_summary()      — LLM 摘要失败时的降级
        - execute_tool()          — 工具分发
        - build_chat_result()     — 构造 chat response payload
        - build_request_log()     — 构造 request log record
        - load_sessions()         — 从文件加载 sessions
        - save_sessions()         — sessions 持久化

    这个文件只处理"必须联网或访问文件系统才能做的事"：
        - 持有 OpenAI client
        - 调用 client.chat.completions.create()
        - 写入 request_log.jsonl

整个 Unit 9 中唯一触碰 OpenAI API 的代码路径是 ApiAssistantService._call_llm()。
    这个设计使得测试可以 mock 整个 service，而不需要真实 API key。
"""

from __future__ import annotations

import json
import os
import uuid
from pathlib import Path
from time import perf_counter
from typing import Any

from dotenv import load_dotenv
from openai import OpenAI

from unit9_shared import (
    SESSIONS_FILE,
    TOOL_MAP,
    SessionState,
    build_chat_result,
    build_messages,
    build_request_log,
    build_summary_messages,
    execute_tool,
    fallback_summary,
    load_sessions,
    request_log_to_dict,
    save_sessions,
    session_state_to_dict,
    should_compress,
    split_for_compression,
)

# ================================================================
# 路径与配置
# ================================================================

ROOT_DIR = Path(__file__).resolve().parents[3]
DATA_DIR = Path(__file__).parent / "data"
REQUEST_LOG = DATA_DIR / "request_log.jsonl"
DATA_DIR.mkdir(parents=True, exist_ok=True)

load_dotenv(ROOT_DIR / ".env")

MODEL = os.getenv("DEFAULT_MODEL", "qwen-plus")
BASE_URL = os.getenv("BASE_URL") or "https://dashscope.aliyuncs.com/compatible-mode/v1"

# ================================================================
# Prompts
# ================================================================

SYSTEM_PROMPT = """\
你是一个通过 API 提供能力的 AI 助手。
规则：
- 遇到精确计算必须调用 calculator
- 遇到当前时间必须调用 get_datetime
- 回答简洁直接
- 如果看到"历史摘要"，把它视为旧对话压缩后的有效上下文
"""

SUMMARY_PROMPT = """\
请把下面较早的历史对话压缩成一个短摘要，保留：
- 用户当前目标
- 关键约束
- 已完成内容
- 未完成事项
直接输出摘要正文，不要加代码块。
"""

# ================================================================
# ApiAssistantService
# ================================================================

class ApiAssistantService:
    """
    Unit 9 的核心 service 类。

    职责：
        - 管理 session 的加载 / 更新 / 持久化
        - 拼接 messages 并调用模型
        - 处理 tool_calls（多轮工具调用）
        - 触发历史压缩（超过阈值时压缩旧消息）
        - 写入 request_log.jsonl

    参数化设计（便于测试注入）：
        sessions_file — 默认是 data/sessions.json，测试可替换为临时文件
        log_file      — 默认是 data/request_log.jsonl，测试可替换

    这个类的实例由 app.py 的 create_app() 工厂函数创建并注入，
    而不是在 import 时作为全局变量立即实例化。
    好处：测试可以传入 mock service，不需要真实 API key。
    """

    WINDOW_SIZE = 6
    SUMMARY_TRIGGER = 10
    MAX_TOOL_ROUNDS = 4

    def __init__(
        self,
        sessions_file: Path = SESSIONS_FILE,
        log_file: Path = REQUEST_LOG,
    ) -> None:
        self.client = OpenAI(
            api_key=os.getenv("DASHSCOPE_API_KEY"),
            base_url=BASE_URL,
        )
        self.sessions_file = sessions_file
        self.log_file = log_file
        self.log_file.parent.mkdir(parents=True, exist_ok=True)
        self.sessions: dict[str, SessionState] = load_sessions(sessions_file)

    # ── Public API ────────────────────────────────────────────────────

    def chat(self, session_id: str, user_input: str) -> dict[str, Any]:
        """
        处理一次对话请求，返回 ChatResult dict。

        流程：
            1. 获取或创建 session
            2. 构建 messages（system + summary + window + user）
            3. 多轮调用 LLM，处理 tool_calls
            4. 更新 session state（messages / turns / summary）
            5. 持久化 session
            6. 写 request log
            7. 返回 ChatResult
        """
        trace_id = uuid.uuid4().hex[:12]
        t_start = perf_counter()
        state = self._get_or_create(session_id)

        messages = build_messages(
            state, user_input, SYSTEM_PROMPT, self.WINDOW_SIZE
        )

        # 多轮工具调用
        used_tools: list[str] = []
        answer = "(无回答)"

        for round_idx in range(self.MAX_TOOL_ROUNDS):
            force_text = round_idx == self.MAX_TOOL_ROUNDS - 1
            response = self._call_llm(
                messages,
                tools=list(TOOL_DEFINITIONS),
                tool_choice="none" if force_text else "auto",
            )
            choice = response.choices[0]

            if choice.finish_reason == "tool_calls" and choice.message.tool_calls:
                # 把 assistant tool_call 消息加入 messages
                messages.append({
                    "role": "assistant",
                    "content": choice.message.content,
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.function.name,
                                "arguments": tc.function.arguments or "{}",
                            },
                        }
                        for tc in choice.message.tool_calls
                    ],
                })
                # 执行工具并追加 tool result 消息
                for tc in choice.message.tool_calls:
                    fn_name = tc.function.name
                    try:
                        fn_args = json.loads(tc.function.arguments or "{}")
                    except json.JSONDecodeError:
                        fn_args = {}
                    result = execute_tool(fn_name, fn_args)
                    used_tools.append(fn_name)
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": result,
                    })
                continue  # 继续下一轮

            # 文本回答，结束循环
            answer = choice.message.content or "(无回答)"
            break

        # 更新 session state
        state.recent_messages.extend([
            {"role": "user", "content": user_input},
            {"role": "assistant", "content": answer},
        ])
        state.total_turns += 1
        from datetime import datetime
        state.updated_at = datetime.now().isoformat()

        self._compress_if_needed(state)
        save_sessions(self.sessions, self.sessions_file)

        latency_ms = round((perf_counter() - t_start) * 1000, 2)
        log_record = build_request_log(
            trace_id=trace_id,
            session_id=session_id,
            user_input=user_input,
            answer=answer,
            used_tools=used_tools,
            latency_ms=latency_ms,
        )
        self._write_log(log_record)

        return build_chat_result(
            session_id=session_id,
            answer=answer,
            used_tools=used_tools,
            trace_id=trace_id,
            has_summary=bool(state.summary),
            recent_message_count=len(state.recent_messages),
        )

    def get_session(self, session_id: str) -> dict[str, Any] | None:
        """返回 session 的完整状态 dict，不存在时返回 None。"""
        state = self.sessions.get(session_id)
        if state is None:
            return None
        return session_state_to_dict(state)

    def delete_session(self, session_id: str) -> bool:
        """删除 session，返回是否真的存在并删除了（用于映射到 404）。"""
        existed = session_id in self.sessions
        self.sessions.pop(session_id, None)
        save_sessions(self.sessions, self.sessions_file)
        return existed

    # ── Private helpers ───────────────────────────────────────────────

    def _get_or_create(self, session_id: str) -> SessionState:
        if session_id not in self.sessions:
            self.sessions[session_id] = SessionState(session_id=session_id)
        return self.sessions[session_id]

    def _call_llm(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str = "auto",
    ) -> Any:
        """
        唯一触碰 OpenAI client 的函数。

        隔离在这里的好处：测试只需要 mock _call_llm，
        chat() 的其余所有逻辑（工具分发、消息拼接、日志）都可以真正执行。
        """
        kwargs: dict[str, Any] = {
            "model": MODEL,
            "messages": messages,
            "temperature": 0.4,
            "max_tokens": 700,
            "extra_body": {"enable_thinking": False},
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = tool_choice
        return self.client.chat.completions.create(**kwargs)

    def _compress_if_needed(self, state: SessionState) -> None:
        """
        如果 recent_messages 超过阈值，把旧消息压缩成 summary。

        采用"压缩 + 失败降级"策略：
            - 先尝试 LLM 摘要
            - 失败时用 fallback_summary（保留旧摘要或截断文本）
        这保证了即使摘要 API 调用失败，会话状态也不会丢失。
        """
        if not should_compress(state.recent_messages, self.SUMMARY_TRIGGER):
            return
        old_msgs, window = split_for_compression(state.recent_messages, self.WINDOW_SIZE)
        if not old_msgs:
            return

        # 尝试 LLM 摘要
        try:
            summary_msgs = build_summary_messages(old_msgs, state.summary, SUMMARY_PROMPT)
            response = self._call_llm(summary_msgs)
            new_summary = response.choices[0].message.content or state.summary
        except Exception:
            new_summary = fallback_summary(state.summary, old_msgs)

        state.summary = new_summary
        state.recent_messages = window

    def _write_log(self, record: Any) -> None:
        d = request_log_to_dict(record)
        with self.log_file.open("a", encoding="utf-8") as f:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")


# ================================================================
# Tool definitions（供 LLM 使用的 schema）
# ================================================================

TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "calculator",
            "description": "执行精确数学计算。凡是涉及数值运算时都必须调用这个工具。",
            "parameters": {
                "type": "object",
                "properties": {
                    "expression": {
                        "type": "string",
                        "description": "合法的 Python 数学表达式，例如 2**10 或 sqrt(2)",
                    }
                },
                "required": ["expression"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_datetime",
            "description": "获取当前本地日期时间。凡是询问现在几点、今天几号时必须调用。",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": [],
            },
        },
    },
]
