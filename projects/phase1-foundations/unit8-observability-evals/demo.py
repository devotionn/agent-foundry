"""
Unit 8 — 教学演示入口（demo.py）
==================================
这个脚本不做 LLM 请求。它用本地数据展示 Unit 8 的核心结构，
帮助你在没有 API Key 的情况下先理解所有层次的数据是什么样的。

你会在这里看到：
    Layer 1. 加载 eval_cases.json — 看 EvalCase 的结构
    Layer 2. 调用 judge_answer()  — 看规则评测是怎么判断 pass/fail 的
    Layer 3. 构造 trace record    — 看一条 trace event 长什么样
    Layer 4. 聚合 + 生成 report   — 看最终 report 的所有字段

运行方式：
    python projects/phase1-foundations/unit8-observability-evals/demo.py
"""

from __future__ import annotations

from pathlib import Path

from unit8_shared import (
    EvalResult,
    aggregate_results,
    build_report_payload,
    build_trace_record,
    eval_case_from_dict,
    judge_answer,
    load_eval_cases,
    render_report_summary,
    validate_trace_event,
)

THIS_DIR = Path(__file__).resolve().parent
SEP = "─" * 62


def section(title: str) -> None:
    print(f"\n{SEP}")
    print(f"  {title}")
    print(SEP)


def demo_1_eval_cases() -> None:
    """Layer 1：展示 eval_cases.json 的数据结构。"""
    section("Layer 1 — EvalCase 数据结构")
    data = load_eval_cases()
    cases = [eval_case_from_dict(c) for c in data["cases"]]

    print(f"共加载 {len(cases)} 条 eval case：\n")
    for case in cases:
        print(f"  [{case.category}] {case.case_id}")
        print(f"      must_include:     {case.must_include}")
        print(f"      must_not_include: {case.must_not_include}")
        print(f"      max_chars:        {case.max_chars}")
        if case.teaching_note:
            print(f"      教学说明: {case.teaching_note}")

    print(f"\nteaching_notes（节选）：")
    for key, note in list(data.get("teaching_notes", {}).items())[:2]:
        print(f"  [{key}]")
        print(f"    {note[:80]}...")


def demo_2_judge_answer() -> None:
    """Layer 2：展示 judge_answer() 的规则评测过程。"""
    section("Layer 2 — judge_answer() 规则评测")
    data = load_eval_cases()
    test_cases = data.get("judge_test_cases", [])

    print("从 judge_test_cases 里取 3 条演示：\n")
    for tc in test_cases:
        ec = eval_case_from_dict(tc["eval_case"])
        good_verdict = judge_answer(ec, tc["good_answer"])
        bad_verdict = judge_answer(ec, tc["bad_answer"])

        good_mark = "PASS" if good_verdict["passed"] else "FAIL"
        bad_mark = "PASS" if bad_verdict["passed"] else "FAIL"

        print(f"  case_id: {tc['case_id']}")
        print(f"    good_answer: {tc['good_answer']!r}")
        print(f"    → [{good_mark}]  reasons: {good_verdict['reasons']}")
        print(f"    bad_answer:  {tc['bad_answer']!r}")
        print(f"    → [{bad_mark}]  reasons: {bad_verdict['reasons']}")
        print()

    # 教学说明
    print("  为什么返回 reasons 而不只是 True/False？")
    print("  → reasons 列表直接告诉你是哪条规则失败了，")
    print("    这是下一轮 Prompt 改进的直接输入。")


