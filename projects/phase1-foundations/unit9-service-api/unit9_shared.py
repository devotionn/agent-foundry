"""
Unit 9 — 服务化封装共享层（unit9_shared.py）
=============================================
这个模块只做纯数据处理和逻辑封装，完全不依赖网络请求，也不依赖 FastAPI。

五层职责：
    1. SessionState 数据契约    — 会话对象的完整字段定义
    2. 消息构建层               — build_messages() 离线可测试
    3. 压缩与摘要层             — should_compress / split_for_compression / fallback_summary
    4. request log 契约         — 构造 RequestLogRecord
    5. HTTP response 契约       — 构造 ChatResult / SessionViewPayload / HealthPayload

为什么把这些逻辑从 service_assistant.py 里拆出来？
    1. 纯函数可以直接 import 并测试，无需网络请求，无需 API key，无需 FastAPI
    2. service_assistant.py 只需关心"与 LLM / 文件系统的交互"，职责更单一
    3. 测试可以直接验证消息拼接逻辑、压缩触发边界，而不需要 mock 整个 OpenAI client
    4. 每一类数据的字段契约在这里有明确定义，便于理解和扩展

三组核心概念：
    SessionState  = 服务运行时的"单个用户的会话记忆状态"，持久化在 sessions.json
    ChatResult    = 一次 /chat 调用的完整响应契约，服务 HTTP response
    RequestLog    = 一次请求的完整记录，服务 observability / 复盘
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

THIS_DIR = Path(__file__).resolve().parent
DATA_DIR = THIS_DIR / "data"
API_CASES_FILE = DATA_DIR / "api_cases.json"
SESSIONS_FILE = DATA_DIR / "sessions.json"

REQUIRED_API_CASES_KEYS: frozenset[str] = frozenset({"cases"})
REQUIRED_SESSION_FIELDS: frozenset[str] = frozenset({
    "session_id", "summary", "recent_messages", "total_turns", "updated_at",
})
REQUIRED_LOG_FIELDS: frozenset[str] = frozenset({
    "timestamp", "trace_id", "session_id", "user_input", "answer", "used_tools",
})

# ================================================================
# 工具函数（可离线使用）
# ================================================================

def calculator(expression: str) -> str:
    """
    执行精确数学计算。凡是涉及数值运算时都必须调用这个工具。

    为什么用 eval + safe_ns 而不是直接 eval？
        直接 eval(expression) 会允许执行任意 Python 代码，存在安全风险。
        通过只暴露 math 模块中的安全函数和几个内置函数，
        把 eval 的能力限制在数学计算范围内。
    """
    safe_ns = {
        key: value
        for key, value in math.__dict__.items()
        if not key.startswith("_")
    }
    safe_ns.update({"abs": abs, "round": round, "min": min, "max": max})
    try:
        result = eval(expression, {"__builtins__": {}}, safe_ns)  # noqa: S307
        return str(result)
    except Exception as error:
        return f"calculator 执行失败：{type(error).__name__}: {error}"


def get_datetime() -> str:
    """获取当前本地日期时间，格式 YYYY-MM-DD HH:MM:SS。"""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


TOOL_MAP: dict[str, Any] = {
    "calculator": calculator,
    "get_datetime": get_datetime,
}

# ================================================================
# 数据契约：SessionState
# ================================================================

@dataclass
class SessionState:
    """
    单个用户会话的完整运行时状态。

    字段设计原因：
        session_id       — 会话的唯一主键，由调用方传入（业务侧维护，不是随机生成）
        summary          — 旧对话的压缩摘要，减少 context 长度
        recent_messages  — 最近 N 条消息（滑动窗口），有压缩就清空旧的
        total_turns      — 累计对话轮次，即便压缩历史后也不归零
        updated_at       — 最后更新时间，用于 sessions.json 版本追踪

    为什么 session_id 由调用方传入而不是服务端自动生成？
        服务端生成 id 会让客户端在每次新对话前都要先"创建 session"，
        增加一次 round-trip。由客户端传入 session_id（可以是用户 id、
        设备 id、业务订单 id 等），服务第一次收到就自动创建，之后继续。
        这是"会话状态主键"的标准设计，也是 LangGraph 中 thread_id 的思路。
    """
    session_id: str
    summary: str = ""
    recent_messages: list[dict[str, Any]] = field(default_factory=list)
    total_turns: int = 0
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())


def session_state_to_dict(state: SessionState) -> dict[str, Any]:
    """把 SessionState 转成可 JSON 序列化的字典。"""
    return asdict(state)


def session_state_from_dict(data: dict[str, Any]) -> SessionState:
    """从字典还原 SessionState（从 sessions.json 加载时使用）。"""
    return SessionState(
        session_id=str(data["session_id"]),
        summary=str(data.get("summary", "")),
        recent_messages=list(data.get("recent_messages", [])),
        total_turns=int(data.get("total_turns", 0)),
        updated_at=str(data.get("updated_at", datetime.now().isoformat())),
    )


# ================================================================
# Sessions 文件加载与持久化
# ================================================================

def load_sessions(file_path: Path = SESSIONS_FILE) -> dict[str, SessionState]:
    """
    从 sessions.json 加载所有会话状态。

    返回 dict[session_id → SessionState]。
    如果文件不存在，返回空字典。

    为什么不直接操作原始 dict？
        SessionState 是状态契约，字段固定。把每个 session 都转成
        SessionState 对象，调用方就不再需要猜"这个 dict 里有哪些字段"。
    """
    if not file_path.exists():
        return {}
    raw = json.loads(file_path.read_text(encoding="utf-8"))
    return {
        item["session_id"]: session_state_from_dict(item)
        for item in raw.get("sessions", [])
    }


def save_sessions(sessions: dict[str, SessionState], file_path: Path = SESSIONS_FILE) -> None:
    """
    把当前所有会话状态持久化到 sessions.json。

    schema：{"sessions": [SessionState dict, ...]}
    why list：JSON 里用列表保留顺序，便于人工检查。
    """
    payload = {"sessions": [session_state_to_dict(s) for s in sessions.values()]}
    file_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def sessions_roundtrip_check(sessions: dict[str, SessionState]) -> dict[str, SessionState]:
    """
    验证 sessions 可以通过 save/load 往返而不丢失数据。
    主要用于测试。
    """
    import tempfile
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tmp:
        tmp_path = Path(tmp.name)
    try:
        save_sessions(sessions, tmp_path)
        return load_sessions(tmp_path)
    finally:
        tmp_path.unlink(missing_ok=True)


# ================================================================
# 数据文件：api_cases.json
# ================================================================

def load_api_cases(file_path: Path = API_CASES_FILE) -> dict[str, Any]:
    """加载并校验 api_cases.json。"""
    raw = json.loads(file_path.read_text(encoding="utf-8"))
    validate_api_cases(raw)
    return raw


def validate_api_cases(data: dict[str, Any]) -> None:
    """
    校验 api_cases.json 的结构完整性。

    为什么要校验？
        api_cases.json 是 smoke test 和 HTTP contract 的数据源，
        缺少字段会导致运行时报 KeyError，难以定位。
        主动校验把"数据格式错误"和"逻辑 bug"清楚隔离。
    """
    missing = REQUIRED_API_CASES_KEYS - set(data.keys())
    if missing:
        raise ValueError(f"api_cases.json 缺少必要字段：{missing}")
    if not isinstance(data.get("cases"), list) or len(data["cases"]) == 0:
        raise ValueError("api_cases.json cases 必须是非空列表")
    for i, case in enumerate(data["cases"]):
        if "method" not in case or "path" not in case:
            raise ValueError(f"api_cases.json cases[{i}] 缺少 method 或 path 字段")


# ================================================================
# 消息构建层
# ================================================================

def build_messages(
    state: SessionState,
    user_input: str,
    system_prompt: str,
    window_size: int = 6,
) -> list[dict[str, Any]]:
    """
    构建发给模型的 messages 列表。

    结构：
        [system_prompt]
        [summary_system_message]  ← 仅当 state.summary 非空时加入
        [最近 window_size 条消息]
        [user_input]

    为什么 summary 也用 system role 消息而不是 user 消息？
        summary 是"背景上下文"，不是"用户说的话"。
        系统消息（role: system）告诉模型"这是你的背景知识"，
        而不是"这是用户刚说的"——两者在模型注意力分配上有差异。

    为什么有滑动窗口（window_size）？
        模型的 context window 有限，全量历史会消耗大量 token，
        而且旧对话对当前问题的影响通常很小。
        滑动窗口保留最近 N 条，配合 summary 保留重要旧信息，
        是 Phase 1 对 context 管理的最小可用方案。
    """
    messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
    if state.summary:
        messages.append({
            "role": "system",
            "content": f"历史摘要：\n{state.summary}",
        })
    messages.extend(state.recent_messages[-window_size:])
    messages.append({"role": "user", "content": user_input})
    return messages


# ================================================================
# 压缩与摘要层
# ================================================================

def should_compress(recent_messages: list[Any], trigger: int) -> bool:
    """
    判断是否需要压缩历史消息。

    trigger = SUMMARY_TRIGGER_MESSAGES = 10
    只有当消息数 > trigger 时才压缩，而不是 >=。
    原因：等于 trigger 时还不需要压缩——
    trigger 是"上限"，超过才触发，给一定缓冲。
    """
    return len(recent_messages) > trigger


def split_for_compression(
    recent_messages: list[Any],
    window_size: int = 6,
) -> tuple[list[Any], list[Any]]:
    """
    把 recent_messages 切分为"待压缩旧消息"和"保留窗口消息"。

    Returns: (old_messages_to_summarize, window_to_keep)

    为什么这样切？
        - 保留最后 window_size 条作为 recent_messages 继续用
        - 其余更早的消息准备压缩成 summary
        - 如果 recent_messages 不足 window_size，返回 ([], all)

    这个函数独立出来，是为了让"切割逻辑"可以单独测试：
    不需要 LLM client，不需要网络，直接在测试里验证边界条件。
    """
    if len(recent_messages) <= window_size:
        return [], list(recent_messages)
    split_point = len(recent_messages) - window_size
    return list(recent_messages[:split_point]), list(recent_messages[split_point:])


def build_summary_messages(
    old_messages: list[dict[str, Any]],
    previous_summary: str,
    summary_prompt: str,
) -> list[dict[str, Any]]:
    """
    构建发给模型的摘要请求 messages。

    结构：
        [summary_prompt]
        [旧摘要 system 消息]  ← 仅当 previous_summary 非空时加入
        [old_messages]

    为什么要带上 previous_summary？
        摘要不是每次从头生成，而是"增量压缩"——
        把旧摘要和新的旧消息一起，生成包含所有历史的新摘要。
        这避免了频繁发大量消息给模型的问题。
    """
    messages: list[dict[str, Any]] = [{"role": "system", "content": summary_prompt}]
    if previous_summary:
        messages.append({
            "role": "system",
            "content": f"旧摘要：\n{previous_summary}",
        })
    messages.extend(old_messages)
    return messages


def fallback_summary(
    previous_summary: str,
    old_messages: list[dict[str, Any]],
) -> str:
    """
    当 LLM 摘要调用失败时的降级处理。

    降级策略：
        如果有旧摘要 → 保留旧摘要
        如果没有旧摘要 → 用消息的前几条内容拼一个简单摘要
        如果消息也是空的 → 返回 "(历史摘要生成失败，内容已暂存)"

    为什么不直接返回空字符串？
        空字符串会导致模型丢失所有上下文，用户体验急剧下降。
        即使是很粗糙的降级摘要，也比完全无上下文要好。
    """
    if previous_summary:
        return previous_summary
    if old_messages:
        snippets = []
        for msg in old_messages[:4]:  # 最多用前 4 条
            role = msg.get("role", "?")
            content = str(msg.get("content", ""))[:40]
            snippets.append(f"[{role}] {content}")
        return "历史记录（摘要生成失败，使用截断记录）：\n" + "\n".join(snippets)
    return "(历史摘要生成失败，内容已暂存)"


# ================================================================
# Request Log 契约
# ================================================================

@dataclass
class RequestLogRecord:
    """
    单次 /chat 请求的完整日志记录。

    字段设计原因：
        timestamp    — 时间戳，用于时序分析
        trace_id     — 本次请求的唯一 id，用于关联 trace（对应 Unit 8 的 request_id）
        session_id   — 哪个会话发起的请求
        user_input   — 用户输入原文（用于 debug 和回归）
        answer       — 模型最终回答（用于 debug 和评测）
        used_tools   — 这次请求用到的工具名列表（质量指标）
        latency_ms   — 端到端延迟（性能指标）

    为什么 trace_id 和 session_id 都要记录？
        session_id 告诉你"哪个用户"；
        trace_id 告诉你"这一次具体请求"。
        一个 session 有多次请求，只有 trace_id 才能把同一次请求的
        所有日志串起来（如果有分布式追踪的话）。
    """
    timestamp: str
    trace_id: str
    session_id: str
    user_input: str
    answer: str
    used_tools: list[str] = field(default_factory=list)
    latency_ms: float = 0.0


def build_request_log(
    trace_id: str,
    session_id: str,
    user_input: str,
    answer: str,
    used_tools: list[str],
    latency_ms: float = 0.0,
) -> RequestLogRecord:
    """构造 RequestLogRecord（timestamp 自动填入当前时间）。"""
    return RequestLogRecord(
        timestamp=datetime.now().isoformat(),
        trace_id=trace_id,
        session_id=session_id,
        user_input=user_input,
        answer=answer,
        used_tools=list(used_tools),
        latency_ms=round(latency_ms, 2),
    )


def request_log_to_dict(record: RequestLogRecord) -> dict[str, Any]:
    """把 RequestLogRecord 序列化为字典（写入 JSONL 时使用）。"""
    return asdict(record)


# ================================================================
# HTTP Response 契约构造
# ================================================================

def build_health_payload(model: str, version: str = "1.0.0") -> dict[str, Any]:
    """
    构造 GET /health 的 response payload。

    包含：status / model / version / timestamp
    为什么要包含 model？
        /health 是服务的"自检报告"，model 字段让调用方知道
        服务背后使用的是哪个模型版本，便于多模型对比场景。
    """
    return {
        "status": "ok",
        "model": model,
        "version": version,
        "timestamp": datetime.now().isoformat(),
    }


def build_chat_result(
    session_id: str,
    answer: str,
    used_tools: list[str],
    trace_id: str,
    has_summary: bool,
    recent_message_count: int,
) -> dict[str, Any]:
    """
    构造 POST /chat 成功时的 response payload。

    所有字段都是稳定契约的一部分——调用方可以依赖它们：
        session_id           — 确认请求属于哪个会话（供客户端核对）
        answer               — 模型的回答
        used_tools           — 这次调用了哪些工具（used_tools=[] 说明是纯文本回答）
        trace_id             — 本次请求的追踪 id（用于与 request log 对齐）
        has_summary          — 会话是否已有历史摘要（影响 context 理解）
        recent_message_count — 当前窗口保留了多少条消息（调试用）
    """
    return {
        "session_id": session_id,
        "answer": answer,
        "used_tools": list(used_tools),
        "trace_id": trace_id,
        "has_summary": has_summary,
        "recent_message_count": recent_message_count,
    }


def build_session_view(state: SessionState) -> dict[str, Any]:
    """
    构造 GET /sessions/{id} 的 response payload。

    返回 SessionState 的完整字段视图（供调试和 admin 查看）。
    """
    d = session_state_to_dict(state)
    d["message_count"] = len(state.recent_messages)
    return d


# ================================================================
# 渲染教学友好的 session snapshot（用于 demo 和调试）
# ================================================================

def render_session_snapshot(state: SessionState) -> list[str]:
    """
    把 SessionState 渲染成可读的调试快照。

    返回 list[str]（调用方可选择 print 或 join）。
    """
    lines: list[str] = []
    lines.append(f"session_id:    {state.session_id}")
    lines.append(f"total_turns:   {state.total_turns}")
    lines.append(f"updated_at:    {state.updated_at}")
    lines.append(f"has_summary:   {bool(state.summary)}")
    if state.summary:
        lines.append(f"summary:       {state.summary[:60]}...")
    lines.append(f"recent_messages: {len(state.recent_messages)} 条")
    for i, msg in enumerate(state.recent_messages[-4:]):
        role = msg.get("role", "?")
        content = str(msg.get("content", ""))[:50]
        lines.append(f"  [{i}] [{role}] {content}")
    return lines


# ================================================================
# 工具调用执行
# ================================================================

def execute_tool(name: str, args: dict[str, Any]) -> str:
    """
    按名称分发工具调用。

    为什么把这个函数放在 unit9_shared 而不是 service_assistant？
        工具函数（calculator / get_datetime）都是纯函数，
        把分发逻辑也放在 shared 层，就可以在测试里直接验证工具行为，
        无需依赖整个 service 对象。

    返回字符串（tool result）而不是抛异常的原因：
        工具调用失败时，把错误信息作为 tool result 返回给模型，
        让模型决定如何处理（通常模型会生成对应的错误说明给用户）。
        这样避免了"工具失败立即中断整个请求"的问题。
    """
    fn = TOOL_MAP.get(name)
    if fn is None:
        return f"未知工具：{name}"
    try:
        return str(fn(**args))
    except Exception as error:
        return f"{name} 执行失败：{type(error).__name__}: {error}"


# ================================================================
# Session stats（用于 demo 和调试）
# ================================================================

def session_stats(state: SessionState) -> dict[str, Any]:
    """
    快速统计 session 的关键指标，供 demo 和调试使用。
    """
    return {
        "session_id": state.session_id,
        "total_turns": state.total_turns,
        "has_summary": bool(state.summary),
        "recent_message_count": len(state.recent_messages),
        "updated_at": state.updated_at,
    }
