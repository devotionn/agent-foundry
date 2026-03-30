"""
Phase 3 / Unit 17 ？进阶方向选择
=====================================
覆盖 AI Agent 开发进阶核心主题：
  1. MCP 协议模拟    ？Model Context Protocol 服务？客户端交互实。"
  2. ？Agent 协作   ？PM + 架构？+ 评审三角色流水线（顺？LLM 调用演示版）
  3. 框架横向选型    ？LangGraph / AutoGen / CrewAI 对比分析
  4. 企业级健壮？   ？重试/超时/成本追踪/降级策略
  5. 完整交付物生？ ？技术选型报告 + 部署方案 + 成本估算

？advanced_topics_real.py 的关系：
  本文件（advanced_topics.py）：5 个独立概念演示，Demo 2 用顺？LLM 调用展示？Agent 思想
  advanced_topics_real.py     ：把 Demo 2 的多 Agent 用真？LangGraph StateGraph 实现。"
                                展示图编？vs 顺序调用的工程差。"

建议顺序：先跑本文件理解概念，再？advanced_topics_real.py 理解图编排。"

运行：python advanced_topics.py
"""

import asyncio
import json
import os
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

ROOT_DIR = Path(__file__).parent.parent.parent.parent
load_dotenv(dotenv_path=ROOT_DIR / ".env")

llm = ChatOpenAI(
    model=os.getenv("DEFAULT_MODEL", "qwen3-coder-plus"),
    api_key=os.getenv("DASHSCOPE_API_KEY"),
    base_url=os.getenv("BASE_URL"),
    temperature=0.3,
    max_tokens=600,
    model_kwargs={"extra_body": {"enable_thinking": False}},
)

SEP = "=" * 62
SEP2 = "-" * 40


def banner(title: str) -> None:
    print(f"\n{SEP}")
    print(f"  {title}")
    print(SEP)


# ================================================================
# Demo 1: MCP 协议模拟
# ================================================================

class MCPTool:
    """单个 MCP 工具的描述与实现。"""
    def __init__(self, name: str, description: str, input_schema: dict, handler: Callable):
        self.name = name
        self.description = description
        self.input_schema = input_schema
        self.handler = handler


class MCPServer:
    """
    MCP Server ？？负责注册工具并响应协议消息。"

    协议格式（简化版）?
        请求: {"method": "tools/list" | "tools/call", "params": {...}, "id": int}
        响应: {"result": {...}, "id": int}
    """

    def __init__(self, name: str):
        self.name = name
        self._tools: Dict[str, MCPTool] = {}

    def register(self, tool: MCPTool) -> None:
        self._tools[tool.name] = tool

    def handle(self, request: dict) -> dict:
        method = request.get("method")
        req_id = request.get("id", 0)

        if method == "tools/list":
            return {
                "result": {
                    "tools": [
                        {
                            "name": t.name,
                            "description": t.description,
                            "inputSchema": t.input_schema,
                        }
                        for t in self._tools.values()
                    ]
                },
                "id": req_id,
            }

        if method == "tools/call":
            params = request.get("params", {})
            tool_name = params.get("name")
            arguments = params.get("arguments", {})

            if tool_name not in self._tools:
                return {"error": {"code": -32601, "message": f"Tool '{tool_name}' not found"}, "id": req_id}

            try:
                result = self._tools[tool_name].handler(**arguments)
                return {"result": {"content": [{"type": "text", "text": str(result)}]}, "id": req_id}
            except Exception as e:
                return {"error": {"code": -32000, "message": str(e)}, "id": req_id}

        return {"error": {"code": -32601, "message": f"Method '{method}' not found"}, "id": req_id}


class MCPClient:
    """
    MCP Client ？？发现并调？Server 暴露的工具。"
    （生产中通过 stdio/SSE 传输，这里用直连模拟）?
    """

    def __init__(self, server: MCPServer):
        self._server = server
        self._req_id = 0

    def _call(self, method: str, params: dict = {}) -> dict:
        self._req_id += 1
        response = self._server.handle({"method": method, "params": params, "id": self._req_id})
        if "error" in response:
            raise RuntimeError(response["error"]["message"])
        return response["result"]

    def list_tools(self) -> List[dict]:
        return self._call("tools/list")["tools"]

    def call_tool(self, name: str, **kwargs) -> str:
        result = self._call("tools/call", {"name": name, "arguments": kwargs})
        return result["content"][0]["text"]


