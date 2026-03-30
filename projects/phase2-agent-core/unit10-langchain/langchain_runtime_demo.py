"""
Phase 2 / Unit 10 — LangChain 离线 Runtime Demo（langchain_runtime_demo.py）
=============================================================================
教学轨道：离线框架轨

这个脚本是 Unit 10 真正 import langchain_core 的第一个脚本。

为什么这个脚本必须真的 import langchain_core？
    lcel_migration.py 建立了概念映射（不需要框架）。
    这个脚本的目标是：让你亲眼看到 LCEL 管道在运行时是怎么工作的。
    用真正的 ChatPromptTemplate / RunnableLambda / JsonOutputParser，
    但 fake_model 返回硬编码输出 —— 不需要 API Key，完全离线。

三组件：
    1. ChatPromptTemplate  — 对应 Phase 1 的 render_handwritten_prompt()
    2. RunnableLambda(fake_model) — 对应 Phase 1 的 client.chat.completions.create()
    3. JsonOutputParser    — 对应 Phase 1 的 extract_json_object() + json.loads()

为什么用 fake_model 而不是真实 ChatOpenAI？
    这一步的教学目标是"看清楚链路各阶段的数据流变化"，不是"验证模型效果"。
    fake_model 让你 100% 离线运行，还可以精确控制每个输入对应什么输出，
    方便在课堂或 CI 里演示。

唯一职责：
    真实框架 + fake model 的离线 LCEL 链路演示。
    从 unit10_shared 复用 build_fake_model_output() 和校验逻辑。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# 把 Unit 10 目录加入 sys.path，使 unit10_shared 可被 import
_UNIT10_DIR = Path(__file__).resolve().parent
if str(_UNIT10_DIR) not in sys.path:
    sys.path.insert(0, str(_UNIT10_DIR))

# langchain_core 必须安装（requirements/phase2.txt）
from langchain_core.output_parsers import JsonOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableLambda

from unit10_shared import (
    build_chain_result,
    build_fake_model_output,
    load_prompt_cases,
    render_chain_result,
    validate_study_card,
)


def build_runtime_chain():
    """
    构建 LCEL runtime chain（fake model，离线）。

    链路：ChatPromptTemplate | RunnableLambda(fake_model) | JsonOutputParser

    数据流：
        dict (case) -> ChatPromptTemplate.invoke()
                    -> ChatPromptValue [SystemMessage + HumanMessage]
                    -> fake_model(prompt_value)
                    -> JSON 字符串 (AIMessage 等价)
                    -> JsonOutputParser.invoke()
                    -> dict (parsed payload)

    教学关键：
        - ChatPromptTemplate 对应 Phase 1 的 render_handwritten_prompt()
        - RunnableLambda 把任何函数变成 Runnable（实现 .invoke() 接口）
        - | 运算符串联三个 Runnable —— 这就是 LCEL 的核心
        - JsonOutputParser 对应 Phase 1 的 json.loads()（含 Markdown 清洗）
    """
    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", "你是一位耐心的 AI 教学助手，面向{audience}，风格：{style}。"),
            (
                "human",
                "主题：{topic}\n目标：{goal}\n"
                "请以 JSON 格式输出一个学习卡片，包含以下字段：\n"
                "concept, why_it_exists, phase1_handwritten_version, "
                "langchain_version, pitfall。",
            ),
        ]
    )
    parser = JsonOutputParser()

    def fake_model(prompt_value) -> str:
        """
        Fake model：从 ChatPromptValue 中提取 topic，返回 fake JSON 字符串。

        这个函数模拟了 ChatOpenAI.invoke(prompt_value) 的行为，
        但直接返回硬编码的 JSON 字符串，不需要 API Key。

        在真实链路（lcel_real_demo.py）里，这里换成：
            ChatOpenAI(model=..., base_url=..., api_key=...)
        参数和返回值接口完全一样，只需要换这一个 Runnable。
        """
        messages = prompt_value.to_messages()
        # 从最后一条消息（human）里提取 topic
        last_content = messages[-1].content if messages else ""
        # 简单解析：找到"主题："后面的内容
        topic = "LCEL"
        for line in last_content.splitlines():
            if line.startswith("主题："):
                topic = line[len("主题："):].strip()
                break
        return build_fake_model_output(topic, as_json_string=True)

    return prompt | RunnableLambda(fake_model) | parser


def run_demo() -> None:
    """
    离线框架演示入口。

    对每个 prompt case 运行完整 LCEL 链，并打印：
        - 链路各阶段说明
        - fake model 输出（JSON 字符串）
        - parsed payload （JsonOutputParser 输出）
        - 业务校验结果（validate_study_card）
    """
    print("Unit 10 / 离线框架轨：真实 LCEL 链 + fake model")
    print("=" * 60)
    print("链路：ChatPromptTemplate | RunnableLambda(fake_model) | JsonOutputParser")
    print()

    chain = build_runtime_chain()
    cases = load_prompt_cases()

    for i, case in enumerate(cases):
        print(f"案例 {i+1}：{case['topic']}")
        print("-" * 60)

        # 运行链路（parser 输出是 dict）
        parsed = chain.invoke(case)

        # 打印 parsed payload
        print(f"[JsonOutputParser 输出]（dict）：")
        print(json.dumps(parsed, ensure_ascii=False, indent=2))
        print()

        # 业务校验
        result = build_chain_result(case_id=f"case_{i+1}", topic=case["topic"], parsed_payload=parsed)
        print("[业务校验结果]：")
        for line in render_chain_result(result):
            print(f"  {line}")

        print()
        print("教学要点：")
        print("  1. 上面的 dict 是 JsonOutputParser 输出的 —— 对应 Phase 1 的 json.loads()")
        print("  2. 但 JsonOutputParser 不做字段校验，只做 JSON 解析")
        print("  3. validate_study_card() 才是业务校验层，两者职责严格分离")
        print()


if __name__ == "__main__":
    run_demo()
