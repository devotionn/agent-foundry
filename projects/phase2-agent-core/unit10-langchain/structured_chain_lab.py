"""
Phase 2 / Unit 10 — 结构化输出与契约校验（structured_chain_lab.py）
===================================================================
教学轨道：概念轨（延伸）

这个脚本专注于 Unit 10 的第二个核心教学点：
    JsonOutputParser 只负责"可解析"，不负责"业务合法"。

核心问题：
    LLM 输出的 JSON 可能通过 JsonOutputParser，但仍然缺少关键字段。
    这就是为什么你需要在 parser 之后再加一层业务校验。

三层结构化输出管线（对应 structured-output.md §2）：
    提取层：extract_json_object() — 找到 JSON 对象边界，去掉噪音包装
    解析层：parse_json_payload()  — json.loads()，报告语法错误
    校验层：validate_study_card() — 字段存在性 + 非空字符串

为什么这个脚本也不 import langchain？
    因为这三层逻辑完全是纯 Python，和 langchain 无关。
    先理解这三层的职责和失败类型，再看 LangChain 的做法会清晰很多。

唯一职责：
    作为结构化输出防御层的演示入口 — 调 unit10_shared 完成所有逻辑。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# 把 Unit 10 目录加入 sys.path，使 unit10_shared 可被 import
_UNIT10_DIR = Path(__file__).resolve().parent
if str(_UNIT10_DIR) not in sys.path:
    sys.path.insert(0, str(_UNIT10_DIR))

from unit10_shared import (
    STUDY_CARD_REQUIRED_KEYS,
    build_chain_result,
    build_contract_prompt,
    extract_json_object,
    load_parser_cases,
    parse_json_payload,
    render_chain_result,
    validate_study_card,
)


def run_demo() -> None:
    """
    结构化输出防御层演示入口。

    运行步骤：
        1. 打印契约 prompt（告知 LLM 应该输出的格式）
        2. 对每个 parser case 走完整三层管线，打印每层结果
    """
    print("Unit 10 / 结构化输出防御层演示")
    print("=" * 60)
    print(f"StudyCard 必须字段：{sorted(STUDY_CARD_REQUIRED_KEYS)}")
    print()
    print(f"契约 Prompt（告知 LLM 输出格式）：")
    print(f"  {build_contract_prompt()}")
    print()

    for case in load_parser_cases():
        print("-" * 60)
        print(f"案例：{case['case_id']}")
        raw = str(case["raw_output"])
        print(f"原始输出（前 120 字）：{raw[:120]}{'...' if len(raw) > 120 else ''}")
        print()

        # 第一层：JSON 提取（清洗 Markdown 代码块、定位边界）
        try:
            json_str = extract_json_object(raw)
            print(f"  [提取层] OK  长度 {len(json_str)} 字节")
        except ValueError as e:
            print(f"  [提取层] 失败: {e}")
            print(f"  说明：'提取层'负责找到 JSON 边界，失败说明 LLM 没有输出合法 JSON 对象")
            continue

        # 第二层：JSON 解析（语法校验）
        try:
            payload = parse_json_payload(json_str)
            print(f"  [解析层] OK  字段：{list(payload.keys())}")
        except ValueError as e:
            print(f"  [解析层] 失败: {e}")
            print(f"  说明：'解析层'负责 json.loads()，失败说明 JSON 语法有误（漏逗号、引号等）")
            continue

        # 第三层：业务校验（字段完整性 + 非空）
        try:
            validate_study_card(payload)
            print(f"  [校验层] OK  所有必要字段存在且非空")
            result = build_chain_result(case["case_id"], payload.get("concept", ""), payload)
            for line in render_chain_result(result):
                print(f"  {line}")
        except ValueError as e:
            print(f"  [校验层] 失败: {e}")
            print(f"  关键认知：JsonOutputParser 能解析这段 JSON，但业务上仍然非法")
            print(f"  这就是为什么 parser 之后还必须有校验层")

        print()


if __name__ == "__main__":
    run_demo()