def demo1_mcp_protocol():
    banner("Demo 1: MCP 协议模拟 (Model Context Protocol)")

    # ----------- 构建工具函数 ----------
    def get_weather(city: str) -> str:
        fake_data = {"北京": "？18°C", "上海": "多云 22°C", "深圳": "阵雨 28°C"}
        return fake_data.get(city, f"{city}: 数据暂无")

    def calculate(expression: str) -> str:
        try:
            result = eval(expression, {"__builtins__": {}})
            return f"{expression} = {result}"
        except Exception as e:
            return f"计算错误: {e}"

    def search_kb(query: str, top_k: int = 2) -> str:
        corpus = [
            "LangGraph 是基？LangChain 的有状？Agent 框架，使？StateGraph 建模工作流。",
            "RAG 全称 Retrieval-Augmented Generation，先检索再生成，减少幻觉。",
            "ChromaDB 是开源向量数据库，支持嵌入存储和相似度检索。",
            "MCP ？Model Context Protocol 的缩写，？Anthropic 提出的工具调用标准。",
        ]
        hits = [s for s in corpus if any(w in s for w in query.split())]
        return "\n".join(hits[:top_k]) if hits else "未找到相关内。"

    # ----------- 注册？MCP Server ----------
    server = MCPServer(name="星智工具服务")
    server.register(MCPTool(
        name="get_weather",
        description="查询城市天气",
        input_schema={"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]},
        handler=get_weather,
    ))
    server.register(MCPTool(
        name="calculate",
        description="计算数学表达。",
        input_schema={"type": "object", "properties": {"expression": {"type": "string"}}, "required": ["expression"]},
        handler=calculate,
    ))
    server.register(MCPTool(
        name="search_kb",
        description="搜索本地知识。",
        input_schema={
            "type": "object",
            "properties": {"query": {"type": "string"}, "top_k": {"type": "integer"}},
            "required": ["query"],
        },
        handler=search_kb,
    ))

    # ----------- 客户端交？----------
    client = MCPClient(server)

    print("\n[tools/list] 客户端发现可用工？")
    tools = client.list_tools()
    for t in tools:
        print(f"  - {t['name']}: {t['description']}")

    print(f"\n[tools/call] 调用 get_weather(city='上海'):")
    result = client.call_tool("get_weather", city="上海")
    print(f"  结果: {result}")

    print(f"\n[tools/call] 调用 calculate(expression='(100 + 50) * 2'):")
    result = client.call_tool("calculate", expression="(100 + 50) * 2")
    print(f"  结果: {result}")

    print(f"\n[tools/call] 调用 search_kb(query='RAG LangGraph'):")
    result = client.call_tool("search_kb", query="RAG LangGraph")
    print(f"  结果:\n{result}")

    print(f"\n{SEP2}")
    print("[MCP vs Function Calling 对比]")
    print("  Function Calling : 工具定义 + LLM 决策合并在一？API 请求。")
    print("  MCP              : 工具注册在独？Server，Client 通过协议动态发。")
    print("  MCP 优势          : 工具可跨模型共享，标准化传输（stdio/SSE），热插。")
    print("[OK] Demo 1 通过")


# ================================================================
# Demo 2: ？Agent 协作系统
# ================================================================

def demo2_multi_agent():
    banner("Demo 2: ？Agent 协作 (PM + 架构？+ 评审)")

    task = "设计一个支？10 万用户的企业内部知识库问答系。"

    print(f"\n需？ {task}\n")

    # --- PM Agent ---
    print("[PM Agent] 进行需求分？..")
    pm_response = llm.invoke([
        SystemMessage(content=(
            "你是一？AI 产品经理。你的职责是将模糊需求拆解为清晰的功能列表和验收标准。"
            "用简洁的条目格式输出，不超过 150 字。"
        )),
        HumanMessage(content=f"需？ {task}")
    ])
    pm_output = pm_response.content.strip()
    print(pm_output)

    # --- 架构？Agent ---
    print(f"\n{SEP2}")
    print("[架构？Agent] 设计技术方？..")
    arch_response = llm.invoke([
        SystemMessage(content=(
            "你是一？AI 系统架构师。根？PM 需求输出，给出关键技术选型和分层架构设计。"
            "重点说明：向量数据库、LangGraph、部署方案。不超过 200 字。"
        )),
        HumanMessage(content=f"PM 需求分？\n{pm_output}")
    ])
    arch_output = arch_response.content.strip()
    print(arch_output)

    # --- 评审 Agent ---
    print(f"\n{SEP2}")
    print("[评审 Agent] 进行技术方案评？..")
    review_response = llm.invoke([
        SystemMessage(content=(
            "你是一名资深技术负责人。对架构方案进行评审，指？1-2 个潜在风险点。"
            "并给出改进建议。不超过 150 字。"
        )),
        HumanMessage(content=f"架构方案:\n{arch_output}")
    ])
    print(review_response.content.strip())

    print(f"\n[OK] Demo 2 通过 ？？Agent 流水线协作完。")


# ================================================================
# Demo 3: Agent 框架横向选型分析
# ================================================================

FRAMEWORKS = {
    "LangGraph": {
        "核心理念": "StateGraph 有状态工作流，节？+ 边显式定义流。",
        "适合场景": "需要精确控制流程的生产 Agent、条件分支复杂的工作。",
        "学习曲线": 3,   # 1=简？5=困难
        "生产稳定性": 5,
        "中文资料": 4,
        "社区活跃性": 5,
    },
    "AutoGen": {
        "核心理念": "对话驱动的多 Agent 框架，Agent 之间直接发消息协。",
        "适合场景": "代码生成、多角色辩论、自动化任务研究",
        "学习曲线": 2,
        "生产稳定性": 3,
        "中文资料": 3,
        "社区活跃性": 4,
    },
    "CrewAI": {
        "核心理念": "面向角色的多 Agent 团队，定？Crew/Task/Agent 三层结构",
        "适合场景": "快速原型、内容生产流水线、角色分工明确的任务",
        "学习曲线": 1,
        "生产稳定性": 3,
        "中文资料": 3,
        "社区活跃性": 4,
    },
    "Agno": {
        "核心理念": "轻量多模？Agent 框架（原 phidata），内置 storage/memory/knowledge",
        "适合场景": "快速搭建带存储？Agent、多模态应。",
        "学习曲线": 2,
        "生产稳定性": 3,
        "中文资料": 2,
        "社区活跃性": 3,
    },
}


def demo3_framework_comparison():
    banner("Demo 3: Agent 框架横向选型")

    print("\n[指标说明] 1=？？ 5=？易\n")
    header = f"{'框架':<12} {'学习曲线':>8} {'生产稳定':>8} {'中文资料':>8} {'社区活跃':>8}"
    print(header)
    print("-" * len(header))

    for name, info in FRAMEWORKS.items():
        row = (
            f"{name:<12}"
            f"{info['学习曲线']:>8}"
            f"{info['生产稳定性']:>8}"
            f"{info['中文资料']:>8}"
            f"{info['社区活跃性']:>8}"
        )
        print(row)

    print(f"\n{SEP2}")

    framework_summary = "\n".join(
        f"{name}: {info['核心理念']} | 适合: {info['适合场景']}"
        for name, info in FRAMEWORKS.items()
    )

    print("\n[LLM 选型建议]")
    advice = llm.invoke([
        SystemMessage(content=(
            "你是一名有丰富经验？AI 架构师。根据以下框架信息，"
            "针对'国内初级 AI 工程师求？？中小企业 Agent 落地'两个场景。"
            "各推荐一个最合适的框架，并说明理由。不超过 150 字。"
        )),
        HumanMessage(content=f"框架信息:\n{framework_summary}")
    ])
    print(advice.content.strip())
    print("\n[OK] Demo 3 通过")


# ================================================================
# Demo 4: 企业级健壮性设。"
# ================================================================

@dataclass
class CostTracker:
    """Token 成本追踪器。"""
    model: str = "qwen3-coder-plus"
    input_tokens: int = 0
    output_tokens: int = 0
    # 参考价？(？？token)，实际以官网为准
    input_price_per_1k: float = 0.002
    output_price_per_1k: float = 0.006
    calls: int = 0

    def record(self, response) -> None:
        usage = getattr(response, "usage_metadata", None)
        if usage:
            self.input_tokens += usage.get("input_tokens", 0)
            self.output_tokens += usage.get("output_tokens", 0)
        self.calls += 1

    @property
    def estimated_cost_cny(self) -> float:
        return (
            self.input_tokens / 1000 * self.input_price_per_1k
            + self.output_tokens / 1000 * self.output_price_per_1k
        )

    def report(self) -> str:
        return (
            f"调用次数: {self.calls}  |  "
            f"输入: {self.input_tokens} tokens  |  "
            f"输出: {self.output_tokens} tokens  |  "
            f"估算费用: {self.estimated_cost_cny:.4f} 元"
        )


def with_retry(func: Callable, max_attempts: int = 3, base_delay: float = 1.0):
    """带指数退避的重试装饰器（函数版）。"""
    def wrapper(*args, **kwargs):
        last_error = None
        for attempt in range(1, max_attempts + 1):
            try:
                return func(*args, **kwargs)
            except Exception as e:
                last_error = e
                if attempt < max_attempts:
                    delay = base_delay * (2 ** (attempt - 1))
                    print(f"  [RETRY] ？{attempt} 次失？ {e}，{delay:.1f}s 后重？..")
                    time.sleep(delay)
        raise RuntimeError(f"重试 {max_attempts} 次后仍失？ {last_error}")
    return wrapper


def demo4_enterprise_robustness():
    banner("Demo 4: 企业级健壮性设。")

    tracker = CostTracker()

    # --- 4.1 成本追踪 ---
    print("\n[4.1 成本追踪]")
    questions = [
        "LangGraph ？LangChain 的关系是什么？",
        "RAG ？Fine-tuning 如何选择。",
    ]
    for q in questions:
        resp = llm.invoke([HumanMessage(content=q)])
        tracker.record(resp)
        print(f"  Q: {q}")
        print(f"  A: {resp.content[:80].strip()}...")

    print(f"\n  {tracker.report()}")

    # --- 4.2 重试机制 ---
    print(f"\n{SEP2}")
    print("\n[4.2 重试机制 ？模拟不稳定调用]")

    call_count = [0]

    def flaky_call(prompt: str) -> str:
        call_count[0] += 1
        if call_count[0] < 3:
            raise ConnectionError("模拟网络抖动")
        resp = llm.invoke([HumanMessage(content=prompt)])
        return resp.content[:60].strip()

    robust_call = with_retry(flaky_call, max_attempts=3, base_delay=0.2)
    try:
        result = robust_call("用一句话解释什么是 Agent")
        print(f"  最终结？ {result}...")
        print(f"  共尝？ {call_count[0]} 。")
    except RuntimeError as e:
        print(f"  [FAIL] {e}")

    # --- 4.3 降级策略 ---
    print(f"\n{SEP2}")
    print("\n[4.3 降级策略 ？LLM 失败时回退规则引擎]")

    FALLBACK_ANSWERS = {
        "langchain": "LangChain ？LLM 应用开发框架，提供 LCEL 管道、Memory 等核心组件。",
        "rag": "RAG (Retrieval-Augmented Generation) 先检索文档再生成答案，减少幻觉。",
        "langgraph": "LangGraph 是基？LangChain 的有状？Agent 编排框架，使用图结构定义流程。",
    }

    def rule_engine_fallback(query: str) -> str:
        for keyword, answer in FALLBACK_ANSWERS.items():
            if keyword in query.lower():
                return f"[降级规则引擎] {answer}"
        return "[降级规则引擎] 抱歉，暂无该问题的缓存答案，请稍后重试。"

    def smart_answer(query: str, force_fallback: bool = False) -> str:
        if force_fallback:
            raise RuntimeError("模拟 LLM 服务不可。")
        resp = llm.invoke([HumanMessage(content=query)])
        tracker.record(resp)
        return resp.content[:80].strip()

    test_queries = [
        ("LangGraph 是什么？", True),   # 强制触发降级
        ("RAG 是什么？", False),          # 正常调用
    ]

    for query, force_fallback in test_queries:
        try:
            answer = smart_answer(query, force_fallback=force_fallback)
            print(f"  [LLM] {query}")
            print(f"        {answer}...")
        except RuntimeError:
            answer = rule_engine_fallback(query)
            print(f"  [降级] {query}")
            print(f"         {answer}")

    print(f"\n  最终成本统？ {tracker.report()}")
    print("\n[OK] Demo 4 通过")


# ================================================================
# Demo 5: 完整技术选型报告生成
# ================================================================

PROJECT_BRIEF = """
项目: 企业内部技术知识库问答系统
规模: 5000 名工程师、文？50 万字、日均查？3000 。"
要求: 
  - 回答准确？> 85%
  - 响应时间 < 3 。"
  - 支持部门级权限隔。"
  - 成本可控（月预算 < 5000 元）
"""


def demo5_delivery_report():
    banner("Demo 5: 完整技术选型报告生成")

    print(f"\n项目简？\n{PROJECT_BRIEF}")

    # --- 技术选型 ---
    print("[LLM] 生成技术选型方案...")
    selection = llm.invoke([
        SystemMessage(content=(
            "你是 AI 系统架构师。针对给定项目，输出结构化技术选型：\n"
            "1. 向量数据库选型及理由\n"
            "2. Agent 框架选型及理由\n"
            "3. 嵌入模型方案\n"
            "4. 检索策略（chunk_size / top_k / MMR）\n"
            "每项不超？30 字，简洁专业。"
        )),
        HumanMessage(content=f"项目需？\n{PROJECT_BRIEF}")
    ])
    print(selection.content.strip())

    # --- 部署方案 ---
    print(f"\n{SEP2}")
    print("[LLM] 生成部署方案...")
    deployment = llm.invoke([
        SystemMessage(content=(
            "你是 DevOps 工程师。针对给定项目，输出简洁部署方案：\n"
            "1. 推荐部署架构（单？集群）\n"
            "2. 容器化方案（Docker Compose 关键服务）\n"
            "3. 监控指标？ 个关键指标）\n"
            "不超？150 字。"
        )),
        HumanMessage(content=f"项目需？\n{PROJECT_BRIEF}")
    ])
    print(deployment.content.strip())

    # --- 成本估算 ---
    print(f"\n{SEP2}")
    print("[本地计算] 月度成本估算:")

    daily_queries = 3000
    avg_input_tokens = 800    # 系统提示 + 检索上下文 + 用户问题
    avg_output_tokens = 300   # 回答
    input_price = 0.002       # ？千token (qwen3-coder-plus 参。"
    output_price = 0.006

    monthly_queries = daily_queries * 30
    monthly_input  = monthly_queries * avg_input_tokens / 1000 * input_price
    monthly_output = monthly_queries * avg_output_tokens / 1000 * output_price
    total_llm_cost = monthly_input + monthly_output

    print(f"  月均查询？   : {monthly_queries:,} 。")
    print(f"  平均输入 token: {avg_input_tokens} / 。")
    print(f"  平均输出 token: {avg_output_tokens} / 。")
    print(f"  LLM 月费？   : {total_llm_cost:.0f} 。")
    print(f"  服务器建？   : 4C8G (ChromaDB + API 服务) ~300 ？。")
    print(f"  预估总月？   : {total_llm_cost + 300:.0f} ？ (预算 5000 ？ 余量充足)")

    # --- 保存报告 ---
    output_dir = ROOT_DIR / "projects" / "phase3-landing" / "unit17-advanced" / "data"
    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = output_dir / "tech_selection_report.md"

    report = f"""# 技术选型报告

## 项目概况
{PROJECT_BRIEF.strip()}

## 技术选型
{selection.content.strip()}

## 部署方案
{deployment.content.strip()}

## 月度成本估算
| 项目 | 数？|
|------|------|
| 月均查询？| {monthly_queries:,} ？|
| LLM 月费 | {total_llm_cost:.0f} ？|
| 服务器费 | ~300 ？？|
| 预估总月？| {total_llm_cost + 300:.0f} ？|
| 预算余量 | {5000 - total_llm_cost - 300:.0f} ？|
"""
    report_path.write_text(report, encoding="utf-8")
    print(f"\n  报告已保？ {report_path.relative_to(ROOT_DIR)}")
    print("\n[OK] Demo 5 通过")


# ================================================================
# 主程。"
# ================================================================

def main():
    print(SEP)
    print("  Phase 3 / Unit 17 ？进阶方向选择")
    print("  MCP 协议 | ？Agent | 框架选型 | 健壮？| 交付。")
    print("  （概念演示版 ？真实 StateGraph 版见 advanced_topics_real.py。")
    print(SEP)

    demo1_mcp_protocol()
    demo2_multi_agent()
    demo3_framework_comparison()
    demo4_enterprise_robustness()
    demo5_delivery_report()

    print(f"\n{SEP}")
    print("  [DONE] Unit 17 全部完成 ？5/5 演示通过")
    print("  [NEXT] 运行 advanced_topics_real.py 查看真实 LangGraph StateGraph ？Agent 。")
    print(SEP)


if __name__ == "__main__":
    main()
