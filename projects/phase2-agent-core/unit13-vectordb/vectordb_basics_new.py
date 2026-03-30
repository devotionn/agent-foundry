"""
vectordb_basics_new.py — Unit 13 / 离线工程化轨 演示入口
=========================================================

教学轨道：metadata filter + 索引选型判断
  - 无需安装 chromadb
  - 无需 API Key
  - 纯标准库，Windows / Linux 均可运行

所有纯逻辑都在 unit13_shared.py 中，本文件只负责：
  1. 加载数据
  2. 调用 shared 函数
  3. 把结果打印到控制台

向后兼容 API（供测试文件直接导入）：
  load_filter_cases() / metadata_filter_match() / apply_metadata_filter()
  choose_index_strategy()
"""

from __future__ import annotations

import sys
from pathlib import Path

UNIT13_DIR = Path(__file__).parent
PHASE2_ROOT = UNIT13_DIR.parent
for _p in (str(UNIT13_DIR), str(PHASE2_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# 从 unit13_shared 导入所有纯逻辑
from unit13_shared import (  # noqa: E402
    IndexStrategyDecision,
    apply_metadata_filter,
    choose_index_strategy,
    load_filter_cases,
    load_strategy_cases,
    metadata_filter_match,
    render_filter_preview,
    render_strategy_decision,
    validate_filter_cases,
    validate_strategy_cases,
)

# ─────────────────────────────────────────────────────────────────────────────
# 演示：Demo 1 — metadata_filter_match 逐案例验证
# ─────────────────────────────────────────────────────────────────────────────


def _demo_filter_cases(cases: list[dict]) -> None:
    print("\n[Demo 1] metadata_filter_match -- 逐案例验证")
    print("-" * 52)
    lines = render_filter_preview(cases, show_teaching_note=True)
    for line in lines:
        print(line)

    pass_count = sum(
        1 for c in cases
        if metadata_filter_match(c["metadata"], c.get("filter")) == c["expected"]
    )
    print(f"\n  结果: {pass_count}/{len(cases)} 案例通过预期验证")


# ─────────────────────────────────────────────────────────────────────────────
# 演示：Demo 2 — apply_metadata_filter 批量过滤
# ─────────────────────────────────────────────────────────────────────────────


def _demo_apply_filter(cases: list[dict]) -> None:
    print("\n[Demo 2] apply_metadata_filter -- 批量过滤演示")
    print("-" * 52)
    all_records = [dict(c["metadata"], case_id=c["case_id"]) for c in cases]

    # 演示 1：过滤 topic=rag
    rag_filter = {"topic": {"$eq": "rag"}}
    matched = apply_metadata_filter(all_records, rag_filter)
    print(f"  过滤条件: {rag_filter}")
    print(f"  总记录数: {len(all_records)}  命中数: {len(matched)}")
    for rec in matched:
        print(f"    case_id={rec['case_id']}  topic={rec.get('topic')}  score={rec.get('score')}")

    # 演示 2：score >= 90 的高分记录
    high_score_filter = {"score": {"$gte": 90}}
    high_score = apply_metadata_filter(all_records, high_score_filter)
    print(f"\n  过滤条件: {high_score_filter}")
    print(f"  命中数: {len(high_score)}")
    for rec in high_score:
        print(f"    case_id={rec['case_id']}  score={rec.get('score')}")

    # 演示 3：null filter（不过滤）
    all_matched = apply_metadata_filter(all_records, None)
    print(f"\n  过滤条件: null (不过滤)")
    print(f"  命中数: {len(all_matched)}  (等于总记录数 {len(all_records)}，符合预期)")


# ─────────────────────────────────────────────────────────────────────────────
# 演示：Demo 3 — choose_index_strategy 索引选型决策
# ─────────────────────────────────────────────────────────────────────────────


def _demo_index_strategy() -> None:
    print("\n[Demo 3] choose_index_strategy -- 索引选型决策")
    print("-" * 52)
    print("  教学定位：这是规则化的简化决策树，不是生产选型的全部依据。")
    print("  真实选型还要考虑 QPS 要求、硬件资源、运维成本。\n")

    scenarios = [
        (500,     "low",    "RAG 原型 / 本节教学演示"),
        (1000,    "high",   "小团队内部知识库，频繁更新"),
        (50000,   "high",   "企业文档库，文档频繁更新"),
        (50000,   "low",    "企业文档库，主要用于检索"),
        (100000,  "medium", "中等规模，偶尔批量更新"),
        (500000,  "low",    "大规模语料，追求速度"),
    ]
    for doc_count, freq, label in scenarios:
        decision = choose_index_strategy(doc_count, freq)
        print(f"  [{label}]")
        for line in render_strategy_decision(decision):
            print(line)
        print()


# ─────────────────────────────────────────────────────────────────────────────
# 演示：Demo 4 — strategy_cases.json 验证
# ─────────────────────────────────────────────────────────────────────────────


def _demo_strategy_cases(cases: list[dict]) -> None:
    print("\n[Demo 4] strategy_cases.json -- 选型案例验证")
    print("-" * 52)
    pass_count = 0
    for case in cases:
        decision = choose_index_strategy(case["doc_count"], case["update_frequency"])
        expected = case["expected_engine"]
        match = decision.engine == expected
        if match:
            pass_count += 1
        mark = "[OK]" if match else "[!!]"
        print(
            f"  {mark} [{case['case_id']}] doc_count={case['doc_count']:<8} "
            f"freq={case['update_frequency']:<6}"
            f" expected={expected!r:30} actual={decision.engine!r}"
        )
    print(f"\n  结果: {pass_count}/{len(cases)} 案例与预期一致")


# ─────────────────────────────────────────────────────────────────────────────
# 主入口
# ─────────────────────────────────────────────────────────────────────────────


def run_demo() -> None:
    # 加载并校验数据
    filter_cases = load_filter_cases()
    validate_filter_cases(filter_cases)
    strategy_cases = load_strategy_cases()
    validate_strategy_cases(strategy_cases)

    print("=" * 52)
    print("Unit 13 / 离线工程化轨 -- vectordb_basics_new.py")
    print("=" * 52)
    print(f"filter_cases: {len(filter_cases)} 条  strategy_cases: {len(strategy_cases)} 条")

    _demo_filter_cases(filter_cases)
    _demo_apply_filter(filter_cases)
    _demo_index_strategy()
    _demo_strategy_cases(strategy_cases)

    print("\n" + "=" * 52)
    print("下一步: python persistent_rag.py -- 查看 manifest + Chroma 演示")


if __name__ == "__main__":
    run_demo()

