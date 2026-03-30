"""
Phase 2 / Unit 11 — 离线 LangGraph Runtime Demo（langgraph_runtime_demo.py）
=============================================================================
教学轨道：离线框架轨（Track 2）

这个脚本是 Unit 11 的第二层：用真正的 StateGraph 组件搭出一张有向图，
但不需要 API Key，使用离线工具结果占位符来演示图的执行结构。

学习目标：
    1. 把 state_graph_lab.py 里的手写状态机制，映射到真实的 StateGraph API
    2. 亲眼看到 StateGraph、add_node、add_conditional_edges 的真实调用
    3. 理解 GraphState（TypedDict）对应手写 dict 的什么
    4. 在没有 API Key 的情况下，验证 langgraph 包安装是否正确

重要说明：
    - 需要 langgraph 包（pip install langgraph）
    - 不需要 DASHSCOPE_API_KEY
    - 运行入口：python langgraph_runtime_demo.py

依赖：
    unit11_shared（同目录），langgraph
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

_UNIT11_DIR = Path(__file__).resolve().parent
if str(_UNIT11_DIR) not in sys.path:
    sys.path.insert(0, str(_UNIT11_DIR))

from unit11_shared import (
    build_runtime_result,
    classify_route,
    load_runtime_cases,
    render_runtime_result,
    select_tool,
)


# ================================================================
# 离线工具结果占位符（不需要真实 API）
# ================================================================

OFFLINE_TOOL_RESULTS: dict[str, str] = {
    "get_weather":    "天气工具（离线占位）：晴天，24°C，东南风 3 级",
    "get_datetime":   "时间工具（离线占位）：2026-03-27 10:00:00",
    "calculator":     "计算器工具（离线占位）：计算结果 = 42",
    "explain_concept": "概念解释工具（离线占位）：这是一个 LangGraph 核心概念",
    "no_tool":        "（无工具结果）",
}


# ================================================================
# State 类型定义
# ================================================================

class GraphState(TypedDict, total=False):
    """
    State（状态账本）：所有节点共享的状态字典。

    这是 state_graph_lab.py 里手写 dict 的框架级等价物。
    使用 TypedDict 使字段有类型注解，IDE 可以提示字段名。

    注意：这里没有使用 Annotated + operator.add 给 messages 加 Reducer，
    因为 messages 在这个简化版里是字符串列表，而不是 LangChain Message 对象。
    完整版请参考 react_agent_real.py 里的 AgentState。
    """

    question: str
    route: str
    tool_name: str
    answer: str


# ================================================================
# 节点函数（Node Functions）
# ================================================================

def router_node(state: GraphState) -> GraphState:
    """
    Router 节点：读取 question，决定路由方向，返回 delta。

    注意：这个函数只返回 {route, tool_name} 这两个字段，
    不返回 question（虽然 state 里有）。
    这就是"Node 只返回 delta"——它没改 question，所以不需要返回 question。

    对应 state_graph_lab.py 的 classify_route() + select_tool()。
    """
    question = state.get("question", "")
    route = classify_route(question)
    tool_name = select_tool(question) if route == "tool" else "no_tool"
    return {"route": route, "tool_name": tool_name}  # 只返回改了的字段


def route_decision(state: GraphState) -> str:
    """
    条件边函数（Router / Route Function）。

    返回字符串，LangGraph 根据这个字符串在 conditional_edges 的 mapping 里找下一个节点。
    字符串必须和 add_conditional_edges 里的 mapping key 完全一致。
    """
    return state.get("route", "clarify")


def direct_answer_node(state: GraphState) -> GraphState:
    """直接回答节点：不调工具，直接生成回答（这里用占位符）。"""
    question = state.get("question", "")
    return {"answer": f"[直接回答路径] 对于 '{question}' 的直接回答（离线占位）"}


def tool_answer_node(state: GraphState) -> GraphState:
    """
    工具回答节点：调用选择的工具，用工具结果生成回答。

    对应真实 LangGraph 的 ToolNode：
        真实 ToolNode 解析 AIMessage 里的 tool_calls，执行工具，返回 ToolMessage。
        这里的占位版：直接用 OFFLINE_TOOL_RESULTS 取预存结果。
    """
    tool_name = state.get("tool_name", "no_tool")
    tool_result = OFFLINE_TOOL_RESULTS.get(tool_name, OFFLINE_TOOL_RESULTS["no_tool"])
    return {"answer": f"[工具路径] 工具 {tool_name} 结果：{tool_result}"}


def clarify_node(state: GraphState) -> GraphState:
    """引导澄清节点：问题不清楚时，请用户补充。"""
    return {"answer": "[澄清路径] 问题信息不足，请补充更多上下文或重新提问"}


# ================================================================
# 图构建（build_graph）
# ================================================================

def build_graph():
    """
    构建并编译 LangGraph 图。

    图结构：
        START → router_node
        router_node → (条件边)
            "direct"  → direct_answer_node → END
            "tool"    → tool_answer_node   → END
            "clarify" → clarify_node       → END

    这和 state_graph_lab.py 里 simulate_graph_path() 返回的路径完全对应：
        tool:    [router, tool_node, agent_node, end]  (这里简化为 tool_answer_node → END)
        direct:  [router, answer_node, end]
        clarify: [router, clarify_node, end]

    LangGraph 等价于在 state_graph_lab.py 的路径逻辑上加了：
        - 真实的节点执行（而不是返回路径字符串）
        - 真实的 State 传递（而不是手写 reduce_state）
        - 真实的 Reducer（TypedDict + Annotated 声明）
    """
    graph = StateGraph(GraphState)

    # 添加节点
    graph.add_node("router", router_node)
    graph.add_node("direct_answer", direct_answer_node)
    graph.add_node("tool_answer", tool_answer_node)
    graph.add_node("clarify", clarify_node)

    # 设置入口边：START → router
    graph.add_edge(START, "router")

    # 添加条件边（Router）：router 节点执行完后，根据 route_decision 的返回值跳转
    graph.add_conditional_edges(
        "router",
        route_decision,
        {
            "direct": "direct_answer",
            "tool": "tool_answer",
            "clarify": "clarify",
        },
    )

    # 固定边：各终点 → END
    graph.add_edge("direct_answer", END)
    graph.add_edge("tool_answer", END)
    graph.add_edge("clarify", END)

    return graph.compile()


# ================================================================
# 演示入口
# ================================================================

def run_demo() -> None:
    print("Unit 11 / LangGraph Runtime Demo（离线框架轨）")
    print("=" * 60)
    print("本脚本使用真实的 StateGraph，不需要 API Key")
    print("对应 state_graph_lab.py 里手写版的框架等价物")

    app = build_graph()
    cases = load_runtime_cases()

    print(f"\n加载运行时案例：{len(cases)} 条\n")

    for case in cases:
        case_id = case["case_id"]
        question = case["question"]
        print(f"[{case_id}]")
        print(f"  问题：{question!r}")

        # 运行图
        graph_result = app.invoke({"question": question})
        route = graph_result.get("route", "unknown")
        tool_name = graph_result.get("tool_name", "no_tool")
        answer = graph_result.get("answer", "")

        # 构建语义化结果（用 unit11_shared 的帮助类）
        runtime_result = build_runtime_result(
            case_id=case_id,
            question=question,
            route=route,
            answer=answer,
            tool_name=tool_name,
        )
        for line in render_runtime_result(runtime_result):
            print(f"  {line}")

        if case.get("teaching_note"):
            print(f"  教学说明：{case['teaching_note']}")
        print()

    print("[离线框架轨 vs 概念轨]")
    print("  概念轨（state_graph_lab.py）：手写 classify_route + reduce_state，返回路径字符串")
    print("  离线框架轨（本脚本）：真实 StateGraph，节点执行，State 合并，都由 LangGraph 管理")
    print("  两条轨的路由决策逻辑完全相同（都用 classify_route），只是执行层不同")
    print("  真实 Agent 轨（react_agent_real.py）：在这基础上加 LLM + 真实工具调用")


if __name__ == "__main__":
    run_demo()
