"""
Phase 2 / Unit 11 — 真实 LangGraph ReAct Agent Runtime（react_agent_real.py）
==============================================================================
教学轨道：真实 Agent 轨（Track 3）

这个脚本是 Unit 11 的第三层：用真实的 create_react_agent 调用 DashScope API。

学习目标：
    1. 理解 create_react_agent 不是黑盒魔法，而是预搭好的 StateGraph
    2. 亲手跑一次真实的 Agent → 工具调用 → 回答 的完整 ReAct 循环
    3. 理解 MemorySaver + thread_id 如何实现多轮对话记忆与线程隔离
    4. 用 graph.stream() 亲眼看到状态图的执行经过（不是 token 流！）
    5. 理解 ToolNode 和手写工具调用循环的对应关系

前提：
    - .env 文件已配置 DASHSCOPE_API_KEY / BASE_URL / DEFAULT_MODEL
    - pip install langgraph langchain-openai langchain-core

运行命令（在仓库根目录）：
    cd d:\\code\\my-first-agent
    .venv\\Scripts\\python.exe projects/phase2-agent-core/unit11-langgraph/react_agent_real.py

重要设计保证（import-safe）：
    - 这个脚本 import 阶段不会检查 API Key，不会 sys.exit()
    - API Key 检查在 run_all_demos() / main() 里
    - 工具定义函数、图构建函数可以在没有 API Key 的情况下 import 和测试
    - 交互式体验通过 demo_5_interactive() 提供，但默认不在非交互环境调用

关键概念预览（读完代码后你应该能回答）：
    - create_react_agent(llm, tools) 内幕是什么？
    - MemorySaver 和 SqliteSaver 有什么本质区别？
    - thread_id 为什么绝对不能随便传？
    - graph.stream() 每次 yield 的是什么？（不是 token！）
    - ToolNode 到底封装了什么工作？
"""

from __future__ import annotations

import json
import math
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Annotated

from dotenv import load_dotenv
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.tools import tool
from typing_extensions import TypedDict

# LangGraph imports — 框架级，不产生 API 调用
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, create_react_agent, tools_condition

# 将 unit11 目录加入 sys.path，使 unit11_shared 可被 import
_UNIT11_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _UNIT11_DIR.parents[2]
if str(_UNIT11_DIR) not in sys.path:
    sys.path.insert(0, str(_UNIT11_DIR))

load_dotenv(_REPO_ROOT / ".env")

# ================================================================
# 工具定义（纯函数，importable without API key）
# ================================================================

@tool
def calculator(expression: str) -> str:
    """
    安全计算数学表达式。

    参数：
        expression — 字符串形式的数学表达式，例如 "sqrt(144) + 2**8"

    对比 Phase 1 Unit 4 的手写 execute_tool()：
        Phase 1：手写 if/elif 判断需要调哪个工具，再手写调用逻辑
        LangGraph：@tool 装饰器 + ToolNode 自动处理 tool_calls
    """
    try:
        allowed_names = {k: v for k, v in math.__dict__.items() if not k.startswith("_")}
        allowed_names["abs"] = abs
        result = eval(expression, {"__builtins__": {}}, allowed_names)
        return f"{expression} = {result}"
    except Exception as e:
        return f"计算错误：{e}"


@tool
def get_datetime() -> str:
    """
    获取当前日期和时间（ISO 8601 格式）。

    这个工具演示"无参数工具"的用法。
    """
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


@tool
def explain_concept(concept: str) -> str:
    """
    返回指定 AI/编程概念的简短解释（离线版，不调用 LLM）。

    这个工具演示"查询型工具"的用法——工具本身可以不是 LLM 调用。
    在真实系统里，这里可以是查数据库、调 Wikipedia API 等操作。
    """
    concepts: dict[str, str] = {
        "LangGraph": "LangGraph 是一个把有状态的多步骤 AI 工作流变成有向图的框架",
        "MemorySaver": "MemorySaver 是进程内记忆，重启即丢失，生产环境需换成 SqliteSaver/PostgresSaver",
        "thread_id": "thread_id 是状态隔离的主键，同一 thread_id 的调用共享历史，不同的完全隔离",
        "create_react_agent": "create_react_agent 是 LangGraph 预搭好的 ReAct 状态图，等价于手写 StateGraph + ToolNode",
        "ToolNode": "ToolNode 是封装了 tool_calls 解析、工具执行、结果封装的 LangGraph 内置节点",
        "Reducer": "Reducer 是决定如何把 Node 的 delta 合并进 State 的函数，messages 用追加，其他用覆盖",
    }
    return concepts.get(concept, f"暂无关于 {concept!r} 的内置解释，请参考文档")


