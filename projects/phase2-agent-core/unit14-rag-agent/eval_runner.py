"""
eval_runner.py — Unit 14 离线评测层（薄壳包装）
================================================
纯逻辑已移至 unit14_shared.py，本文件保持向后兼容接口。

核心函数：
  load_eval_cases()           → list[EvalCase]
  judge_answer(answer, kws)   → {score, passed, matched, missed}
  run_offline_eval(cases, answers) → {passed, total, pass_rate, route_accuracy, …}

run_demo() 用 eval_cases.json 演示完整评测流程。
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import TypedDict

UNIT14_DIR = Path(__file__).resolve().parent
PHASE2_ROOT = UNIT14_DIR.parent
for _p in (PHASE2_ROOT, UNIT14_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

# 向后兼容：重新导出 unit14_shared 的评测符号
from unit14_shared import (  # noqa: F401
    EvalResult,
    EvalSummary,
    build_eval_result,
    build_eval_summary,
    judge_answer,
    load_eval_cases,
    render_eval_summary,
    run_offline_eval,
    validate_eval_cases,
)


class EvalCase(TypedDict, total=False):
    """向后兼容 TypedDict（unit14_shared 已不依赖它）。"""

    case_id: str
    question: str
    answer: str
    expected_keywords: list[str]
    expected_route: str


def run_demo() -> None:
    cases = load_eval_cases()
    summary_obj = build_eval_summary(cases)
    print("=" * 56)
    print("Unit 14 / offline eval demo")
    print("=" * 56)
    for line in render_eval_summary(summary_obj):
        print(line)


if __name__ == "__main__":
    run_demo()
