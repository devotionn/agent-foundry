"""
Phase 2 / Unit 11 — 状态图机制演示（state_graph_lab.py）
=========================================================
教学轨道：概念轨（Track 1）

这个脚本是 Unit 11 的第一层：用纯 Python 手写状态图的核心机制。

学习目标：
    1. 理解 State 不是程序变量，而是"系统当前账本"
    2. 理解 Node 只返回 delta（账本的变化量），不返回完整账本
    3. 理解 Reducer 如何把 delta 合并进 State（messages 追加，其他字段覆盖）
    4. 理解 Route（条件边）根据 State 内容决定下一步走哪个节点
    5. 建立 Phase 1 手写代码 → LangGraph 框架 API 的完整映射

重要说明：
    这个脚本不 import langgraph，这是故意的设计。
    先理解状态机制原理，再学框架 API 才不会只知道"调函数"而不知道"为什么"。

依赖：
    unit11_shared（同目录，纯 Python，无需 LangGraph）
"""

from __future__ import annotations

import sys
from pathlib import Path

_UNIT11_DIR = Path(__file__).resolve().parent
if str(_UNIT11_DIR) not in sys.path:
    sys.path.insert(0, str(_UNIT11_DIR))

from unit11_shared import (
    NodeDelta,
    append_messages,
    build_reducer_trace,
    build_route_explanation,
    build_state_snapshot,
    classify_route,
    load_graph_cases,
    reduce_state,
    render_reducer_trace,
    render_state_snapshot,
    simulate_graph_path,
)


# ================================================================
# 演示入口
# ================================================================

def run_demo() -> None:
    print("Unit 11 / 状态图机制演示（概念轨）")
    print("=" * 60)
    print("本脚本演示纯 Python 手写版的状态图机制")
    print("这是 LangGraph StateGraph / Node / Reducer 的手写等价物")

    # ------
    # 演示 1：路由判断（Route Function）
    # ------
    print("\n" + "-" * 60)
    print("演示 1：路由函数（Router / 条件边）")
    print("-" * 60)
    print("路由函数 classify_route() 对应 LangGraph 的 条件边函数（Router Function）")
    print("它读取 State，返回一个字符串，LangGraph 根据这个字符串决定下一步走哪个节点")

    cases = load_graph_cases()
    routes_valid = 0
    for case in cases:
        explanation = build_route_explanation(
            case["question"],
            expected_route=case["expected_route"],
        )
        match_icon = "✓" if explanation["match"] else "✗"
        q_display = repr(case["question"]) if case["question"] else "（空问题）"
        print(f"\n  {match_icon} 问题：{q_display}")
        print(f"     预期路由：{case['expected_route']}  |  实际路由：{explanation['actual_route']}")
        print(f"     执行路径：{' → '.join(explanation['path'])}")
        print(f"     路由原因：{explanation['why']}")
        if case.get("teaching_note"):
            print(f"     教学说明：{case['teaching_note']}")
        if explanation["match"]:
            routes_valid += 1

    print(f"\n  路由准确率：{routes_valid}/{len(cases)}")

    # ------
    # 演示 2：Reducer 逐步合并（State / Node delta / Reducer）
    # ------
    print("\n" + "-" * 60)
    print("演示 2：Reducer 逐步合并（State + Delta → New State）")
    print("-" * 60)
    print("这是 Unit 11 最核心的概念：")
    print("  Node 只返回 delta（改了什么），不返回完整 state")
    print("  Reducer 负责把 delta 合并进旧 state")
    print("  messages 字段：追加策略（append_messages）")
    print("  其他字段：覆盖策略（last-write-wins）")

    initial_state = {
        "messages": ["用户：帮我把sqrt(256)和今天日期都告诉我"],
        "route": "tool",
        "tool_name": None,
        "answer": "",
    }

    # 模拟三个节点依次执行，每个只返回 delta
    deltas = [
        NodeDelta(
            node_name="router_node",
            messages=[],  # router 不产生新消息
            overrides={"route": "tool", "tool_name": "multi_tool"},  # 只修改 route 字段
        ),
        NodeDelta(
            node_name="tool_node",
            messages=["工具 calculator 返回：sqrt(256) = 16.0", "工具 get_datetime 返回：2026-03-27"],
            overrides={"tool_name": "calculator,get_datetime"},  # 修改 tool_name 字段
        ),
        NodeDelta(
            node_name="agent_node",
            messages=["Agent 回答：sqrt(256)=16，今天是2026-03-27"],
            overrides={"answer": "sqrt(256)=16，今天是2026-03-27"},
        ),
    ]

    trace = build_reducer_trace(initial_state, deltas)
    print("\n[Reducer 合并轨迹]")
    for line in render_reducer_trace(trace):
        print(f"  {line}")

    print("\n[最终 state.messages]")
    for i, msg in enumerate(trace.final_state.get("messages", []), 1):
        print(f"  [{i}] {msg}")

    print("\n[Node 只返回 delta 的原因]")
    print("  1. 解耦：每个节点只说'我改了什么'，不需要了解其他字段")
    print("  2. 并发安全：将来加并行节点时，各节点 delta 可独立合并，不会覆盖对方")
    print("  3. 可追溯：append_messages 保留所有历史，不会丢失任何节点的输出")

    # ------
    # 演示 3：状态快照（StateSnapshot）
    # ------
    print("\n" + "-" * 60)
    print("演示 3：状态快照（对应 graph.stream() 的每次 yield）")
    print("-" * 60)
    print("在真实 LangGraph 里，graph.stream() 每经过一个节点就 yield 一次 state update")
    print("这里手动模拟这个过程")

    current = dict(initial_state)
    for step_idx, node_delta in enumerate(deltas):
        delta_dict = {}
        if node_delta.messages:
            delta_dict["messages"] = node_delta.messages
        delta_dict.update(node_delta.overrides)
        current = reduce_state(current, delta_dict)
        snapshot = build_state_snapshot(step_idx + 1, node_delta.node_name, current)
        for line in render_state_snapshot(snapshot):
            print(f"  {line}")
        print()

    print("  [graph.stream() vs model.stream() 的关键区别]")
    print("  graph.stream()：每经过一个节点 yield 一次（状态更新流）")
    print("  model.stream()：LLM 逐 token 生成时 yield 一次（字符流）")
    print("  两者不是同一层级的'流'——不要混淆！")


if __name__ == "__main__":
    run_demo()
