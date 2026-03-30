"""
Phase 1 / Unit 6 — 手写记忆机制与上下文管理
============================================
这个文件是运行时层：负责调用 LLM、管理持久化、驱动对话流程。

所有"可以离线验证的纯逻辑"都在 unit6_shared.py 里。
这里只保留必须连接真实 API 的部分。

运行方式：
  python memory_assistant.py  （交互式对话）
  或者通过 demo.py 观察记忆压缩过程
"""

from __future__ import annotations

import importlib.util
import json
import os
import sys
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from openai import OpenAI

# 把本文件所在目录加入 sys.path，以便 import unit6_shared
_THIS_DIR = Path(__file__).resolve().parent
if str(_THIS_DIR) not in sys.path:
    sys.path.insert(0, str(_THIS_DIR))

from unit6_shared import (
    SessionState,
    apply_compression,
    build_messages,
    build_session_payload,
    build_summary_messages,
    fallback_summary,
    inspect_session,
    load_sessions_payload,
    new_session_state,
    session_stats,
    should_compress,
    split_for_compression,
)

ROOT_DIR = _THIS_DIR.parents[3]
DATA_DIR = _THIS_DIR / "data"
STORE_FILE = DATA_DIR / "sessions.json"
DATA_DIR.mkdir(parents=True, exist_ok=True)

load_dotenv(ROOT_DIR / ".env")

MODEL = os.getenv("DEFAULT_MODEL", "qwen-plus")
BASE_URL = os.getenv("BASE_URL") or "https://dashscope.aliyuncs.com/compatible-mode/v1"

# 这是 AI 在每次对话中都会看到的"行为规则"
SYSTEM_PROMPT = """\
你是一个帮助用户持续完成任务的 AI 助手。
规则：
- 优先保持上下文连续性，不要遗忘用户已经明确说明的目标、约束和偏好。
- 如果你看到"历史摘要"，应把它当作之前长对话的压缩结果。
- 回答保持简洁、直接、可执行。"""

# 这是"摘要模型"的独立 system prompt，不是对话用的
# 为什么要分开？因为摘要是一个独立任务：保留关键决策，丢弃细节
SUMMARY_PROMPT = """\
你负责把一段较长的历史对话压缩成"后续对话仍然有用"的摘要。
请保留：
- 用户目标
- 已确定的约束条件
- 已做出的关键决定
- 尚未完成的事项
不要保留：
- 寒暄
- 重复内容
- 无关细节
输出要求：
- 直接输出摘要正文
- 4 到 8 句
- 不要使用 Markdown 代码块"""

# ================================================================
# SessionStore：负责 sessions.json 的读写
# ================================================================

class SessionStore:
    """
    把所有会话的 SessionState 写进本地 JSON，方便观察记忆是怎么变化的。

    运行完 demo.py 之后，打开 data/sessions.json 就能看到：
    - summary 里保留了什么（压缩结果）
    - recent_messages 里剩下几条（原文窗口）
    - total_turns 走了多少轮
    这个文件是调试记忆系统最直接的"透视窗"。
    """

    def __init__(self, file_path: Path = STORE_FILE) -> None:
        self.file_path = file_path
        self.sessions: dict[str, SessionState] = {}
        self._load()

    def _load(self) -> None:
        if not self.file_path.exists():
            return
        payload = json.loads(self.file_path.read_text(encoding="utf-8"))
        self.sessions = load_sessions_payload(payload)

    def save(self) -> None:
        payload = build_session_payload(self.sessions)
        self.file_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def get(self, session_id: str) -> SessionState:
        if session_id not in self.sessions:
            self.sessions[session_id] = new_session_state(session_id)
        return self.sessions[session_id]

    def delete(self, session_id: str) -> None:
        self.sessions.pop(session_id, None)


# ================================================================
# MemoryAssistant：主入口，唯一需要真实 LLM 的类
# ================================================================