#: 工具列表（供 create_react_agent 使用）
TOOLS = [calculator, get_datetime, explain_concept]


# ================================================================
# LLM 初始化（懒初始化，只在 run_all_demos() 里调用）
# ================================================================

def _make_llm():
    """
    创建 ChatOpenAI 实例（对接 DashScope OpenAI 兼容接口）。

    为什么这是独立函数而不是模块级变量？
        因为模块级变量会在 import 时立刻创建 ChatOpenAI 对象，
        而 ChatOpenAI 会在创建时读环境变量。
        如果把 API Key 检查封在函数里，就能保证"没有 Key 时也可以安全 import"。
    """
    from langchain_openai import ChatOpenAI

    return ChatOpenAI(
        model=os.getenv("DEFAULT_MODEL", "qwen-plus"),
        base_url=os.getenv(
            "BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1"
        ),
        api_key=os.getenv("DASHSCOPE_API_KEY", ""),
        temperature=0.3,
        max_tokens=800,
        extra_body={"enable_thinking": False},
    )


# ================================================================
# 图构建函数（纯构建，importable without API key）
# ================================================================

def build_minimal_agent(llm):
    """
    构建最小 ReAct Agent 图。

    等价于 Unit 11 state_graph_lab.py 手写版的真实 LangGraph 对应物：
        概念轨：router → tool_node → agent_node → end（手写版）
        框架轨：create_react_agent() 内部就是这个结构

    create_react_agent 的内部结构：
        agent_node → (有 tool_calls?) → tool_node → agent_node → ...
        agent_node → (没有 tool_calls) → END
    """
    return create_react_agent(llm, TOOLS)


def build_memory_agent(llm):
    """
    构建带 MemorySaver 的多轮对话 Agent。

    MemorySaver 的作用：
        把每个 thread_id 的对话历史存在进程内存里。
        同一 thread_id → 多次 invoke 共享历史 → 多轮对话。
        不同 thread_id → 完全隔离 → 用户间不串话。

    对比 Phase 1 Unit 6：
        Phase 1：SessionState + sessions.json（手写，磁盘持久化）
        LangGraph：MemorySaver（框架管理，进程内）

    生产注意：
        MemorySaver 进程重启即丢失。
        生产环境请用 SqliteSaver（本地文件）或 PostgresSaver（分布式）。
    """
    memory = MemorySaver()
    return create_react_agent(llm, TOOLS, checkpointer=memory)


class AgentState(TypedDict):
    """
    自定义 Agent 状态定义（Demo 4 用）。

    messages 使用 add_messages reducer（等价于 operator.add）：
        每个节点只需返回新增的消息列表，
        LangGraph 自动调用 add_messages 把新消息追加到历史。
        不需要也不应该返回完整的消息历史！

    这个 TypedDict 是 Unit 11 state_graph_lab.py 手写 dict 的框架级等价物。
    """

    messages: Annotated[list, add_messages]


def build_custom_state_graph(llm):
    """
    构建手动拼装的 StateGraph（Demo 4 用）。

    目的：让学习者看清楚 create_react_agent 内部到底是什么结构。

    手动拼装 vs create_react_agent 对比：
        create_react_agent：
            一行代码，内部自动添加 agent_node + tool_node + 条件边
        手动拼装：
            明确看到 agent_node、tool_node、tools_condition 的位置和关系

    手动拼装更长，但教学价值更高：
        你能看到 ToolNode 是节点而不是工具函数本身
        你能看到 tools_condition 就是"有 tool_calls → 走 tool_node，没有 → 走 END"
        你能看到 add_edge("tools", "agent") 就是"工具执行完→回到 Agent"
    """
    tool_node = ToolNode(TOOLS)

    def agent_node(state: AgentState) -> dict:
        """
        Agent 节点：调用 LLM，决定是否需要工具。

        返回 delta，不是完整 state！
        LangGraph 的 add_messages reducer 会自动把新消息追加进去。
        """
        response = llm.invoke(state["messages"])
        return {"messages": [response]}  # delta：只包含 LLM 的新回复

    builder = StateGraph(AgentState)
    builder.add_node("agent", agent_node)
    builder.add_node("tools", tool_node)
    builder.add_edge(START, "agent")
    builder.add_conditional_edges(
        "agent",
        tools_condition,
        # tools_condition 返回 "tools" 或 END
        # 这就是"有 tool_calls 走工具，没有直接结束"
    )
    builder.add_edge("tools", "agent")  # 工具执行完→回到 agent 继续推理
    return builder.compile()


