"""
Unit 6 — 记忆机制共享层（unit6_shared.py）
==========================================
这个模块只做纯数据处理，完全不调用 LLM API。

设计原则：
- 所有"可以离线验证"的逻辑都在这里
- memory_assistant.py 负责调用 LLM、持久化、运行流程
- 测试直接 import 这个模块，不需要真实 API Key

核心概念：session state 是最小的 memory contract
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

THIS_DIR = Path(__file__).resolve().parent
DATA_DIR = THIS_DIR / "data"
MEMORY_CASES_FILE = DATA_DIR / "memory_cases.json"

# ================================================================
# 数据契约：SessionState
# ================================================================

@dataclass
class SessionState:
    """
    一个会话的完整记忆状态——这是 Unit 6 的核心概念。

    字段说明：
    - session_id     : 会话唯一标识，用于在 sessions.json 里查找
    - summary        : 旧历史的压缩摘要（长期记忆）
    - recent_messages: 最近几轮的原始消息列表（短期记忆）
    - total_turns    : 累计对话轮次（用于调试和统计）
    - last_answer    : 上一轮 AI 回答的快照（便于 inspect）

    理解要点：
    - summary 和 recent_messages 不是二选一，而是分层并存
    - summary 保留"关键结论"，recent_messages 保留"近期细节"
    - 没有 summary 时，AI 完全依赖 recent_messages
    - 有 summary 后，AI 同时看到两层信息
    """
    session_id: str
    summary: str = ""
    recent_messages: list[dict[str, str]] = field(default_factory=list)
    total_turns: int = 0
    last_answer: str = ""


def new_session_state(session_id: str) -> SessionState:
    """创建一个空白的会话状态（标准入口，便于测试）。"""
    return SessionState(session_id=session_id)


def session_state_to_dict(state: SessionState) -> dict[str, Any]:
    """把 SessionState 转成可 JSON 序列化的字典。"""
    return asdict(state)


def session_state_from_dict(data: dict[str, Any]) -> SessionState:
    """从字典恢复 SessionState（持久化读取时使用）。"""
    return SessionState(
        session_id=data["session_id"],
        summary=data.get("summary", ""),
        recent_messages=data.get("recent_messages", []),
        total_turns=data.get("total_turns", 0),
        last_answer=data.get("last_answer", ""),
    )


# ================================================================
# 数据文件加载与校验
# ================================================================

REQUIRED_MEMORY_CASE_KEYS = {"session_id", "config", "turns"}
REQUIRED_CONFIG_KEYS = {"window_size", "summary_trigger"}


def load_memory_cases(file_path: Path = MEMORY_CASES_FILE) -> dict[str, Any]:
    """加载并校验 memory_cases.json。"""
    raw = json.loads(file_path.read_text(encoding="utf-8"))
    validate_memory_cases(raw)
    return raw


def validate_memory_cases(data: dict[str, Any]) -> None:
    """
    校验 memory_cases.json 的结构完整性。

    新手问：为什么要写这个校验？
    因为教学数据文件容易被手动修改，一旦缺了关键字段，
    报错会非常难懂。主动校验可以把"数据结构不对"和
    "逻辑本身有 bug"这两种错误分开。
    """
    missing = REQUIRED_MEMORY_CASE_KEYS - set(data.keys())
    if missing:
        raise ValueError(f"memory_cases.json 缺少必要字段：{missing}")

    config = data.get("config", {})
    missing_cfg = REQUIRED_CONFIG_KEYS - set(config.keys())
    if missing_cfg:
        raise ValueError(f"memory_cases.json config 缺少字段：{missing_cfg}")

    if not isinstance(data.get("turns"), list) or len(data["turns"]) == 0:
        raise ValueError("memory_cases.json turns 必须是非空列表")


# ================================================================
# 上下文构建：build_messages()
# ================================================================

def build_messages(
    state: SessionState,
    user_input: str,
    system_prompt: str,
    window_size: int = 6,
) -> list[dict[str, str]]:
    """
    把"长期记忆 + 短期原文 + 当前输入"拼成发给模型的 messages 列表。

    拼接顺序（从上到下优先级递减）：
    1. system_prompt          — AI 的行为规则（每次都要带）
    2. summary（若有）        — 旧历史的压缩结果，作为第二条 system 消息
    3. recent_messages[-N:]   — 最近 N 条原始消息（保留对话细节）
    4. 当前 user 输入         — 本轮用户问话

    为什么 summary 放 system 层？
    因为 system 消息优先级高于 user/assistant，
    让模型把摘要当作"可信前提"而不是"有待验证的对话历史"。

    为什么要切片 recent_messages[-window_size:]？
    控制 token 预算：只发最近 N 条，不是全部。
    """
    messages: list[dict[str, str]] = [
        {"role": "system", "content": system_prompt}
    ]

    if state.summary:
        messages.append({
            "role": "system",
            "content": f"历史摘要：\n{state.summary}",
        })

    # 只发最近窗口内的原始消息，不是全量
    messages.extend(state.recent_messages[-window_size:])
    messages.append({"role": "user", "content": user_input})
    return messages


# ================================================================
# 压缩判断与分割：should_compress / split_for_compression
# ================================================================

def should_compress(recent_messages: list[dict], trigger_threshold: int) -> bool:
    """
    判断当前 recent_messages 是否需要触发压缩。

    触发条件：recent_messages 的数量 > trigger_threshold

    为什么不是等于而是大于？
    因为每轮追加 2 条（user + assistant），阈值通常设为偶数，
    所以 > 比 >= 更稳定。
    """
    return len(recent_messages) > trigger_threshold


def split_for_compression(
    recent_messages: list[dict],
    window_size: int,
) -> tuple[list[dict], list[dict]]:
    """
    把 recent_messages 切分为"待压缩的旧消息"和"保留窗口内的新消息"。

    返回 (old_messages, window_messages)：
    - old_messages    : 将会被摘要替代的较早历史
    - window_messages : 将会继续保留原文的最近若干条

    例：recent_messages 共 12 条，window_size=6
      old_messages    = recent_messages[:6]   ← 压缩掉
      window_messages = recent_messages[-6:]  ← 保留原文

    理解要点：压缩之后，旧内容不是删除，而是以摘要形式保留在 summary 里。
    """
    if len(recent_messages) <= window_size:
        return [], recent_messages

    old_messages = recent_messages[:-window_size]
    window_messages = recent_messages[-window_size:]
    return old_messages, window_messages


# ================================================================
# 摘要 prompt 构建
# ================================================================

def build_summary_messages(
    existing_summary: str,
    old_messages: list[dict[str, str]],
    summary_prompt: str,
) -> list[dict[str, str]]:
    """
    构建发给"摘要模型"的 messages 列表。

    注意：这里调用的是一个独立的摘要任务，不是普通的对话续写。
    所以 system prompt 必须单独设计，内容是"保留什么、丢弃什么"的规则。

    如果已经有旧摘要，把它也带上——这样新摘要能"接续"旧摘要，
    而不是只看当前要压缩的那批消息。
    """
    messages: list[dict[str, str]] = [
        {"role": "system", "content": summary_prompt}
    ]

    if existing_summary:
        messages.append({
            "role": "system",
            "content": f"旧摘要：\n{existing_summary}",
        })

    # 把待压缩的旧消息原文追加进去
    messages.extend(old_messages)
    return messages


# ================================================================
# 兜底摘要：fallback_summary()
# ================================================================

def fallback_summary(
    existing_summary: str,
    old_messages: list[dict[str, str]],
) -> str:
    """
    当摘要 API 调用失败时的纯文本兜底策略。

    不依赖任何模型，只从旧消息里提取关键片段：
    - 最后 3 条用户消息（目标/需求）
    - 最后 2 条 AI 回复（已完成的决策）

    为什么还需要兜底？
    因为摘要本身也是 API 调用，也可能超时或失败。
    没有兜底，一次摘要失败会导致整个对话历史被硬清空。
    """
    user_texts = [
        m["content"]
        for m in old_messages
        if m.get("role") == "user" and m.get("content")
    ][-3:]
    assistant_texts = [
        m["content"]
        for m in old_messages
        if m.get("role") == "assistant" and m.get("content")
    ][-2:]

    parts: list[str] = []
    if existing_summary:
        parts.append(f"旧摘要：{existing_summary}")
    if user_texts:
        parts.append("最近用户目标：" + " | ".join(user_texts))
    if assistant_texts:
        parts.append("最近已完成：" + " | ".join(assistant_texts))

    return "\n".join(parts) if parts else "暂无有效摘要"


# ================================================================
# 压缩执行：apply_compression()
# ================================================================

def apply_compression(
    state: SessionState,
    new_summary: str,
    window_size: int,
) -> None:
    """
    把压缩结果写回到 SessionState（原地修改）。

    执行两件事：
    1. 用新摘要覆盖 state.summary
    2. recent_messages 只保留最近 window_size 条

    为什么是"原地修改"而不是返回新对象？
    SessionState 在整个 chat 流程中是共享的可变状态，
    用 in-place 更新和调用方共享同一份引用，逻辑更直接。
    """
    state.summary = new_summary
    state.recent_messages = state.recent_messages[-window_size:]


# ================================================================
# 观察与调试：session_stats / inspect_session / build_session_payload
# ================================================================

def session_stats(state: SessionState) -> dict[str, Any]:
    """
    生成教学友好的会话统计快照。

    用于 demo.py 每轮打印状态，让新手能直接观察记忆是怎么变化的。
    """
    return {
        "session_id": state.session_id,
        "total_turns": state.total_turns,
        "has_summary": bool(state.summary),
        "summary_preview": state.summary[:120] if state.summary else "",
        "recent_message_count": len(state.recent_messages),
        "last_answer_preview": state.last_answer[:80] if state.last_answer else "",
    }


def inspect_session(state: SessionState) -> dict[str, Any]:
    """
    生成完整的会话检查视图（用于 snapshot 和排错）。

    包含 summary 全文和 recent_messages 完整列表，
    供新手进行"打开 sessions.json 比对"的调试操作。
    """
    return {
        "session_id": state.session_id,
        "summary": state.summary,
        "recent_messages": state.recent_messages,
        "total_turns": state.total_turns,
        "last_answer": state.last_answer,
    }


def build_session_payload(sessions: dict[str, SessionState]) -> dict[str, Any]:
    """
    把所有会话序列化为可写入 JSON 文件的 payload。

    格式：{"sessions": [{...}, {...}]}

    为什么用列表而不是字典？
    列表在教学场景下更易读，打开 sessions.json 可以直接看到每个会话的完整内容。
    如果用 session_id 为键的字典，嵌套层级更深，调试时比较扰人。
    """
    return {
        "sessions": [session_state_to_dict(s) for s in sessions.values()]
    }


def load_sessions_payload(payload: dict[str, Any]) -> dict[str, SessionState]:
    """从 build_session_payload 的格式恢复 sessions 字典（持久化读取时使用）。"""
    result: dict[str, SessionState] = {}
    for item in payload.get("sessions", []):
        state = session_state_from_dict(item)
        result[state.session_id] = state
    return result