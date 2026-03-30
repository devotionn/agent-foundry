"""
Phase 2 / Unit 11 — 共享纯逻辑层（unit11_shared.py）
=====================================================

这个模块是 Unit 11 三条教学轨道的共同基础。

三条教学轨道：
    概念轨（Track 1）：  state_graph_lab.py       — 纯 Python，无 LangGraph
    离线框架轨（Track 2）：langgraph_runtime_demo.py — 真实 StateGraph，无 API Key
    真实 Agent 轨（Track 3）：react_agent_real.py   — 真实 create_react_agent，需要 API Key

设计原则：
    import-safe：模块级代码无副作用，无网络请求，无 sys.exit
    testable：所有函数均可在无 LangGraph、无 API Key 的环境下单独测试
    teaching-friendly：数据结构和函数名直接对应 LangGraph 的核心概念

重要说明：
    "Node 返回 delta" 这一条是贯穿本模块的核心心智模型。
    本模块里的 reduce_state() 和 append_messages() 就是 LangGraph
    Reducer 机制的手写等价物，用于在没有 LangGraph 的环境中演示 Reducer 行为。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# ================================================================
# 模块级路径常量（no side effects）
# ================================================================
_UNIT11_DIR = Path(__file__).resolve().parent
DATA_DIR = _UNIT11_DIR / "data"

GRAPH_CASES_FILE = DATA_DIR / "graph_cases.json"
THREAD_CASES_FILE = DATA_DIR / "thread_cases.json"
RUNTIME_CASES_FILE = DATA_DIR / "runtime_cases.json"
REDUCER_CASES_FILE = DATA_DIR / "reducer_cases.json"

# ================================================================
# §1 常量与契约 Keys
# ================================================================

#: graph_cases.json 每条记录必须有的字段
REQUIRED_GRAPH_CASE_KEYS: frozenset[str] = frozenset({"question", "expected_route"})

#: thread_cases.json 每条记录必须有的字段
REQUIRED_THREAD_CASE_KEYS: frozenset[str] = frozenset({"question", "expected_tool", "messages"})

#: runtime_cases.json 每条记录必须有的字段
REQUIRED_RUNTIME_CASE_KEYS: frozenset[str] = frozenset({"case_id", "question"})

#: reducer_cases.json 每条记录必须有的字段
REQUIRED_REDUCER_CASE_KEYS: frozenset[str] = frozenset(
    {"case_id", "initial_state", "delta", "expected_messages_count"}
)

#: 合法的路由名称
VALID_ROUTES: frozenset[str] = frozenset({"tool", "direct", "clarify"})

#: 合法的工具名称
VALID_TOOL_NAMES: frozenset[str] = frozenset(
    {"get_weather", "get_datetime", "calculator", "explain_concept", "no_tool"}
)

#: LangGraph 四个核心节点名称（用于教学展示）
LCEL_STAGE_NAMES: tuple[str, ...] = (
    "router",
    "tool_node",
    "agent_node",
    "direct_answer_node",
    "clarify_node",
)

#: 主题提取词典：关键词 → 主题名称（决定 summarize_thread 能提取哪些主题）
TOPIC_KEYWORDS: dict[str, str] = {
    "LangGraph": "LangGraph",
    "langgraph": "LangGraph",
    "StateGraph": "LangGraph",
    "RAG": "RAG",
    "检索": "RAG",
    "向量": "VectorDB",
    "VectorDB": "VectorDB",
    "LangChain": "LangChain",
    "LCEL": "LangChain",
    "MemorySaver": "Memory",
    "checkpointer": "Memory",
    "thread_id": "Memory",
    "Agent": "Agent",
    "Reducer": "Reducer",
    "State": "State",
}


# ================================================================
# §2 数据加载与校验
# ================================================================

def load_graph_cases(path: Path | None = None) -> list[dict[str, Any]]:
    """
    加载 graph_cases.json — 路由判断测试案例。

    每个 case 包含：question（输入），expected_route（预期路由）
    可选字段：expected_path（预期执行路径），teaching_note（教学说明）

    对比 Phase 1：Unit 1 手动维护 prompt → response 的测试对，
    这里维护 question → route → path 的行为契约。
    """
    file_path = path or GRAPH_CASES_FILE
    raw = json.loads(Path(file_path).read_text(encoding="utf-8"))
    if not isinstance(raw, list) or len(raw) == 0:
        raise ValueError("graph_cases.json 必须是非空列表")
    validate_graph_cases(raw)
    return raw


def validate_graph_cases(data: list[dict[str, Any]]) -> None:
    """校验 graph_cases 数据契约。"""
    if not data:
        raise ValueError("graph_cases 不能为空列表")
    for i, case in enumerate(data):
        missing = REQUIRED_GRAPH_CASE_KEYS - set(case.keys())
        if missing:
            raise ValueError(f"graph_cases[{i}] 缺少字段：{sorted(missing)}")
        if case["expected_route"] not in VALID_ROUTES:
            raise ValueError(
                f"graph_cases[{i}] expected_route={case['expected_route']!r} "
                f"不在合法值 {sorted(VALID_ROUTES)} 中"
            )


def load_thread_cases(path: Path | None = None) -> list[dict[str, Any]]:
    """
    加载 thread_cases.json — 工具路由与线程摘要测试案例。

    每个 case 包含：question, expected_tool, messages
    可选字段：expected_topics, keep_last, expected_recent_count, teaching_note
    """
    file_path = path or THREAD_CASES_FILE
    raw = json.loads(Path(file_path).read_text(encoding="utf-8"))
    if not isinstance(raw, list) or len(raw) == 0:
        raise ValueError("thread_cases.json 必须是非空列表")
    validate_thread_cases(raw)
    return raw


def validate_thread_cases(data: list[dict[str, Any]]) -> None:
    """校验 thread_cases 数据契约。"""
    if not data:
        raise ValueError("thread_cases 不能为空列表")
    for i, case in enumerate(data):
        missing = REQUIRED_THREAD_CASE_KEYS - set(case.keys())
        if missing:
            raise ValueError(f"thread_cases[{i}] 缺少字段：{sorted(missing)}")
        if case["expected_tool"] not in VALID_TOOL_NAMES:
            raise ValueError(
                f"thread_cases[{i}] expected_tool={case['expected_tool']!r} "
                f"不在合法值 {sorted(VALID_TOOL_NAMES)} 中"
            )
        if not isinstance(case["messages"], list):
            raise ValueError(f"thread_cases[{i}] messages 必须是列表")


def load_runtime_cases(path: Path | None = None) -> list[dict[str, Any]]:
    """加载 runtime_cases.json — 离线框架 demo 的输入案例。"""
    file_path = path or RUNTIME_CASES_FILE
    raw = json.loads(Path(file_path).read_text(encoding="utf-8"))
    if not isinstance(raw, list) or len(raw) == 0:
        raise ValueError("runtime_cases.json 必须是非空列表")
    for i, case in enumerate(raw):
        missing = REQUIRED_RUNTIME_CASE_KEYS - set(case.keys())
        if missing:
            raise ValueError(f"runtime_cases[{i}] 缺少字段：{sorted(missing)}")
    return raw


def load_reducer_cases(path: Path | None = None) -> list[dict[str, Any]]:
    """
    加载 reducer_cases.json — Reducer 行为测试案例。

    每个 case 演示一次 reduce_state() 调用：
      initial_state + delta → expected_messages_count
    """
    file_path = path or REDUCER_CASES_FILE
    raw = json.loads(Path(file_path).read_text(encoding="utf-8"))
    if not isinstance(raw, list) or len(raw) == 0:
        raise ValueError("reducer_cases.json 必须是非空列表")
    for i, case in enumerate(raw):
        missing = REQUIRED_REDUCER_CASE_KEYS - set(case.keys())
        if missing:
            raise ValueError(f"reducer_cases[{i}] 缺少字段：{sorted(missing)}")
    return raw


# ================================================================
# §3 State / Node delta / Reducer — 核心教学对象
# ================================================================

@dataclass
class NodeDelta:
    """
    Node 返回的变化量（delta）。

    教学核心：LangGraph 的 Node 只返回它"改了什么"，不返回完整 state。
    这个 dataclass 用于手写版的概念演示，对应真实 LangGraph 中 Node 函数的返回值。

    示例（真实 LangGraph）：
        def tool_node(state: AgentState) -> dict:
            return {
                "messages": [ToolMessage(content=result, ...)],  # 只追加新消息
                "tool_name": "calculator",                        # 覆盖这个字段
            }
            # 注意：不需要返回 state 里的其他字段

    示例（手写等价物，本文件）：
        delta = NodeDelta(
            node_name="tool_node",
            messages=["工具 calculator 返回：96"],
            overrides={"tool_name": "calculator"},
        )
    """

    node_name: str
    messages: list[str] = field(default_factory=list)
    overrides: dict[str, Any] = field(default_factory=dict)


@dataclass
class ReducerTrace:
    """
    一次 reduce_state() 调用的完整轨迹，用于教学展示。

    track_steps 里每步记录：
        step（步骤编号），node_name（哪个节点），
        messages_before（合并前消息数），messages_after（合并后消息数），
        new_message_count（本步新增消息数），overridden_keys（被覆盖的字段）
    """

    initial_messages_count: int
    steps: list[dict[str, Any]] = field(default_factory=list)
    final_state: dict[str, Any] = field(default_factory=dict)


def append_messages(history: list[str], new_messages: list[str]) -> list[str]:
    """
    把新消息追加到历史消息后面，返回新列表（不修改原列表）。

    这是 LangGraph `operator.add` Reducer 的手写等价物。

    为什么 messages 用追加而不是覆盖？
        如果用覆盖（last-write-wins），每个 Node 只能看到自己写的最后一条消息，
        它不知道之前发生了什么。追加让每个节点都能读到完整的对话历史。

    LangGraph 等价：
        class AgentState(TypedDict):
            messages: Annotated[list[AnyMessage], add_messages]
        # 或者：
            messages: Annotated[list[str], operator.add]
    """
    return [*history, *new_messages]


def reduce_state(
    state: dict[str, Any],
    delta: dict[str, Any],
) -> dict[str, Any]:
    """
    把 Node 返回的 delta 合并进旧 state，返回新 state。

    这是 LangGraph Reducer 机制的手写等价物。

    合并策略：
        messages 字段 → 追加（append_messages）
        其他字段     → 覆盖（last-write-wins）

    为什么要有这个分层策略？
        messages 是对话历史，必须追加——用覆盖的话每轮只剩最新一条的消息。
        route / tool_name / answer 等字段是当前状态，用最新值覆盖即可。

    Node 为什么只返回 delta 而不返回完整 state？
        1. 解耦：每个节点只需关心自己改了什么，不需要知道其他字段
        2. 并发安全：未来加并行节点时，每个节点的 delta 可以独立合并
        3. 可追溯：完整的操作历史保留在 messages 里

    真实 LangGraph 对等：
        @dataclass 里的 Annotated[list, operator.add] 自动实现 messages 追加。
        其他字段默认是覆盖策略。
    """
    reduced = dict(state)
    if "messages" in delta:
        reduced["messages"] = append_messages(
            list(state.get("messages", [])),
            list(delta["messages"]),
        )
    for key, value in delta.items():
        if key == "messages":
            continue
        reduced[key] = value
    return reduced


def build_reducer_trace(
    initial_state: dict[str, Any],
    deltas: list[NodeDelta],
) -> ReducerTrace:
    """
    把一系列 Node delta 逐步应用到初始 state，记录每步的合并轨迹。

    用途：教学演示"Node 一步步改变 state"的过程。
    每步记录：messages_before, messages_after, new_message_count, overridden_keys

    示例：
        initial = {"messages": ["用户：帮我计算"], "route": "tool"}
        deltas = [
            NodeDelta("tool_node", messages=["工具结果：96"], overrides={"tool_name": "calc"}),
            NodeDelta("agent_node", messages=["Agent 回答：96"], overrides={"route": "done"}),
        ]
        trace = build_reducer_trace(initial, deltas)
        # trace.steps 记录每个节点的 before/after
    """
    trace = ReducerTrace(
        initial_messages_count=len(list(initial_state.get("messages", []))),
    )
    current = dict(initial_state)
    for step_idx, node_delta in enumerate(deltas):
        messages_before = len(list(current.get("messages", [])))
        delta_dict: dict[str, Any] = {}
        if node_delta.messages:
            delta_dict["messages"] = node_delta.messages
        delta_dict.update(node_delta.overrides)
        current = reduce_state(current, delta_dict)
        messages_after = len(list(current.get("messages", [])))
        trace.steps.append(
            {
                "step": step_idx + 1,
                "node_name": node_delta.node_name,
                "messages_before": messages_before,
                "messages_after": messages_after,
                "new_message_count": messages_after - messages_before,
                "overridden_keys": sorted(node_delta.overrides.keys()),
            }
        )
    trace.final_state = current
    return trace


def render_reducer_trace(trace: ReducerTrace) -> list[str]:
    """把 ReducerTrace 渲染成可读的教学输出行。"""
    lines: list[str] = []
    lines.append(f"初始消息数：{trace.initial_messages_count}")
    for step in trace.steps:
        lines.append(
            f"  Step {step['step']} [{step['node_name']}]  "
            f"消息：{step['messages_before']} → {step['messages_after']}（+{step['new_message_count']}）"
        )
        if step["overridden_keys"]:
            lines.append(f"    覆盖字段：{', '.join(step['overridden_keys'])}")
    lines.append(f"最终消息数：{len(list(trace.final_state.get('messages', [])))}")
    return lines


# ================================================================
# §4 State 快照（教学展示用）
# ================================================================

@dataclass
class StateSnapshot:
    """
    某个节点执行完后的 state 快照。

    用于教学展示"图执行过程中 state 是怎么变化的"。
    对应真实 LangGraph 的 graph.stream() 输出中的每一个 state update。
    """

    step: int
    node_name: str
    messages_count: int
    field_names: list[str]
    last_message: str = ""


def build_state_snapshot(
    step: int,
    node_name: str,
    state: dict[str, Any],
) -> StateSnapshot:
    """
    从当前 state 构建 StateSnapshot。

    教学关键点：
        这对应 LangGraph graph.stream() 的每一个 state update event。
        graph.stream() 不是 token 级流式输出（那是 model.stream()），
        而是"图执行时每经过一个节点就推送一次 state 变化"。
    """
    messages = list(state.get("messages", []))
    return StateSnapshot(
        step=step,
        node_name=node_name,
        messages_count=len(messages),
        field_names=sorted(state.keys()),
        last_message=str(messages[-1]) if messages else "",
    )


def render_state_snapshot(snapshot: StateSnapshot) -> list[str]:
    """把 StateSnapshot 渲染成可读输出。"""
    lines = [
        f"[Step {snapshot.step}] 节点：{snapshot.node_name}",
        f"  State 字段：{', '.join(snapshot.field_names)}",
        f"  当前消息数：{snapshot.messages_count}",
    ]
    if snapshot.last_message:
        lines.append(f"  最新消息：{snapshot.last_message[:80]}")
    return lines


# ================================================================
# §5 路由（Routing）
# ================================================================

def classify_route(question: str) -> str:
    """
    把输入问题分类到三条路由：tool / direct / clarify。

    这是 LangGraph RouteFunction（条件边函数）的手写等价物。

    路由策略：
        - 问题为空或极短 → clarify（需要澄清）
        - 包含工具触发词（计算/天气/时间/日期/查询等）→ tool（需要工具）
        - 其余情况 → direct（直接回答）

    在真实 LangGraph 中，这个函数的返回值就是条件边的 key，
    LangGraph 根据这个 key 决定下一步走哪个节点。

    等价 LangGraph 代码：
        def route_decision(state: GraphState) -> str:
            return classify_route(state["question"])

        builder.add_conditional_edges(
            "router",
            route_decision,
            {"tool": "tool_node", "direct": "answer_node", "clarify": "clarify_node"},
        )
    """
    q = question.strip().lower()
    if not q or len(q) < 4:
        return "clarify"
    tool_keywords = [
        "天气", "weather",
        "计算", "算一下", "+", "-", "*", "/", "math",
        "时间", "几点", "日期", "date", "time",
        "查", "查询", "查找", "搜索", "search",
        "tool",
    ]
    if any(keyword in q for keyword in tool_keywords):
        return "tool"
    return "direct"


def simulate_graph_path(question: str) -> list[str]:
    """
    模拟给定问题通过状态图的执行路径。

    返回节点名称列表，对应以下路由：
        tool    → [router, tool_node, agent_node, end]
        clarify → [router, clarify_node, end]
        direct  → [router, answer_node, end]

    这个函数的设计对应 LangGraph 的图执行顺序。
    在真实 LangGraph 中，可以通过 graph.stream() 观察到同样的节点序列。
    """
    route = classify_route(question)
    if route == "tool":
        return ["router", "tool_node", "agent_node", "end"]
    if route == "clarify":
        return ["router", "clarify_node", "end"]
    return ["router", "answer_node", "end"]


def build_route_explanation(
    question: str,
    expected_route: str | None = None,
) -> dict[str, Any]:
    """
    构建路由判断的教学说明字典。

    返回：
        question       — 输入问题
        actual_route   — 实际路由结果
        path           — 执行路径列表
        match          — 是否与预期一致（若 expected_route 为 None 则跳过）
        why            — 简单解释为什么走这条路
    """
    actual_route = classify_route(question)
    path = simulate_graph_path(question)
    why_map = {
        "tool": "问题中包含工具触发词（计算/天气/时间/查询等）",
        "direct": "问题完整，不需要工具，可以直接回答",
        "clarify": "问题为空或过短，需要引导用户补充",
    }
    result: dict[str, Any] = {
        "question": question,
        "actual_route": actual_route,
        "path": path,
        "why": why_map.get(actual_route, ""),
    }
    if expected_route is not None:
        result["expected_route"] = expected_route
        result["match"] = actual_route == expected_route
    return result


# ================================================================
# §6 工具选择（Tool Selection）
# ================================================================

def select_tool(question: str) -> str:
    """
    从问题中选择需要调用的工具名称。

    返回以下之一：
        get_weather   — 天气相关问题
        get_datetime  — 时间/日期相关问题
        calculator    — 数学计算问题
        explain_concept — 解释具体技术概念（LangGraph/LangChain 等）
        no_tool       — 不需要工具

    教学关键点：
        这是 LangGraph ToolNode / tools_condition 的手写等价物。
        ToolNode 本质上也是"分析模型输出里的 tool_calls → 调用对应工具 → 返回 delta"。
        唯一的区别：这里基于关键词，真实 LangGraph 基于 LLM 的 tool_calls 决策。
    """
    q = question.lower()
    if any(keyword in q for keyword in ["天气", "weather"]):
        return "get_weather"
    if any(keyword in q for keyword in ["时间", "日期", "几点", "date", "time"]):
        return "get_datetime"
    if any(keyword in q for keyword in ["计算", "算", "+", "-", "*", "/"]):
        return "calculator"
    if any(keyword in q for keyword in ["解释", "什么是", "langgraph", "langchain", "lcel", "rag"]):
        return "explain_concept"
    return "no_tool"


def build_tool_selection_trace(question: str) -> dict[str, Any]:
    """构建工具选择的教学说明字典。"""
    tool = select_tool(question)
    tool_explanation = {
        "get_weather": "天气查询工具：问题中包含天气/weather 关键词",
        "get_datetime": "时间工具：问题中包含时间/日期/几点等关键词",
        "calculator": "计算器工具：问题中包含计算/算/数学运算符",
        "explain_concept": "概念解释工具：问题中包含技术名词（LangGraph/LangChain/RAG 等）",
        "no_tool": "无需工具：问题不触发任何工具关键词",
    }
    return {
        "question": question,
        "selected_tool": tool,
        "reasoning": tool_explanation.get(tool, ""),
    }


# ================================================================
# §7 线程摘要（Thread Summary）
# ================================================================

def extract_topics(
    messages: list[dict[str, str]],
    topic_keywords: dict[str, str] | None = None,
) -> list[str]:
    """
    从消息列表中提取出现过的技术主题。

    使用 TOPIC_KEYWORDS 字典做关键词匹配，避免硬编码"只认识 LangGraph 和 RAG"。

    参数：
        messages       — [{"role": "...", "content": "..."}, ...] 格式
        topic_keywords — 可选，自定义关键词字典；默认使用模块级 TOPIC_KEYWORDS

    返回：
        去重后的主题名称列表，顺序按首次出现排列。

    教学关键点：
        线程摘要里的主题提取是"防止 context 爆炸"策略的一部分。
        当对话历史过长时，不是直接截断（会丢失语义），而是先提取话题摘要，
        再以摘要代替完整历史传给 LLM。这在 Phase 1 Unit 6 里你手写过类似逻辑。
    """
    keywords = topic_keywords if topic_keywords is not None else TOPIC_KEYWORDS
    seen: list[str] = []
    seen_set: set[str] = set()
    for msg in messages:
        content = msg.get("content", "")
        for keyword, topic_name in keywords.items():
            if keyword in content and topic_name not in seen_set:
                seen.append(topic_name)
                seen_set.add(topic_name)
    return seen


def summarize_thread(
    messages: list[dict[str, str]],
    keep_last: int = 2,
    topic_keywords: dict[str, str] | None = None,
) -> dict[str, Any]:
    """
    生成线程摘要：提取最近若干条消息 + 整个历史中提到的主题。

    返回：
        recent_messages  — 最近 keep_last 条消息（保留完整上下文窗口）
        mentioned_topics — 整个历史中出现过的技术主题

    设计原理：
        recent_messages：给 LLM 保持短期上下文感知（最近几轮）
        mentioned_topics：给系统感知"本对话涉及哪些技术领域"（长期记忆摘要）

        在真实生产系统里，这两部分经常被单独存储：
          - recent_messages → 实时 Context Window
          - mentioned_topics → 向量化存储或摘要索引

    对比 Phase 1 Unit 6：
        Phase 1：sessions.json + SessionState 手写窗口截断
        LangGraph：MemorySaver 自动通过 thread_id 管理，truncate 逻辑可插件化
    """
    tail = messages[-keep_last:] if keep_last > 0 else []
    topics = extract_topics(messages, topic_keywords)
    return {
        "recent_messages": tail,
        "mentioned_topics": topics,
        "total_messages": len(messages),
        "kept_messages": len(tail),
    }


def build_thread_summary_preview(
    case: dict[str, Any],
    keep_last: int | None = None,
) -> dict[str, Any]:
    """
    为一个 thread case 构建完整的教学预览字典。

    包括：工具路由 + 线程摘要 + 契约校验结果。
    """
    question = case["question"]
    messages = case.get("messages", [])
    kl = keep_last if keep_last is not None else case.get("keep_last", 2)
    actual_tool = select_tool(question)
    expected_tool = case.get("expected_tool", "")
    summary = summarize_thread(messages, keep_last=kl)
    return {
        "question": question,
        "actual_tool": actual_tool,
        "expected_tool": expected_tool,
        "tool_match": actual_tool == expected_tool,
        "thread_summary": summary,
    }


# ================================================================
# §8 Runtime 结果（离线框架轨使用）
# ================================================================

@dataclass
class RuntimeGraphResult:
    """
    离线 StateGraph demo 的执行结果。

    route    — classify_route 的输出
    tool_name — select_tool 的输出（tool 路由时有效）
    answer   — 图的最终 answer 字段
    path     — 实际执行路径（节点名称列表）
    """

    case_id: str
    question: str
    route: str
    tool_name: str
    answer: str
    path: list[str]


def build_runtime_result(
    case_id: str,
    question: str,
    route: str,
    answer: str,
    tool_name: str = "no_tool",
) -> RuntimeGraphResult:
    """构建 RuntimeGraphResult。"""
    path = simulate_graph_path(question)
    return RuntimeGraphResult(
        case_id=case_id,
        question=question,
        route=route,
        tool_name=tool_name,
        answer=answer,
        path=path,
    )


def render_runtime_result(result: RuntimeGraphResult) -> list[str]:
    """把 RuntimeGraphResult 渲染成可读输出行。"""
    lines = [
        f"案例：{result.case_id}",
        f"  问题：{result.question!r}",
        f"  路由：{result.route}",
    ]
    if result.tool_name != "no_tool":
        lines.append(f"  工具：{result.tool_name}")
    lines.append(f"  回答：{result.answer[:100]}")
    lines.append(f"  执行路径：{' -> '.join(result.path)}")
    return lines


# ================================================================
# §9 统计与会话信息
# ================================================================

def session_stats(
    graph_cases_loaded: int,
    thread_cases_loaded: int,
    routes_valid: int,
    tools_valid: int,
) -> dict[str, Any]:
    """构建会话统计信息字典，用于 demo 脚本输出摘要。"""
    total_cases = graph_cases_loaded + thread_cases_loaded
    return {
        "graph_cases_loaded": graph_cases_loaded,
        "thread_cases_loaded": thread_cases_loaded,
        "total_cases": total_cases,
        "routes_valid": routes_valid,
        "tools_valid": tools_valid,
        "route_pass_rate": round(routes_valid / max(graph_cases_loaded, 1), 2),
        "tool_pass_rate": round(tools_valid / max(thread_cases_loaded, 1), 2),
    }