# ================================================================
# 演示函数（每个演示独立，需要 llm 参数）
# ================================================================

def demo_1_minimal_agent(llm) -> None:
    """
    演示 1：最小 ReAct Agent（invoke 模式）

    演示 create_react_agent 的最基本用法：一次 invoke，获取最终答案。
    """
    print("\n" + "=" * 60)
    print("演示 1：最小 ReAct Agent（invoke）")
    print("=" * 60)

    agent = build_minimal_agent(llm)
    question = "现在是几点？同时帮我算一下 sqrt(144) + 2**8 等于多少"
    print(f"\n用户提问：{question}")
    print("\n[Agent 执行中...]\n")

    result = agent.invoke({"messages": [HumanMessage(content=question)]})
    for msg in result["messages"]:
        if isinstance(msg, HumanMessage):
            print(f"  [用户] {msg.content}")
        elif isinstance(msg, AIMessage):
            if msg.tool_calls:
                for tc in msg.tool_calls:
                    print(f"  [Agent 决策] 调用工具: {tc['name']}({tc['args']})")
            else:
                print(f"  [Agent 回答] {msg.content[:300]}")
        elif isinstance(msg, ToolMessage):
            print(f"  [工具结果] ({msg.name}) {msg.content[:100]}")

    print("\n[核心认知]")
    print("  1. ReAct = Reason（推理）+ Act（行动）：Agent 先判断要不要工具，再决定调哪个")
    print("  2. create_react_agent 内部就是一张 StateGraph：agent_node ↔ tool_node 循环")
    print("  3. Agent 可以连续调用多个工具（你问了时间和计算，两个工具都被调）")


def demo_2_memory_saver(llm) -> None:
    """
    演示 2：MemorySaver 多轮对话记忆

    演示 thread_id + MemorySaver 如何实现跨轮记忆与用户隔离。
    """
    print("\n" + "=" * 60)
    print("演示 2：MemorySaver 多轮对话记忆")
    print("=" * 60)

    agent = build_memory_agent(llm)
    session_config = {"configurable": {"thread_id": "demo_session_alice"}}

    print("\n--- 第 1 轮：自我介绍 ---")
    r1 = agent.invoke(
        {"messages": [HumanMessage("你好，我叫小明，我在学 LangGraph，刚学到 thread_id 这块")]},
        config=session_config,
    )
    print(f"[Agent] {r1['messages'][-1].content[:200]}")

    print("\n--- 第 2 轮：引用记忆（不重复介绍）---")
    r2 = agent.invoke(
        {"messages": [HumanMessage("请问我之前说我叫什么？学到哪里了？")]},
        config=session_config,
    )
    print(f"[Agent] {r2['messages'][-1].content[:200]}")

    print("\n--- 第 3 轮：新用户（不同 thread_id，完全隔离）---")
    other_config = {"configurable": {"thread_id": "demo_session_bob"}}
    r3 = agent.invoke(
        {"messages": [HumanMessage("我之前说我叫什么？")]},
        config=other_config,
    )
    print(f"[Agent（不同 thread）] {r3['messages'][-1].content[:200]}")

    print("\n[核心认知]")
    print("  1. thread_id 是状态隔离的主键：alice 的历史绝不会泄露给 bob")
    print("  2. MemorySaver 是进程内记忆：重启程序，历史即丢失")
    print("  3. 生产环境要换成 SqliteSaver 或 PostgresSaver：数据落盘，进程重启不丢历史")
    print("  4. 对比 Phase 1：sessions.json + session_id 就是同一个概念的手写版")


