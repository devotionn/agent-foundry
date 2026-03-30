"""
Phase 1 / Unit 8 — EvalRunner 运行时层（eval_runner.py）
==========================================================
这个文件是 Unit 8 的运行时主流程：
    1. 读取 eval case 数据文件
    2. 对每条 case 发起 LLM 请求（带重试）
    3. 写 trace 事件到 JSONL 日志
    4. 做规则评测（judge_answer）
    5. 聚合结果生成 report.json

职责边界：
    "纯逻辑"都在 unit8_shared.py：
        - judge_answer()       — 规则评测
        - run_with_retry()     — 重试编排（可注入 call_fn，可离线测试）
        - build_report_payload() — 报告 payload 构造
        - render_report_summary() — 可读摘要渲染

    这个文件只处理"必须联网才能做到的事"：
        - 持有 OpenAI client
        - 调用 client.chat.completions.create()
        - 写入本地文件系统（report / trace）

EvalRunner 中唯一触碰 OpenAI API 的函数是 _call_api()。
    这个设计使得测试可以只 mock 这一个函数，其余逻辑都可以验证。
"""

from __future__ import annotations

import json
import os
import time
import uuid
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

from trace_logger import TraceLogger
from unit8_shared import (
    EvalCase,
    EvalResult,
    build_report_payload,
    eval_case_from_dict,
    eval_result_to_dict,
    judge_answer,
    load_eval_cases,
    render_report_summary,
    run_with_retry,
)

# ================================================================
# 路径与配置
# ================================================================

ROOT_DIR = Path(__file__).resolve().parents[3]
DATA_DIR = Path(__file__).parent / "data"
REPORTS_DIR = Path(__file__).parent / "reports"
REPORTS_DIR.mkdir(parents=True, exist_ok=True)

load_dotenv(ROOT_DIR / ".env")

MODEL = os.getenv("DEFAULT_MODEL", "qwen-plus")
BASE_URL = os.getenv("BASE_URL") or "https://dashscope.aliyuncs.com/compatible-mode/v1"

# ================================================================
# System Prompt
# ================================================================

SYSTEM_PROMPT = """\
你是一个输出稳定、措辞简洁的技术助理。
- 尽量按用户要求输出
- 不要额外解释没有要求的内容
- 无法获取实时数据时要明确说明
"""


# ================================================================
# EvalRunner
# ================================================================

class EvalRunner:
    """
    Unit 8 的核心运行时类。

    构造时接受 max_retries 参数，方便测试时传入 max_retries=1 缩短运行时间。

    流程：
        run(cases_file)
            → load_eval_cases()         读取 case 数据
            → evaluate_case(case) × N   逐条评测
                → logger.write("request_start")
                → run_with_retry(call_fn=_call_api)
                    → logger.write("request_ok" / "request_error" / "retry_scheduled")
                → judge_answer()
                → logger.write("eval_case")
            → build_report_payload()    聚合报告
            → 写入 reports/report_*.json
            → logger.write("report_written")
    """

    def __init__(self, max_retries: int = 2) -> None:
        self.client = OpenAI(
            api_key=os.getenv("DASHSCOPE_API_KEY"),
            base_url=BASE_URL,
        )
        self.logger = TraceLogger()
        self.max_retries = max_retries

    def _call_api(self, prompt: str) -> str:
        """
        唯一触碰 OpenAI client 的函数。

        把 API 调用隔离在这一个函数里的原因：
            测试时只需要 mock 这个函数，
            evaluate_case() 的重试逻辑、判决逻辑、日志逻辑都可以在离线状态下验证。
        """
        response = self.client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            temperature=0.2,
            max_tokens=400,
            extra_body={"enable_thinking": False},
        )
        return response.choices[0].message.content or ""

    def evaluate_case(self, case: EvalCase) -> EvalResult:
        """
        对单条 EvalCase 完成请求 + 评测 + 日志写入。

        返回 EvalResult（包含：通过情况、重试次数、延迟、原始输出）。
        """
        request_id = uuid.uuid4().hex[:12]

        # 记录请求开始（用于计算端到端延迟）
        self.logger.write("request_start", {
            "request_id": request_id,
            "prompt": case.prompt,
        })

        # 发起请求（带重试），日志由 run_with_retry 的 log_fn 写入
        answer, latency_ms, attempt = run_with_retry(
            call_fn=lambda: self._call_api(case.prompt),
            request_id=request_id,
            prompt=case.prompt,
            max_retries=self.max_retries,
            log_fn=self.logger.write,
        )

        # 规则评测
        verdict = judge_answer(case, answer)

        # 组合成标准 EvalResult
        result = EvalResult(
            case_id=case.case_id,
            passed=verdict["passed"],
            attempt=attempt,
            latency_ms=latency_ms,
            answer=answer,
            reasons=verdict["reasons"],
        )

        # 写入 eval_case 事件
        self.logger.write("eval_case", {
            "request_id": request_id,
            "case_id": result.case_id,
            "passed": result.passed,
            "attempt": result.attempt,
            "latency_ms": result.latency_ms,
            "reasons": result.reasons,
        })

        return result

    def run(self, cases_file: Path) -> Path:
        """
        运行完整评测流程：加载 case → 逐条评测 → 聚合报告 → 写入文件。

        返回生成的 report 文件路径。
        """
        data = load_eval_cases(cases_file)
        cases = [eval_case_from_dict(c) for c in data["cases"]]
        results = [self.evaluate_case(case) for case in cases]

        report = build_report_payload(MODEL, results)

        report_path = REPORTS_DIR / f"report_{time.strftime('%Y%m%d_%H%M%S')}.json"
        report_path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        self.logger.write("report_written", {
            "report_path": str(report_path),
            "total": report["total"],
            "passed": report["passed"],
            "pass_rate": report["pass_rate"],
        })

        return report_path


# ================================================================
# 命令行入口
# ================================================================

def main() -> None:
    runner = EvalRunner()
    cases_file = DATA_DIR / "eval_cases.json"
    report_path = runner.run(cases_file)

    report = json.loads(report_path.read_text(encoding="utf-8"))
    for line in render_report_summary(report):
        print(line)
    print(f"\n报告路径：{report_path}")


if __name__ == "__main__":
    main()
