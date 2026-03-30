"""
Phase 2 / Unit 11 — 工具路由与线程摘要演示（tool_workflow_agent.py）
====================================================================
教学轨道：概念轨（Track 1，续）

这个脚本演示工具编排的两个核心动作：

    1. 工具路由（Tool Selection）：根据问题内容决定调哪个工具
       → 对应 LangGraph 的 ToolNode + tools_condition 机制

    2. 线程摘要（Thread Summary）：管理对话历史，防止 context 无限堆积
       → 对应 LangGraph 的 MemorySaver（或更高级的 trim_messages）

学习目标：
    1. 理解工具路由不是"随机选一个"，而是根据 State 里的 messages 决策
    2. 理解 keep_last 窗口机制是"防止 context 爆炸"的第一道防线
    3. 理解主题提取是"长期语义记忆"的简化版
    4. 建立 Phase 1 Unit 4/6 手写代码 → LangGraph 工具节点的映射

重要说明：
    这个脚本不 import langgraph，这是故意的设计。
    先理解工具路由和摘要机制，再学 ToolNode 才有扎实的基础。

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
    build_thread_summary_preview,
    build_tool_selection_trace,
    extract_topics,
    load_thread_cases,
    select_tool,
    summarize_thread,
)


# ================================================================
# 演示入口
# ================================================================

def run_demo() -> None:
    print("Unit 11 / 工具路由与线程摘要演示（概念轨）")
    print("=" * 60)
    print("本脚本演示工具路由（Tool Selection）+ 线程摘要（Thread Summary）")
    print("这是 LangGraph ToolNode + MemorySaver 机制的手写等价物")

    cases = load_thread_cases()

    # ------
    # 演示 1：工具路由（Tool Selection）
    # ------
    print("\n" + "-" * 60)
    print("演示 1：工具路由（Tool Selection）")
    print("-" * 60)
    print("工具路由 = 根据问题内容决定调哪个工具")
    print("对应 LangGraph：ToolNode（解析 tool_calls）+ tools_condition（有或没有工具调用）")

    tools_valid = 0
    for case in cases:
        trace = build_tool_selection_trace(case["question"])
        match_icon = "✓" if trace["selected_tool"] == case["expected_tool"] else "✗"
        print(f"\n  {match_icon} 问题：{case['question']!r}")
        print(f"     预期工具：{case['expected_tool']}  |  实际工具：{trace['selected_tool']}")
        print(f"     选择原因：{trace['reasoning']}")
        if case.get("teaching_note"):
            print(f"     教学说明：{case['teaching_note']}")
        if trace["selected_tool"] == case["expected_tool"]:
            tools_valid += 1

    print(f"\n  工具路由准确率：{tools_valid}/{len(cases)}")
    print("\n  [工具路由 vs LangGraph ToolNode 的关系]")
    print("  手写版（本脚本）：select_tool() 基于关键词决定调哪个工具")
    print("  LangGraph 版：LLM 在 agent_node 里决定 tool_calls，ToolNode 执行并返回 ToolMessage")
    print("  本质一样：都是'把问题映射到工具函数'——只是决策方式不同")

    # ------
    # 演示 2：线程摘要（Thread Summary）
    # ------
    print("\n" + "-" * 60)
    print("演示 2：线程摘要（Thread Summary）")
    print("-" * 60)
    print("线程摘要解决'对话历史无限堆积'问题：")
    print("  recent_messages：保留最近 N 条（给 LLM 的短期上下文）")
    print("  mentioned_topics：提取整个历史里的主题（长期语义记忆摘要）")
    print("对应 LangGraph：MemorySaver 存全量历史，配合 trim_messages 裁剪")

    for case in cases:
        preview = build_thread_summary_preview(case)
        summary = preview["thread_summary"]
        print(f"\n  问题：{case['question']!r}")
        print(f"  工具：{preview['expected_tool']}（实际: {preview['actual_tool']}）")
        print(f"  历史消息总数：{summary['total_messages']} 条 → 保留最近 {summary['kept_messages']} 条")
        print(f"  提取到的主题：{summary['mentioned_topics']}")
        if case.get("expected_topics"):
            expected_set = set(case["expected_topics"])
            actual_set = set(summary["mentioned_topics"])
            missing = expected_set - actual_set
            if missing:
                print(f"  ⚠ 预期主题中未提取到：{sorted(missing)}")

    # ------
    # 演示 3：主题提取详解
    # ------
    print("\n" + "-" * 60)
    print("演示 3：主题提取机制")
    print("-" * 60)
    demo_messages = [
        {"role": "user", "content": "我在学习 LangGraph，刚看完 StateGraph"},
        {"role": "assistant", "content": "很好，StateGraph 是 LangGraph 的核心"},
        {"role": "user", "content": "接下来我想学 RAG 检索"},
        {"role": "assistant", "content": "RAG 需要向量数据库，可以用 Chroma"},
        {"role": "user", "content": "MemorySaver 和 checkpointer 有什么区别？"},
    ]
    topics = extract_topics(demo_messages)
    print(f"  输入消息数：{len(demo_messages)}")
    print(f"  提取到主题：{topics}")
    print(f"\n  keep_last=2 的摘要：")
    summary_2 = summarize_thread(demo_messages, keep_last=2)
    for msg in summary_2["recent_messages"]:
        print(f"    [{msg['role']}] {msg['content']}")

    print("\n  [为什么要主题提取而不是直接截断？]")
    print("  直接截断：丢失早期对话中已确认的背景信息（用户说'我在用 Python'可能被截掉）")
    print("  主题提取：即使早期消息被截，主题摘要保留了关键信息（知道用户在学 LangGraph+RAG）")
    print("  生产实践：MemorySaver 存全量，配合 trim_messages 压缩窗口，配合摘要辅助节点")


if __name__ == "__main__":
    run_demo()