def demo_3_stream_observe(llm) -> None:
    """
    演示 3：graph.stream() 观察图执行过程

    重点：graph.stream() 不是 token 流，而是"图执行时每经过一个节点就推送一次 state 变化"。

    和 model.stream() 的区别：
        model.stream()：逐 token 返回 LLM 生成内容（字符流）
        graph.stream()：每经过一个节点，推送该节点的 state update dict（状态流）
    """
    print("\n" + "=" * 60)
    print("演示 3：graph.stream() 观察图执行（状态流 ≠ token 流）")
    print("=" * 60)

    agent = build_minimal_agent(llm)
    question = "请解释一下 ToolNode 是什么"
    print(f"\n问题：{question}")
    print("\n[图执行过程（每个节点推送一次 state update）]")

    event_count = 0
    for event in agent.stream({"messages": [HumanMessage(content=question)]}):
        event_count += 1
        for node_name, state_update in event.items():
            messages_in_update = state_update.get("messages", [])
            print(f"  [Event {event_count}] 节点：{node_name!r}  新增消息：{len(messages_in_update)} 条")
            for msg in messages_in_update:
                if isinstance(msg, AIMessage) and not msg.tool_calls:
                    print(f"    AI 最终回答：{msg.content[:150]}...")
                elif isinstance(msg, AIMessage) and msg.tool_calls:
                    for tc in msg.tool_calls:
                        print(f"    AI 决策调用工具：{tc['name']}")
                elif isinstance(msg, ToolMessage):
                    print(f"    工具结果：({msg.name}) {msg.content[:80]}")

    print("\n[核心认知]")
    print("  1. graph.stream() 每 yield 一次 = 一个节点执行完了")
    print("  2. yield 的内容是 dict: {节点名称: {state field: new_value}}")
    print("  3. 这是排错利器：你能看到每一步 Agent 的决策和工具执行情况")
    print("  4. 不要和 model.stream() 混淆！model.stream() 是 token 流，graph.stream() 是状态更新流")


def demo_4_custom_state_graph(llm) -> None:
    """
    演示 4：手动拼装 StateGraph（揭开 create_react_agent 的盖子）

    目的：让学习者看清楚 create_react_agent 内部的真实结构。
    """
    print("\n" + "=" * 60)
    print("演示 4：手动拼装 StateGraph（揭开 create_react_agent 的盖子）")
    print("=" * 60)

    app = build_custom_state_graph(llm)
    question = "现在几点了？"
    print(f"\n问题：{question}")
    print("\n[手动拼装 StateGraph 执行结果]")

    result = app.invoke({"messages": [HumanMessage(content=question)]})
    for msg in result["messages"]:
        if isinstance(msg, HumanMessage):
            print(f"  [用户] {msg.content}")
        elif isinstance(msg, AIMessage) and not msg.tool_calls:
            print(f"  [Agent 最终回答] {msg.content[:200]}")
        elif isinstance(msg, AIMessage) and msg.tool_calls:
            for tc in msg.tool_calls:
                print(f"  [Agent 调工具] {tc['name']}({tc['args']})")
        elif isinstance(msg, ToolMessage):
            print(f"  [工具结果] ({msg.name}) {msg.content[:80]}")

    print("\n[手动拼装 vs create_react_agent]")
    print("  手动拼装（Demo 4）：")
    print("    StateGraph(AgentState)")
    print("    add_node('agent', agent_fn)   # 你写的 agent 逻辑")
    print("    add_node('tools', ToolNode(tools))  # ToolNode 是内置节点")
    print("    add_conditional_edges('agent', tools_condition, ...)")
    print("    add_edge('tools', 'agent')   # 工具完成→回到 agent")
    print()
    print("  create_react_agent（Demo 1/2/3）：")
    print("    一行代码，内部自动完成以上所有步骤")
    print("    适合快速搭建；自定义复杂状态逻辑时用手动拼装")


# ================================================================
# 主入口
# ================================================================

def _check_env() -> bool:
    """检查 DASHSCOPE_API_KEY 是否配置。返回 True/False，不 sys.exit。"""
    return bool(os.getenv("DASHSCOPE_API_KEY", ""))


def run_all_demos() -> None:
    """
    顺序运行全部四个演示。

    环境检查在这里，不在模块级。
    这保证了：
        - import 这个文件不会报错（即使没有 API Key）
        - 工具函数、图构建函数可以在没有 API Key 的情况下离线测试
    """
    if not _check_env():
        print("[ERROR] DASHSCOPE_API_KEY 未配置")
        print("  请在 .env 文件里配置 DASHSCOPE_API_KEY，然后重新运行")
        return

    llm = _make_llm()
    demo_1_minimal_agent(llm)
    demo_2_memory_saver(llm)
    demo_3_stream_observe(llm)
    demo_4_custom_state_graph(llm)

    print("\n" + "=" * 60)
    print("全部演示完成")
    print("=" * 60)


def main() -> None:
    run_all_demos()


if __name__ == "__main__":
    main()
