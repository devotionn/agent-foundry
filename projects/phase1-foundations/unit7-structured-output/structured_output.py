"""
Phase 1 / Unit 7 — 结构化输出运行时（structured_output.py）
=============================================================
这个文件是运行时层：负责调用 LLM 并驱动完整的解析-校验-修复流程。

所有"可以离线验证的纯逻辑"都在 unit7_shared.py 里。
这里只保留必须连接真实 API 的部分。

运行方式：
    python demo.py               （教学演示）
    python structured_output.py  （交互式测试）

核心流程：
    用户请求
        ↓
    build_plan_messages()      <- unit7_shared，纯函数
        ↓
    LLM 调用（真实 API）
        ↓
    extract_json_object()      <- unit7_shared，纯函数
        ↓
    parse_json_payload()       <- unit7_shared，纯函数
        ↓
    validate_task_plan()       <- unit7_shared，纯函数
        ↓ 成功                 ↓ 失败
    返回 TaskPlan           build_repair_messages() -> 再调一次 LLM
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

# 把本文件所在目录加入 sys.path，以便 import unit7_shared
_THIS_DIR = Path(__file__).resolve().parent
if str(_THIS_DIR) not in sys.path:
    sys.path.insert(0, str(_THIS_DIR))

from unit7_shared import (
    PLAN_SCHEMA,
    TaskPlan,
    build_plan_messages,
    build_repair_messages,
    extract_json_object,
    parse_json_payload,
    render_task_plan,
    task_plan_stats,
    task_plan_to_dict,
    validate_task_plan,
)

ROOT_DIR = _THIS_DIR.parents[3]
load_dotenv(ROOT_DIR / ".env")

MODEL = os.getenv("DEFAULT_MODEL", "qwen-plus")
BASE_URL = os.getenv("BASE_URL") or "https://dashscope.aliyuncs.com/compatible-mode/v1"

# ================================================================
# System prompt
# ================================================================

PLAN_SYSTEM_PROMPT = f"""\
你是一个"任务规划器"，负责把用户请求转换成稳定的 JSON 结果。
严格要求：
- 只输出 JSON
- 不要输出 Markdown 代码块
- 字段必须完全符合下面的 schema
- confidence 取值 0 到 1
- steps 必须是 2 到 5 条简短步骤

schema：
{json.dumps(PLAN_SCHEMA, ensure_ascii=False, indent=2)}
"""


# ================================================================
# StructuredPlanner：主类，唯一需要真实 LLM 的部分
# ================================================================

class StructuredPlanner:
    """
    把用户自然语言请求转换成 TaskPlan 的运行时入口。

    生成流程：
        1. 用 build_plan_messages() 构建初始请求
        2. 调用 LLM 得到 raw_output
        3. 依次: extract_json_object -> parse_json_payload -> validate_task_plan
        4. 如果失败：用 build_repair_messages() 构建修复请求，再调一次 LLM
        5. 返回 (TaskPlan, last_raw_output, repair_count)

    repair_attempts 的设计原因：
        参数化重试次数方便教学演示"修复 0 次"和"修复 1 次"的对比。
    """

    def __init__(self, repair_attempts: int = 1) -> None:
        self.repair_attempts = repair_attempts
        self.client = OpenAI(
            api_key=os.getenv("DASHSCOPE_API_KEY"),
            base_url=BASE_URL,
        )

    def generate(self, user_request: str) -> tuple[TaskPlan, str, int]:
        """
        生成 TaskPlan。

        返回值：(plan, last_raw_output, repair_count)
            plan          - 校验通过的 TaskPlan
            last_raw_output - 最终一次 LLM 的原始输出
            repair_count  - 实际触发了几次修复（0 或 1）
        """
        raw = self._call_llm(build_plan_messages(user_request, PLAN_SYSTEM_PROMPT))

        try:
            plan = self._parse(raw)
            return plan, raw, 0
        except ValueError as first_error:
            if self.repair_attempts <= 0:
                raise

            # 修复：把"错在哪里"和"上次输出"一起发给模型
            repair_msgs = build_repair_messages(
                user_request=user_request,
                previous_output=raw,
                error_message=str(first_error),
                system_prompt=PLAN_SYSTEM_PROMPT,
            )
            repaired_raw = self._call_llm(repair_msgs)
            plan = self._parse(repaired_raw)
            return plan, repaired_raw, 1

    def _call_llm(self, messages: list[dict[str, str]]) -> str:
        """调用 LLM，返回原始文本。"""
        response = self.client.chat.completions.create(
            model=MODEL,
            messages=messages,
            temperature=0.2,
            max_tokens=500,
            extra_body={"enable_thinking": False},
        )
        return response.choices[0].message.content or "{}"

    def _parse(self, raw_text: str) -> TaskPlan:
        """
        三步解析管线：提取 -> 解析 -> 校验。

        每一步处理不同类型的错误，
        失败信息可以精确告诉修复模型"哪一步出了问题"。
        """
        json_text = extract_json_object(raw_text)
        payload = parse_json_payload(json_text)
        return validate_task_plan(payload)

    @staticmethod
    def pretty(plan: TaskPlan) -> str:
        """返回 TaskPlan 的 JSON 格式字符串（调试用）。"""
        return json.dumps(task_plan_to_dict(plan), ensure_ascii=False, indent=2)

    @staticmethod
    def render(plan: TaskPlan) -> str:
        """返回 TaskPlan 的教学友好格式（展示用）。"""
        return render_task_plan(plan)


# ================================================================
# 命令行交互入口
# ================================================================

def _interactive() -> None:
    planner = StructuredPlanner()

    print("=" * 55)
    print("  Unit 7 -- 结构化任务规划器（手写版）")
    print("  输入自然语言请求，查看 TaskPlan 输出")
    print("  输入 'quit' 退出")
    print("=" * 55)

    while True:
        try:
            user_input = input("\n[你] ").strip()
        except (KeyboardInterrupt, EOFError):
            break
        if not user_input:
            continue
        if user_input.lower() == "quit":
            break

        try:
            plan, raw, repairs = planner.generate(user_input)
            print(f"\n原始输出：\n{raw}")
            print(f"\nTaskPlan（repairs={repairs}）：")
            print(planner.render(plan))
            stats = task_plan_stats(plan)
            print(
                f"\n统计: intent={stats['intent']} | "
                f"mode={stats['response_mode']} | "
                f"confidence={stats['confidence']:.2f}"
            )
        except ValueError as e:
            print(f"\n[解析失败] {e}")


if __name__ == "__main__":
    _interactive()
