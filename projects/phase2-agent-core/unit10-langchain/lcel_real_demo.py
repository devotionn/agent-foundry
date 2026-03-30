"""
Phase 2 / Unit 10 — 真实 LangChain + DashScope API Demo（lcel_real_demo.py）
=============================================================================
教学轨道：真实链路轨

这个脚本是 Unit 10 的第三层：用真实的 ChatOpenAI 调用 DashScope API。

学习目标：
    1. 理解如何把 Phase 1 的手写调用方式迁移到 LangChain LCEL
    2. 亲手跑一次真实的 ChatOpenAI | prompt | parser 链路
    3. 体会 LCEL 的流式输出、并行链路、Pydantic 结构化输出

前提：
    - .env 文件已配置 DASHSCOPE_API_KEY / BASE_URL / DEFAULT_MODEL
    - requirements/phase2.txt 已安装（langchain_core, langchain_openai 等）

运行命令（在仓库根目录）：
    cd d:\\code\\my-first-agent
    .venv\\Scripts\\python.exe projects/phase2-agent-core/unit10-langchain/lcel_real_demo.py

注意事项：
    - 这个脚本 import 阶段不会检查 API Key（不会因为没有 Key 就退出）
    - 只有在调用 main() / run_all_demos() 时才会真正连接 API
    - 任何纯构建函数（build_simple_chain, build_stream_chain 等）
      可以在没有 API Key 的情况下 import 和测试

设计原则：
    import-safe：任何模块级代码不产生副作用，不做网络请求
    lazy-init：API client 在 main() 调用时才初始化
    testable: 构建函数可离线测试（mock LLM）
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

# 把 Unit 10 目录加入 sys.path，使 unit10_shared 可被 import
_UNIT10_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _UNIT10_DIR.parents[2]
if str(_UNIT10_DIR) not in sys.path:
    sys.path.insert(0, str(_UNIT10_DIR))

load_dotenv(_REPO_ROOT / ".env")

# langchain 相关 import（框架 import，不做 API 调用）
from langchain_core.output_parsers import JsonOutputParser, StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableParallel

from unit10_shared import (
    build_chain_result,
    build_contract_prompt,
    load_prompt_cases,
    render_chain_result,
    validate_study_card,
)

# ================================================================
# 模型初始化（懒初始化，只在 main() 里调用）
# ================================================================

def _make_llm():
    """
    创建 ChatOpenAI 实例（对接 DashScope OpenAI 兼容接口）。

    这个函数封装成独立函数是为了方便在每个演示里独立调用，
    同时也让测试可以 mock 这个函数，不需要真实 API Key。

    对比 Phase 1：
        Phase 1：client = OpenAI(api_key=..., base_url=...)
        Phase 2：llm = ChatOpenAI(model=..., base_url=..., api_key=...)
        两者本质相同，LangChain 只是把这个 client 规范化成了 Runnable 接口。

    三个关键参数：
        model      — 使用的模型名，从 .env 里读
        base_url   — DashScope 的 OpenAI 兼容 endpoint
        api_key    — 你的 DashScope API Key
        extra_body — DashScope 特有参数，关闭 thinking 模式（避免多余的 <think> 标签）
    """
    from langchain_openai import ChatOpenAI

    return ChatOpenAI(
        model=os.getenv("DEFAULT_MODEL", "qwen-plus"),
        base_url=os.getenv("BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1"),
        api_key=os.getenv("DASHSCOPE_API_KEY", ""),
        temperature=0.4,
        max_tokens=700,
        extra_body={"enable_thinking": False},
    )


# ================================================================
# 演示 1：最小 LCEL 链路（invoke）
# 学习点：ChatPromptTemplate | ChatOpenAI | StrOutputParser 的完整调用
# ================================================================

def build_simple_chain(llm):
    """
    构建最小 LCEL 链路。

    链路：ChatPromptTemplate | ChatOpenAI | StrOutputParser

    数据流：
        {"concept": "..."} -> 渲染成 [SystemMessage, HumanMessage]
                           -> ChatOpenAI（LLM 调用）-> AIMessage
                           -> StrOutputParser -> 字符串

    对比 Phase 1 手写版：
        Phase 1：
            prompt = f"你是 AI 教学助手...\\n请用一句话解释 {concept}"
            response = client.chat.completions.create(messages=[{"role": "user", ...}])
            answer = response.choices[0].message.content
        Phase 2：
            answer = chain.invoke({"concept": "LCEL(LangChain 管道表达式)"})
        区别：Phase 2 把三步封成一条链，统一接口，可以换任何一步而不改其他
    """
    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", "你是一位耐心的 AI 教学助手，回答要简洁直接，不超过 3 句话。"),
            ("human", "请用一句话解释什么是 {concept}，然后给出一个不超过 5 行的代码示例。"),
        ]
    )
    parser = StrOutputParser()
    return prompt | llm | parser


# ================================================================
# 演示 2：LCEL 流式输出
# 学习点：chain.stream() 逐 token 打印，和 Phase 1 的 stream=True 对比
# ================================================================

def build_stream_chain(llm):
    """
    构建流式输出链路。

    和 build_simple_chain 用完全相同的链定义，
    只是调用方式从 .invoke() 换成 .stream()。

    对比 Phase 1：
        Phase 1：client.chat.completions.create(..., stream=True) -> for chunk in response: ...
        Phase 2：for chunk in chain.stream({"topic": "..."}): print(chunk, end="")
        相似点：都是逐 token 返回
        区别：LCEL 的 stream 在复杂链路里更容易组合（比如并行链路的流式输出）
    """
    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", "你是一位 AI 课程导师，解释要深入浅出。"),
            ("human", "请详细解释 {topic} 的核心概念，并说明为什么学完 Phase 1 之后要学它。"),
        ]
    )
    parser = StrOutputParser()
    return prompt | llm | parser


# ================================================================
# 演示 3：并行链路（RunnableParallel）
# 学习点：和 asyncio.gather 的类比与区别
# ================================================================

def build_parallel_chain(llm):
    """
    构建并行链路（RunnableParallel）。

    对比 Phase 1 的 asyncio.gather：
        Phase 1：
            results = await asyncio.gather(
                call_llm("定义 LCEL"),
                call_llm("解释 LCEL 的优势"),
            )
        Phase 2：
            parallel_chain = RunnableParallel({"definition": chain_a, "benefits": chain_b})
            result = parallel_chain.invoke({"topic": "LCEL"})
            # result = {"definition": "...", "benefits": "..."}
        相似点：都并行执行多个 LLM 调用
        区别：RunnableParallel 抽象层级更高，每个子链可以是任意 Runnable 组合，
             不需要手写 async def + gather
    """
    definition_chain = build_simple_chain(llm)
    benefit_chain = build_stream_chain(llm)

    prompt_def = ChatPromptTemplate.from_messages([
        ("system", "你是 AI 教学助手，给出精简定义。"),
        ("human", "一句话定义：{topic}"),
    ])
    prompt_ben = ChatPromptTemplate.from_messages([
        ("system", "你是 AI 教学助手，解释优势。"),
        ("human", "列出 {topic} 的 3 个核心优势，每条不超过 15 字。"),
    ])
    parser = StrOutputParser()

    return RunnableParallel(
        {
            "definition": prompt_def | llm | parser,
            "benefits": prompt_ben | llm | parser,
        }
    )


# ================================================================
# 演示 4：JSON 结构化输出 + 业务校验
# 学习点：JsonOutputParser 只解析语法，validate_study_card 负责业务合法性
# ================================================================

def build_json_chain(llm):
    """
    构建 JSON 结构化输出链路。

    链路：ChatPromptTemplate | ChatOpenAI | JsonOutputParser

    教学关键：
        JsonOutputParser 做的事：
            - 去掉 Markdown 代码块（```json...```）
            - json.loads() 转 dict
        JsonOutputParser 不做的事：
            - 不校验字段是否存在
            - 不校验字段值是否合法
        所以 JsonOutputParser 输出后还需要 validate_study_card() 做业务校验。
    """
    from langchain_core.output_parsers import JsonOutputParser

    contract = build_contract_prompt()
    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", f"你是 AI 教学助手。{contract}"),
            ("human", "请生成一张关于 {{concept}} 的学习卡片。"),
        ]
    )
    parser = JsonOutputParser()
    return prompt | llm | parser


# ================================================================
# 主入口：顺序运行所有演示
# ================================================================

def run_all_demos() -> None:
    """
    顺序运行四个演示。

    注意：只有在这个函数里才真正初始化 LLM 和调用 API。
    import 这个文件不会触发任何网络请求。
    """
    # 环境检查（在这里，不在模块级）
    api_key = os.getenv("DASHSCOPE_API_KEY", "")
    if not api_key or api_key == "test-key":
        print("[ERROR] DASHSCOPE_API_KEY 未配置或为测试值")
        print("  请在 .env 文件里设置 DASHSCOPE_API_KEY")
        print("  然后重新运行这个脚本")
        return

    llm = _make_llm()
    cases = load_prompt_cases()
    case = cases[0]

    # 演示 1：invoke（同步等待完整响应）
    print("=" * 60)
    print("演示 1：最小 LCEL 链路（invoke）")
    print("=" * 60)
    chain1 = build_simple_chain(llm)
    concept = "LCEL（LangChain 管道表达式）"
    result1 = chain1.invoke({"concept": concept})
    print(f"\n输入：concept = '{concept}'")
    print(f"\n输出：\n{result1}")
    print("\n[对比 Phase 1 手写版]")
    print("  Phase 1：prompt = f-string -> client.create() -> .content")
    print("  Phase 2：chain.invoke({'concept': ...}) -> 字符串")
    print("  区别：Phase 2 把三步封成一条链，统一接口、可组合")

    # 演示 2：stream（流式输出）
    print("\n" + "=" * 60)
    print("演示 2：LCEL 流式输出（stream）")
    print("=" * 60)
    chain2 = build_stream_chain(llm)
    topic = "Runnable 接口"
    print(f"\n输入：topic = '{topic}'")
    print("\n流式输出（逐 token）：")
    for chunk in chain2.stream({"topic": topic}):
        print(chunk, end="", flush=True)
    print()
    print("\n[对比 Phase 1 手写版]")
    print("  Phase 1：client.create(..., stream=True) -> for chunk in response")
    print("  Phase 2：for chunk in chain.stream({'topic': ...})")
    print("  相似：都是逐 token 返回")
    print("  区别：LCEL 在复杂链路里更容易组合并发流式输出")

    # 演示 3：并行链路
    print("\n" + "=" * 60)
    print("演示 3：并行链路（RunnableParallel）")
    print("=" * 60)
    parallel_chain = build_parallel_chain(llm)
    topic3 = "LCEL 管道"
    print(f"\n输入：topic = '{topic3}'")
    print("并行运行两条子链（definition + benefits）...")
    result3 = parallel_chain.invoke({"topic": topic3})
    print(f"\n[definition]：{result3.get('definition', '')[:100]}")
    print(f"\n[benefits]：{result3.get('benefits', '')[:200]}")
    print("\n[对比 Phase 1 手写版]")
    print("  Phase 1：await asyncio.gather(call_a(...), call_b(...))")
    print("  Phase 2：RunnableParallel({'a': chain_a, 'b': chain_b}).invoke()")
    print("  区别：抽象层级更高，声明式，每条子链可以是任意 Runnable 组合")

    # 演示 4：JSON 结构化输出
    print("\n" + "=" * 60)
    print("演示 4：JSON 结构化输出 + 业务校验")
    print("=" * 60)
    json_chain = build_json_chain(llm)
    concept4 = "OutputParser"
    print(f"\n输入：concept = '{concept4}'")
    parsed = json_chain.invoke({"concept": concept4})
    print(f"\n[JsonOutputParser 输出]（dict）：")
    print(json.dumps(parsed, ensure_ascii=False, indent=2))

    # 业务校验层
    result4 = build_chain_result("demo4", concept4, parsed)
    print("\n[业务校验结果]：")
    for line in render_chain_result(result4):
        print(f"  {line}")
    print("\n教学要点：")
    print("  JsonOutputParser 负责 JSON 解析（语法层）")
    print("  validate_study_card 负责字段完整性（业务层）")
    print("  两者职责严格分离 —— 这就是 structured-output.md 里讲的四层管线")

    print("\n" + "=" * 60)
    print("全部演示完成")
    print("=" * 60)


def main() -> None:
    run_all_demos()


if __name__ == "__main__":
    main()
