"""
Phase 3 / Unit 17 �?进阶方向（真�?API 版）
=============================================
展示主题：真�?LangGraph �?Agent 协作流水�?

�?advanced_topics.py 的区别：
  advanced_topics.py   �?5 个独立演示，直接调用 LLM，展示概�?
  advanced_topics_real.py �?把多 Agent 协作用真�?LangGraph StateGraph 串成图，
                            每个 Agent 是一�?Node，协调由图结构显式表�?

演示场景�?
  "设计一个支�?10 万用户的企业内部知识库问答系�?
  �?PM Agent    (需求分�?
  �?Arch Agent  (技术选型)
  �?Review Agent (风险评审)
  �?Summary Node (汇总输�?

这与 Phase 1 的手�?while 循环形成对照�?
  Phase 1: 顺序调用 3 �?llm.invoke(), 逻辑散落在业务代码里
  Phase 3: �?StateGraph �?3 �?Agent 的协作关系显式声明为�?

前提�?
  - .env 已配�?DASHSCOPE_API_KEY / BASE_URL / DEFAULT_MODEL
  - pip install langgraph langchain-openai langchain-core

运行（从项目根目录）�?
  python projects/phase3-landing/unit17-advanced/advanced_topics_real.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Annotated, TypedDict

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

load_dotenv(ROOT / ".env")

API_KEY = os.getenv("DASHSCOPE_API_KEY", "")
BASE_URL = os.getenv("BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")
MODEL = os.getenv("DEFAULT_MODEL", "qwen3-coder-plus")

if not API_KEY:
    print("[ERROR] DASHSCOPE_API_KEY not set in .env")
    sys.exit(1)


def make_llm(temperature: float = 0.3, max_tokens: int = 400) -> ChatOpenAI:
    return ChatOpenAI(
        model=MODEL,
        base_url=BASE_URL,
        api_key=API_KEY,
        temperature=temperature,
        max_tokens=max_tokens,
        model_kwargs={"extra_body": {"enable_thinking": False}},
    )


SEP = "=" * 60
SEP2 = "-" * 40

# ================================================================
# State 定义 �?�?Agent �?共享账本"
# ================================================================

class ProjectState(TypedDict):
    """
    �?Agent 系统的共享状态（账本）�?

    关键设计�?
    - task          : 原始需求，不变的输�?
    - pm_output     : PM Agent 的需求分析结�?
    - arch_output   : Arch Agent 的技术方�?
    - review_output : Review Agent 的风险评�?
    - final_report  : 汇总节点生成的最终交付物
    - messages      : 追踪每个 Agent 的输出（用于调试 / 观察�?
    """
    task: str
    pm_output: str
    arch_output: str
    review_output: str
    final_report: str
    messages: Annotated[list, add_messages]


# ================================================================
# Node 定义 �?每个 Agent 就是一�?Node
# ================================================================

def pm_node(state: ProjectState) -> dict:
    """
    PM Agent Node �?需求分析�?

    对比 Phase 1 手写版：
      Phase 1: result = llm.invoke([...])  # 直接调用，结果散落在代码�?
      Phase 3: 这个 Node 只负�?PM 的工作，
               返回 delta �?Reducer，其�?Agent 自动往下执�?
    """
    llm = make_llm()
    print(f"\n[PM Agent] 进行需求分�?..")
    resp = llm.invoke([
        SystemMessage(content=(
            "你是 AI 产品经理，负责把模糊需求拆解为清晰的功能列表�?
            "输出格式：用 3-5 条简洁条目描述核心功能和验收标准。不超过 120 字�?
        )),
        HumanMessage(content=f"需求：{state['task']}"),
    ])
    output = resp.content.strip()
    print(output)
    return {
        "pm_output": output,
        "messages": [HumanMessage(content=f"[PM] {output}")],
    }


def arch_node(state: ProjectState) -> dict:
    """
    Arch Agent Node �?技术选型�?

    注意：这�?Node 接收�?state 里已经有 pm_output�?
    说明 PM Node 先执行、Arch Node 后执行——图结构保证了这个顺序�?
    """
    llm = make_llm()
    print(f"\n{SEP2}")
    print("[架构�?Agent] 设计技术方�?..")
    resp = llm.invoke([
        SystemMessage(content=(
            "你是 AI 系统架构师，根据 PM 需求给出关键技术选型和架构设计�?
            "必须涵盖：向量数据库选型、Agent 框架、嵌入模型、部署方式�?
            "不超�?150 字，每项独立一行�?
        )),
        HumanMessage(content=f"PM 需求分析：\n{state['pm_output']}"),
    ])
    output = resp.content.strip()
    print(output)
    return {
        "arch_output": output,
        "messages": [HumanMessage(content=f"[Arch] {output}")],
    }


def review_node(state: ProjectState) -> dict:
    """
    Review Agent Node �?风险评审�?

    接收 pm_output + arch_output，给出评审意见�?
    这展示了 LangGraph State 的价值：
    任意 Node 都可以读取所有已有的状态字段，无需手动传参�?
    """
    llm = make_llm()
    print(f"\n{SEP2}")
    print("[评审 Agent] 进行技术方案评�?..")
    resp = llm.invoke([
        SystemMessage(content=(
            "你是资深技术负责人，对架构方案进行评审�?
            "指出 2 个最重要的风险点，各给出 1 条改进建议�?
            "格式：风�?: xxx / 建议: xxx\\n风险2: xxx / 建议: xxx。不超过 120 字�?
        )),
        HumanMessage(content=(
            f"PM 需求：\n{state['pm_output']}\n\n"
            f"架构方案：\n{state['arch_output']}"
        )),
    ])
    output = resp.content.strip()
    print(output)
    return {
        "review_output": output,
        "messages": [HumanMessage(content=f"[Review] {output}")],
    }


def summary_node(state: ProjectState) -> dict:
    """
    Summary Node �?汇总输出�?

    这个 Node 不调�?LLM，只是把三个 Agent 的输出格式化�?
    �?LangGraph 里，Node 不必�?LLM 调用——它可以是任�?Python 函数�?
    """
    print(f"\n{SEP2}")
    print("[汇总] 生成最终交付物...")
    report = (
        f"# �?Agent 协作输出报告\n\n"
        f"**需�?*：{state['task']}\n\n"
        f"## PM 需求分析\n{state['pm_output']}\n\n"
        f"## 技术方案\n{state['arch_output']}\n\n"
        f"## 风险评审\n{state['review_output']}\n"
    )
    print(report)
    return {"final_report": report}


# ================================================================
# 构建�?�?�?4 �?Node �?Edge 串成流水�?
# ================================================================

def build_pipeline() -> StateGraph:
    """
    构建�?Agent 协作图�?

    图结构：
      START �?pm_node �?arch_node �?review_node �?summary_node �?END

    为什么用图而不是直接顺序调用？
    1. 每个 Node 的职责显式声明，而不是埋在函数调用链�?
    2. 可以随时加条件边（如 review 不通过 �?重新�?arch 修改方案�?
    3. State 自动传递，不用手动�?pm_output 作为参数传给 arch_node
    4. 可以�?graph.stream() 逐步观察每个 Node 的输入输�?
    """
    graph = StateGraph(ProjectState)

    graph.add_node("pm",      pm_node)
    graph.add_node("arch",    arch_node)
    graph.add_node("review",  review_node)
    graph.add_node("summary", summary_node)

    graph.add_edge(START,    "pm")
    graph.add_edge("pm",     "arch")
    graph.add_edge("arch",   "review")
    graph.add_edge("review", "summary")
    graph.add_edge("summary", END)

    return graph.compile()


# ================================================================
# 运行演示
# ================================================================

def run_pipeline_demo() -> None:
    print(SEP)
    print("  Phase 3 / Unit 17 �?真实 LangGraph �?Agent 流水�?)
    print(SEP)

    task = "设计一个支�?10 万用户的企业内部知识库问答系�?
    print(f"\n需求：{task}")
    print(f"\n图结构：START �?PM �?Arch �?Review �?Summary �?END")
    print(f"（每个节点是一�?Agent，LangGraph 保证执行顺序�?State 传递）\n")

    pipeline = build_pipeline()

    # --- 方式 1：invoke 一次性运�?---
    print(f"{SEP2}")
    print("方式 1：pipeline.invoke() �?一次性运行到 END")
    print(SEP2)

    final_state = pipeline.invoke({
        "task": task,
        "pm_output": "",
        "arch_output": "",
        "review_output": "",
        "final_report": "",
        "messages": [],
    })

    print(f"\n[最终状态]\n  pm_output 长度    : {len(final_state['pm_output'])} 字符")
    print(f"  arch_output 长度  : {len(final_state['arch_output'])} 字符")
    print(f"  review_output 长度: {len(final_state['review_output'])} 字符")
    print(f"  final_report 长度 : {len(final_state['final_report'])} 字符")
    print(f"  messages 数量     : {len(final_state['messages'])} �?)

    # --- 保存报告 ---
    output_dir = ROOT / "projects" / "phase3-landing" / "unit17-advanced" / "data"
    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = output_dir / "multi_agent_pipeline_report.md"
    report_path.write_text(final_state["final_report"], encoding="utf-8")
    print(f"\n[OK] 报告已保�? {report_path.relative_to(ROOT)}")

    # --- 方式 2：stream 逐步观察 ---
    print(f"\n{SEP2}")
    print("方式 2：pipeline.stream() �?�?Node 观察执行过程")
    print(SEP2)
    print("（这�?Phase 2 Unit 11 �?react_agent_real.py 里的 graph.stream() 完全相同）\n")

    # �?stream 重跑，观察每�?event 包含哪个 Node 的输�?
    event_count = 0
    for event in pipeline.stream({
        "task": "用一句话：RAG �?Fine-tuning 怎么�?,
        "pm_output": "", "arch_output": "", "review_output": "",
        "final_report": "", "messages": [],
    }):
        event_count += 1
        node_name = list(event.keys())[0]  # event key 就是 Node �?
        state_keys = [k for k, v in event[node_name].items() if v]
        print(f"  Event {event_count}: Node={node_name:10s} | 更新�?state 字段: {state_keys}")

    print(f"\n  共产�?{event_count} �?event（每�?Node 执行一次产生一�?event�?)

    print(f"\n{SEP}")
    print("  [DONE] 真实 LangGraph �?Agent 流水线演示完�?)
    print(f"\n  学习要点总结�?)
    print(f"  1. State 是共享账�?�?任意 Node 都能读所有已有字段，无需手动传参")
    print(f"  2. Node = Python 函数 �?不一定是 LLM，可以是任意逻辑")
    print(f"  3. Edge 声明执行顺序 �?�?for 循环更清晰，扩展时只加边不改函数")
    print(f"  4. stream() 让你看到每步 �?调试/观察 Agent 状态变化的关键工具")
    print(SEP)


if __name__ == "__main__":
    run_pipeline_demo()