class MemoryAssistant:
    """
    带记忆的对话助手。

    每次 chat() 调用的完整数据流：
      读取 SessionState
        ↓
      build_messages()  ← 拼接：system + 历史摘要 + 近期原文 + 当前输入
        ↓
      调用 LLM（真实 API）
        ↓
      把 user/assistant 两条消息追加到 recent_messages
        ↓
      should_compress() → 如果需要，调用 LLM 生成摘要 → apply_compression()
        ↓
      持久化 → sessions.json
    """

    # 近端窗口：最多保留多少条原始消息
    WINDOW_SIZE = 6
    # 触发摘要的阈值：recent_messages 超过这个数就压缩
    SUMMARY_TRIGGER = 10

    def __init__(self, store_path: Path = STORE_FILE) -> None:
        self.client = OpenAI(
            api_key=os.getenv("DASHSCOPE_API_KEY"),
            base_url=BASE_URL,
        )
        self.store = SessionStore(store_path)

    def chat(self, session_id: str, user_input: str) -> dict[str, Any]:
        """
        发出一条消息，返回回复和当前记忆状态快照。

        返回字典包含：
        - answer             : AI 回复文字
        - has_summary        : 是否已有历史摘要
        - summary_preview    : 摘要预览（前 120 字）
        - recent_message_count: recent_messages 当前条数
        - total_turns        : 累计轮次
        """
        state = self.store.get(session_id)

        # 1. 拼 messages（纯逻辑，unit6_shared）
        request_messages = build_messages(
            state, user_input, SYSTEM_PROMPT, self.WINDOW_SIZE
        )

        # 2. 调用 LLM（需要真实 API）
        response = self.client.chat.completions.create(
            model=MODEL,
            messages=request_messages,
            temperature=0.6,
            max_tokens=700,
            extra_body={"enable_thinking": False},
        )
        answer = response.choices[0].message.content or "(无回复)"

        # 3. 把这轮对话写进 recent_messages
        state.recent_messages.extend([
            {"role": "user",      "content": user_input},
            {"role": "assistant", "content": answer},
        ])
        state.total_turns += 1
        state.last_answer = answer

        # 4. 判断是否需要压缩历史
        if should_compress(state.recent_messages, self.SUMMARY_TRIGGER):
            self._do_compress(state)

        # 5. 持久化
        self.store.save()

        return session_stats(state) | {"answer": answer}

    def reset_session(self, session_id: str) -> None:
        """清空指定会话的所有记忆，重新开始。"""
        self.store.delete(session_id)
        self.store.save()

    def inspect_session(self, session_id: str) -> dict[str, Any]:
        """返回会话的完整检查视图（summary 全文 + recent_messages 全列表）。"""
        return inspect_session(self.store.get(session_id))

    def _do_compress(self, state: SessionState) -> None:
        """
        执行一次历史压缩：调用 LLM 把旧消息压成摘要，然后更新状态。

        这个方法把"调 LLM"和"更新状态"耦合在一起，
        但 split / build_summary_messages / apply_compression 都是纯函数，
        可以在 unit6_shared.py 中独立测试。
        """
        old_messages, _ = split_for_compression(state.recent_messages, self.WINDOW_SIZE)
        if not old_messages:
            return

        # 构建摘要请求（纯逻辑，unit6_shared）
        summary_request = build_summary_messages(
            state.summary, old_messages, SUMMARY_PROMPT
        )

        try:
            response = self.client.chat.completions.create(
                model=MODEL,
                messages=summary_request,
                temperature=0.2,
                max_tokens=350,
                extra_body={"enable_thinking": False},
            )
            new_summary = response.choices[0].message.content or state.summary
        except Exception:
            # API 失败时用纯文本兜底，保证系统不中断
            new_summary = fallback_summary(state.summary, old_messages)

        # 更新状态（纯逻辑，unit6_shared）
        apply_compression(state, new_summary, self.WINDOW_SIZE)


# ================================================================
# 命令行交互入口（直接运行此文件时启动）
# ================================================================

def _interactive() -> None:
    bot = MemoryAssistant()
    session_id = "interactive-session"
    bot.reset_session(session_id)

    print("=" * 55)
    print("  Unit 6 — 记忆对话助手（手写版）")
    print("  输入 'quit' 退出 | 输入 'inspect' 查看记忆状态")
    print("=" * 55)

    while True:
        try:
            user_input = input("\n[你] ").strip()
        except (KeyboardInterrupt, EOFError):
            break

        if not user_input:
            continue
        if user_input.lower() == "quit":
            break
        if user_input.lower() == "inspect":
            snap = bot.inspect_session(session_id)
            print("\n--- 当前记忆状态 ---")
            print("summary:", snap["summary"] or "(暂无)")
            print("recent_messages:", len(snap["recent_messages"]), "条")
            print("total_turns:", snap["total_turns"])
            continue

        result = bot.chat(session_id, user_input)
        print(f"\n[助手] {result['answer']}")
        print(
            f"  [记忆] 共 {result['total_turns']} 轮 | "
            f"has_summary={result['has_summary']} | "
            f"recent={result['recent_message_count']} 条"
        )
        if result["has_summary"]:
            print(f"  [摘要预览] {result['summary_preview']}")


if __name__ == "__main__":
    _interactive()