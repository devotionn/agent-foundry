"""
Unit 7 演示：从自然语言到结构化状态契约的完整管线。

运行方式：
    python demo.py

观察要点：
    1. 原始输出（raw output）   — 模型说了什么
    2. 提取后的 JSON 文本        — extract_json_object() 做了什么
    3. 解析结果                 — parse_json_payload() 做了什么
    4. 校验后的 TaskPlan        — validate_task_plan() 做了什么
    5. 是否触发修复（repairs=1） — 修复请求把什么信息发回给模型

如果触发修复，你会看到修复消息的结构——
    关键是：错误原因被明确写出来，不是盲目重试。
"""

import sys
from pathlib import Path

_THIS_DIR = Path(__file__).resolve().parent
if str(_THIS_DIR) not in sys.path:
    sys.path.insert(0, str(_THIS_DIR))

from structured_output import StructuredPlanner
from unit7_shared import (
    extract_json_object,
    load_planner_cases,
    parse_json_payload,
    render_task_plan,
    task_plan_stats,
)

DATA_FILE = _THIS_DIR / "data" / "planner_cases.json"


def show_separator(label: str) -> None:
    print(f"\n{'=' * 12} {label} {'=' * 12}")


def demo_main() -> None:
    cases_data = load_planner_cases(DATA_FILE)
    cases = cases_data["cases"]
    config = cases_data["config"]

    planner = StructuredPlanner()

    print("=" * 55)
    print("  Unit 7 -- 结构化输出演示")
    print(f"  共 {len(cases)} 个 demo 场景")
    print(f"  schema_version: {config['schema_version']}")
    print("=" * 55)

    for idx, case in enumerate(cases, start=1):
        question = case["text"] if isinstance(case, dict) else case
        teaching_note = case.get("teaching_note", "") if isinstance(case, dict) else ""
        expected_intent = case.get("expected_intent", "") if isinstance(case, dict) else ""

        show_separator(f"Case {idx}")
        print(f"用户请求：{question}")
        if teaching_note:
            print(f"[教学] {teaching_note}")

        try:
            plan, raw, repairs = planner.generate(question)

            # 展示每一层的处理结果
            print(f"\n-- 第1层：raw output (repairs={repairs}) --")
            print(raw[:300] + ("..." if len(raw) > 300 else ""))

            print("\n-- 第2-3层：extract + parse --")
            try:
                json_text = extract_json_object(raw)
                payload = parse_json_payload(json_text)
                print(f"提取到的 JSON 字段数：{len(payload)}")
                print(f"intent={payload.get('intent')!r}  response_mode={payload.get('response_mode')!r}")
            except ValueError as e:
                print(f"[提取/解析失败] {e}")

            print("\n-- 第4层：validated TaskPlan --")
            print(render_task_plan(plan))

            stats = task_plan_stats(plan)
            print(
                f"\n摘要: intent={stats['intent']} | mode={stats['response_mode']} | "
                f"confidence={stats['confidence']:.2f} | steps={stats['step_count']}"
            )
            if expected_intent and stats["intent"] != expected_intent:
                print(f"[注意] 期望 intent={expected_intent!r}，实际={stats['intent']!r}，可观察 prompt 效果")

        except ValueError as e:
            print(f"\n[校验失败，修复也未成功] {e}")

    print("\n" + "=" * 55)
    print("演示完成。打开 data/planner_cases.json 查看更多测试用例。")
    print("=" * 55)


if __name__ == "__main__":
    demo_main()