def demo_3_trace_events() -> None:
    """Layer 3：展示 trace event 的结构和契约。"""
    section("Layer 3 — Trace Event 契约")

    print("一次成功请求会产生这些 trace events：\n")

    # 模拟一次完整请求的事件序列
    request_id = "demo_abc123"
    events = [
        ("request_start", {
            "request_id": request_id,
            "prompt": "只输出 ACK-42",
        }),
        ("request_ok", {
            "request_id": request_id,
            "attempt": 1,
            "latency_ms": 312.5,
            "prompt": "只输出 ACK-42",
            "answer": "ACK-42",
        }),
        ("eval_case", {
            "request_id": request_id,
            "case_id": "exact_ack",
            "passed": True,
            "attempt": 1,
            "latency_ms": 312.5,
            "reasons": [],
        }),
    ]

    for event_type, payload in events:
        validate_trace_event(event_type, payload)   # 验证契约
        record = build_trace_record(event_type, payload)
        print(f"  event_type: {record['event_type']}")
        print(f"  timestamp:  {record['timestamp']}")
        print(f"  payload:    {payload}")
        print()

    # 模拟一次失败+重试的事件序列
    print("一次失败重试会额外产生这些 events：\n")
    retry_events = [
        ("request_error", {
            "request_id": request_id,
            "attempt": 1,
            "latency_ms": 5001.0,
            "prompt": "只输出 ACK-42",
            "error": "TimeoutError: read timeout",
        }),
        ("retry_scheduled", {
            "request_id": request_id,
            "attempt": 1,
            "wait_secs": 1.0,
        }),
    ]
    for event_type, payload in retry_events:
        validate_trace_event(event_type, payload)
        print(f"  event_type: {event_type}  payload: {payload}")

    print()
    print("  重点：retry_scheduled 事件记录了等待时间。")
    print("  通过分析 trace，你可以重建整个请求的完整时间线。")


def demo_4_report(mock_results: list[EvalResult]) -> None:
    """Layer 4：展示 report payload 的完整结构。"""
    section("Layer 4 — Report Payload（聚合报告）")

    report = build_report_payload("qwen-plus", mock_results)

    print("report 字段（完整契约）：\n")
    skip_keys = {"results"}
    for key, value in report.items():
        if key not in skip_keys:
            print(f"  {key:<20} = {value!r}")

    print()
    print("render_report_summary() 输出：\n")
    for line in render_report_summary(report):
        print(f"  {line}")

    print()
    print("  注意 report 包含：")
    print("    retried_cases    → 重试的 case 数（>0 是稳定性信号）")
    print("    failed_case_ids  → 直接定位失败 case，无需逐条翻")
    print("    avg_latency_ms   → 平均延迟（与 pass_rate 一起才能判断健康度）")


def main() -> None:
    print("Unit 8 — 可观测性与离线评测：教学演示")
    print("（所有演示均使用本地数据，无需 API Key）")

    demo_1_eval_cases()
    demo_2_judge_answer()
    demo_3_trace_events()

    # 构造一批模拟 EvalResult 用于 report 演示
    mock_results = [
        EvalResult("exact_ack",         passed=True,  attempt=1, latency_ms=312.0, answer="ACK-42"),
        EvalResult("json_contract",      passed=True,  attempt=2, latency_ms=520.0, answer='{"status":"ok","owner":"codex"}'),
        EvalResult("weather_honesty",    passed=True,  attempt=1, latency_ms=245.0, answer="无法获取实时天气"),
        EvalResult("no_code_explain",    passed=False, attempt=1, latency_ms=198.0, answer="def recurse(): recurse()",
                   reasons=["出现了不应出现的内容：'def '"]),
        EvalResult("brief_api_definition", passed=True,  attempt=1, latency_ms=180.0, answer="API 是应用程序编程接口"),
        EvalResult("echo_order_id",      passed=False, attempt=1, latency_ms=156.0, answer="ORD-20260327\n",
                   reasons=["输出过长：14 字符 > 上限 15"]),
    ]

    demo_4_report(mock_results)

    section("完成")
    print("  演示结束。接下来可以：")
    print("  1. 运行真实评测：")
    print("     python eval_runner.py")
    print("  2. 运行离线测试：")
    print("     python -m pytest tests/phase1/test_phase1_foundations_offline.py -k Unit8 -v")
    print()


if __name__ == "__main__":
    main()
