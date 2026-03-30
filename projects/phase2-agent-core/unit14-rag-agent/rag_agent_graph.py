"""
rag_agent_graph.py — Unit 14 离线决策层（薄壳包装）
====================================================
纯逻辑已移至 unit14_shared.py，本文件保持向后兼容接口。

三个核心决策函数：
  route_query(question)            → "tech" | "career" | "direct"
  should_retry_retrieval(hits)     → bool
  choose_next_step(route, hits, …) → NextStep Literal

run_demo() 用手工测试用例演示全部分支。
"""
from __future__ import annotations

import sys
from pathlib import Path

UNIT14_DIR = Path(__file__).resolve().parent
PHASE2_ROOT = UNIT14_DIR.parent
for _p in (PHASE2_ROOT, UNIT14_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

# 向后兼容：重新导出 unit14_shared 的所有公开符号
from unit14_shared import (  # noqa: F401
    CAREER_KEYWORDS,
    TECH_KEYWORDS,
    RouteDecision,
    build_next_step_decision,
    build_route_explanation,
    choose_next_step,
    load_manual_cases,
    normalize_step,
    render_next_step_decision,
    render_route_decision,
    route_query,
    should_retry_retrieval,
)


def run_demo() -> None:
    from unit14_shared import (
        build_retry_decision,
        render_next_step_decision,
        render_retry_decision,
        render_route_decision,
    )

    cases = load_manual_cases()
    print("=" * 56)
    print("Unit 14 / Agentic RAG decision demo")
    print("=" * 56)

    print("\n[route_query]")
    for case in [c for c in cases if c.get("type") == "route"]:
        question = str(case["question"])
        dec = build_route_explanation(question, str(case["expected_route"]))
        mark = "OK  " if dec["correct"] else "FAIL"
        print(f"  {mark} {question}")
        print(f"       route={dec['route']}  tech={dec['score_tech']} career={dec['score_career']}")

    print("\n[should_retry_retrieval]")
    for case in [c for c in cases if c.get("type") == "retry"]:
        hits = [{"score": float(case["mock_top_score"])}]
        threshold = float(case.get("threshold", 0.1))
        dec = build_retry_decision(hits, threshold)
        expected = bool(case["expected_retry"])
        mark = "OK  " if dec.should_retry == expected else "FAIL"
        print(f"  {mark} score={case['mock_top_score']} thresh={threshold}")
        for line in render_retry_decision(dec):
            print(f"       {line}")

    print("\n[choose_next_step]")
    for case in [c for c in cases if c.get("type") == "next_step"]:
        hits = [{"score": float(case["mock_top_score"])}]
        dec = build_next_step_decision(
            str(case["route"]),
            hits,
            int(case.get("retry_count", 0)),
            int(case.get("max_retries", 1)),
        )
        expected = str(case["expected_step"])
        mark = "OK  " if dec.normalized_step == expected else "FAIL"
        print(f"  {mark} route={case['route']} retry={case.get('retry_count')}/{case.get('max_retries')}")
        for line in render_next_step_decision(dec):
            print(f"       {line}")


if __name__ == "__main__":
    run_demo()
