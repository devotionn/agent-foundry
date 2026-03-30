"""
Unit 8 — 可观测性与离线评测共享层（unit8_shared.py）
====================================================
这个模块只做纯数据处理和逻辑封装，完全不依赖网络请求。

五层职责：
    1. EvalCase 数据契约     — JSON 文件到 Python 对象的映射
    2. Trace event 事件契约  — 事件类型 + 必填字段的规范（每类 event 字段稳定）
    3. judge_answer()        — 离线规则评测（关键词 + 长度约束）
    4. run_with_retry()      — 可注入依赖的重试编排器（可离线测试）
    5. 聚合与报告            — aggregate / build_report / render_summary

为什么把这些逻辑从 eval_runner.py 里抽出来？
    1. 纯函数可以直接 import 并测试，无需网络请求、无需 API key
    2. eval_runner.py 只需关心"与 LLM 的交互"，职责更单一
    3. 测试可以直接传入 mock call_fn，验证重试逻辑而不触发真实请求
    4. 每一类 event 的契约、每一类结果的字段都在这里有明确定义

三组核心概念：
    trace  = 为了复盘"单次请求发生了什么"（事后排查用）
    eval   = 为了验证"一批 case 的通过率是否达标"（回归用）
    report = 为了回答"这次改动让系统变好了还是变坏了"（比较用）

这三组产物服务不同目的，不能混用也不能合并。
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from time import perf_counter
from typing import Any, Callable

THIS_DIR = Path(__file__).resolve().parent
DATA_DIR = THIS_DIR / "data"
EVAL_CASES_FILE = DATA_DIR / "eval_cases.json"

# ================================================================
# 事件类型常量与必填字段契约
# ================================================================

VALID_EVENT_TYPES: frozenset[str] = frozenset({
    "request_start",
    "request_ok",
    "request_error",
    "retry_scheduled",
    "eval_case",
    "report_written",
})

# 每类 event 必须包含哪些字段（静态契约）
# 作用：写入 trace 时先校验，防止"字段打错名字却悄悄写进去"的问题
REQUIRED_EVENT_FIELDS: dict[str, frozenset[str]] = {
    "request_start":  frozenset({"request_id", "prompt"}),
    "request_ok":     frozenset({"request_id", "attempt", "latency_ms", "prompt", "answer"}),
    "request_error":  frozenset({"request_id", "attempt", "latency_ms", "prompt", "error"}),
    "retry_scheduled": frozenset({"request_id", "attempt", "wait_secs"}),
    "eval_case":      frozenset({"request_id", "case_id", "passed", "attempt", "latency_ms"}),
    "report_written": frozenset({"report_path", "total", "passed", "pass_rate"}),
}

REQUIRED_EVAL_CASE_FIELDS: frozenset[str] = frozenset({
    "case_id", "prompt", "must_include", "must_not_include", "max_chars",
})

REQUIRED_EVAL_DATA_KEYS: frozenset[str] = frozenset({"cases"})


# ================================================================
# 数据契约：EvalCase（评测输入）
# ================================================================

@dataclass
class EvalCase:
    """
    单条评测 case 的完整数据契约。

    字段设计原因：
        case_id          — 唯一标识，用于 report 追踪失败 case
        prompt           — 发给模型的用户消息
        must_include     — 答案里必须出现的词（用于检测该说的说了没）
        must_not_include — 答案里不能出现的词（用于检测指令遵守）
        max_chars        — 最大字符数（用于检测是否啰嗦）
        category         — case 分类，便于按类统计通过率
        expected_behavior — 对期望行为的自然语言说明（教学用）
        teaching_note    — 这条 case 的教学价值说明

    为什么要 must_include + must_not_include + max_chars 三个维度？
        - must_include:     检测"该说的信息是否完整"
        - must_not_include: 检测"指令遵守情况"，比如禁止用代码块
        - max_chars:        检测"是否遵守了输出长度约束"
        三个维度互不覆盖，合起来才能代表"一条 case 通过"的完整标准。
    """
    case_id: str
    prompt: str
    must_include: list[str]
    must_not_include: list[str]
    max_chars: int
    category: str = "general"
    expected_behavior: str = ""
    teaching_note: str = ""


# ================================================================
# 数据契约：EvalResult（评测输出）
# ================================================================

@dataclass
class EvalResult:
    """
    单条 case 评测的完整结果——trace event + 评测判决的合并快照。

    字段设计原因：
        case_id     — 与 EvalCase 一一对应，用于 report 追踪
        passed      — 判决结果（true = 通过所有规则）
        attempt     — 第几次请求才成功（>1 说明发生了重试）
        latency_ms  — 成功那次的延迟（ms）
        answer      — 模型实际输出（用于调试和人工复查）
        reasons     — 未通过时每条规则的失败原因

    attempt 字段的特别用处：
        attempt=1  → 一次成功，正常
        attempt=2  → 重试了一次，轻微不稳定
        attempt=MAX → 几乎失败，需要关注
        观察全部 case 的 attempt 分布，才能真正判断系统稳定性。
    """
    case_id: str
    passed: bool
    attempt: int
    latency_ms: float
    answer: str
    reasons: list[str] = field(default_factory=list)


def eval_case_to_dict(case: EvalCase) -> dict[str, Any]:
    """把 EvalCase 序列化为字典（可用于 JSON 保存或测试比对）。"""
    return asdict(case)


def eval_case_from_dict(data: dict[str, Any]) -> EvalCase:
    """从字典还原 EvalCase（从 JSON 文件加载时使用）。"""
    return EvalCase(
        case_id=str(data["case_id"]),
        prompt=str(data["prompt"]),
        must_include=list(data.get("must_include", [])),
        must_not_include=list(data.get("must_not_include", [])),
        max_chars=int(data["max_chars"]),
        category=str(data.get("category", "general")),
        expected_behavior=str(data.get("expected_behavior", "")),
        teaching_note=str(data.get("teaching_note", "")),
    )


def eval_result_to_dict(result: EvalResult) -> dict[str, Any]:
    """把 EvalResult 序列化为字典（用于写入 trace / report）。"""
    return asdict(result)


# ================================================================
# 数据文件加载与校验
# ================================================================

def load_eval_cases(file_path: Path = EVAL_CASES_FILE) -> dict[str, Any]:
    """
    加载并校验 eval_cases.json。

    为什么要主动校验？
        数据文件常被手动编辑。缺少必要字段时，运行时会报"KeyError"，
        非常难以定位问题。主动校验把"数据格式错误"和"逻辑 bug"清楚隔离。
    """
    raw = json.loads(file_path.read_text(encoding="utf-8"))
    validate_eval_cases(raw)
    return raw


def validate_eval_cases(data: dict[str, Any]) -> None:
    """
    校验 eval_cases.json 的结构完整性。

    被动测试模式：传入一个 dict，校验失败抛 ValueError。
    可以在单元测试中直接调用，无需文件系统。
    """
    missing = REQUIRED_EVAL_DATA_KEYS - set(data.keys())
    if missing:
        raise ValueError(f"eval_cases.json 缺少必要字段：{missing}")
    if not isinstance(data.get("cases"), list) or len(data["cases"]) == 0:
        raise ValueError("eval_cases.json cases 必须是非空列表")
    for i, case in enumerate(data["cases"]):
        missing_fields = REQUIRED_EVAL_CASE_FIELDS - set(case.keys())
        if missing_fields:
            raise ValueError(
                f"eval_cases.json cases[{i}] 缺少字段：{sorted(missing_fields)}"
            )


# ================================================================
# Trace Event 契约：校验与构造
# ================================================================

def validate_trace_event(event_type: str, payload: dict[str, Any]) -> None:
    """
    校验 trace event 是否符合契约。

    为什么在写 trace 之前校验？
        如果字段名打错（例如把 request_id 写成 requestId），
        数据写进文件后完全不会报错——但之后分析日志时字段对不上，
        让 grep / jq 等工具完全失效。
        写入前校验把"字段打错"这类 bug 变成立即可见的 RuntimeError。

    为什么允许 extra 字段？
        payload 可以携带比"必填字段"更多的内容，这没有问题。
        只要必填字段存在，trace 就能被分析工具正常处理。
    """
    if event_type not in VALID_EVENT_TYPES:
        raise ValueError(
            f"event_type {event_type!r} 不在已知事件类型列表中。\n"
            f"合法值：{sorted(VALID_EVENT_TYPES)}"
        )
    required = REQUIRED_EVENT_FIELDS.get(event_type, frozenset())
    missing = required - set(payload.keys())
    if missing:
        raise ValueError(
            f"event_type={event_type!r} 缺少必填字段：{sorted(missing)}\n"
            f"当前 payload 字段：{sorted(payload.keys())}"
        )


def build_trace_record(event_type: str, payload: dict[str, Any]) -> dict[str, Any]:
    """
    构造标准化的 trace record。

    schema（所有 record 都有）：
        timestamp   — ISO 8601 时间戳（便于按时间排序和筛选）
        event_type  — 事件类型（便于 grep / JQ 过滤）
        + payload 里的所有字段

    为什么不在每个调用点手工拼字典？
        保证所有 trace record 的 key 顺序和结构完全一致，
        便于后期用脚本批量分析。
    """
    from datetime import datetime
    return {
        "timestamp": datetime.now().isoformat(),
        "event_type": event_type,
        **payload,
    }


# ================================================================
# 规则评测：judge_answer()
# ================================================================

def judge_answer(case: EvalCase, answer: str) -> dict[str, Any]:
    """
    对一条 case 做最小规则评测，返回 {passed: bool, reasons: list[str]}。

    三条规则的顺序：
        1. must_include:     关键词必须出现（大小写不敏感）
        2. must_not_include: 禁止词不能出现（大小写不敏感）
        3. max_chars:        字符数不超过上限

    为什么用规则评测而不是 LLM-as-a-Judge？
        Phase 1 的目标是"建立最小评测闭环"，不是追求最准确的评测方法。
        规则评测有三个明显优势：
            1. 简单：新人可以直接读懂每条规则在测什么
            2. 可复现：同样的 case + 同样的输出，永远同样的判决
            3. 可离线：不需要二次 LLM 请求，成本是 0

        有了规则评测闭环，你才能在改 Prompt / 改模型时看到量化差异。
        LLM-as-a-Judge 是后续进阶，不是 Phase 1 的入口。

    返回 dict 而不是 bool 的原因：
        仅返回 True/False 无法告诉你是哪条规则失败了。
        单独的失败原因是"下一轮 Prompt 改进"的直接输入。
    """
    answer_lower = answer.lower()
    passed = True
    reasons: list[str] = []

    # 规则 1：必须包含的关键词
    for keyword in case.must_include:
        if keyword.lower() not in answer_lower:
            passed = False
            reasons.append(f"缺少关键词：{keyword!r}")

    # 规则 2：不能包含的内容
    for keyword in case.must_not_include:
        if keyword.lower() in answer_lower:
            passed = False
            reasons.append(f"出现了不应出现的内容：{keyword!r}")

    # 规则 3：字符数约束
    if len(answer) > case.max_chars:
        passed = False
        reasons.append(f"输出过长：{len(answer)} 字符 > 上限 {case.max_chars}")

    return {"passed": passed, "reasons": reasons}


# ================================================================
# 重试编排：run_with_retry()
# ================================================================

def run_with_retry(
    call_fn: Callable[[], str],
    request_id: str,
    prompt: str,
    max_retries: int = 2,
    sleep_fn: Callable[[float], None] = time.sleep,
    log_fn: Callable[[str, dict[str, Any]], None] | None = None,
) -> tuple[str, float, int]:
    """
    可注入依赖的重试编排器。

    参数设计说明：
        call_fn      — 生产代码传入 lambda: self._call_api(prompt)
                       测试代码传入 lambda: "mock answer" 或模拟失败的函数
        sleep_fn     — 生产代码传入 time.sleep（真实等待）
                       测试代码传入 lambda t: None（跳过等待）
        log_fn       — 生产代码传入 logger.write（写 trace）
                       测试代码传入 list.append 捕获日志（验证事件类型）

    返回：(answer, total_latency_ms, attempts_used)
        total_latency_ms — 从第一次尝试到成功的总耗时（毫秒）
        attempts_used    — 成功时是第几次尝试（1 = 一次成功，2 = 重试一次）

    为什么 attempt 本身是质量信号？
        - attempt=1：请求稳定，正常
        - attempt=2：偶发失败，需要关注
        - attempt=MAX 且仍然失败：请求不可靠，系统有问题
        只看"最终是否成功"会掩盖这些信号。

    退避策略：第 N 次失败后等待 N 秒（线性退避，简单但有效）
        第 1 次失败 → 等 1 秒再试
        第 2 次失败 → 触达上限，直接抛出

    为什么把这个函数放在 unit8_shared 而不是 eval_runner？
        这样测试代码可以直接构造 mock call_fn 来验证重试逻辑，
        完全不需要 OpenAI client，也不需要任何网络请求。
        "可注入依赖"是让业务逻辑变得可测的核心技巧。
    """
    t_start = perf_counter()

    for attempt in range(1, max_retries + 1):
        t_attempt = perf_counter()
        try:
            answer = call_fn()
            latency_ms = round((perf_counter() - t_attempt) * 1000, 2)

            if log_fn is not None:
                log_fn("request_ok", {
                    "request_id": request_id,
                    "attempt": attempt,
                    "latency_ms": latency_ms,
                    "prompt": prompt,
                    "answer": answer,
                })

            total_latency_ms = round((perf_counter() - t_start) * 1000, 2)
            return answer, total_latency_ms, attempt

        except Exception as error:
            latency_ms = round((perf_counter() - t_attempt) * 1000, 2)

            if log_fn is not None:
                log_fn("request_error", {
                    "request_id": request_id,
                    "attempt": attempt,
                    "latency_ms": latency_ms,
                    "prompt": prompt,
                    "error": f"{type(error).__name__}: {error}",
                })

            if attempt >= max_retries:
                raise RuntimeError(
                    f"request_id={request_id!r} 在 {max_retries} 次尝试后仍然失败。\n"
                    f"最后一次错误：{type(error).__name__}: {error}"
                ) from error

            wait = float(attempt)  # 线性退避：失败第 N 次，等 N 秒
            if log_fn is not None:
                log_fn("retry_scheduled", {
                    "request_id": request_id,
                    "attempt": attempt,
                    "wait_secs": wait,
                })
            sleep_fn(wait)

    # 理论上不可达，但 mypy 需要保证所有路径有返回值
    raise RuntimeError("run_with_retry: 控制流不应执行到这里")


# ================================================================
# 聚合统计
# ================================================================

def calc_avg_latency(results: list[EvalResult]) -> float:
    """
    计算所有成功 case 的平均延迟（ms）。

    为什么 avg latency 和 pass rate 是两个独立指标？
        pass rate 高但 latency 也高 → 可能有大量慢请求拖累体验
        pass rate 正常但 avg latency 突然上升 → 可能有基础设施问题
        两个指标需要一起看，才能判断"系统是否真的健康"。
    """
    if not results:
        return 0.0
    return round(sum(r.latency_ms for r in results) / len(results), 2)


def calc_pass_rate(results: list[EvalResult]) -> float:
    """
    计算 pass rate（0.0-1.0）。

    为什么是 0-1 而不是百分比？
        0-1 格式便于程序做阈值判断，例如 pass_rate < 0.9 触发告警。
        人类读报告时可以在 render_report_summary 里格式化成 90.0%。
    """
    if not results:
        return 0.0
    return round(sum(1 for r in results if r.passed) / len(results), 4)


def aggregate_results(results: list[EvalResult]) -> dict[str, Any]:
    """
    对一批 EvalResult 做统计聚合。

    返回：
        total         — case 总数
        passed        — 通过数
        failed        — 失败数
        pass_rate     — 通过率 0-1
        avg_latency_ms — 平均延迟
        total_attempts — 所有 case 的 attempt 之和
        retried_cases — 发生重试（attempt > 1）的 case 数
        failed_case_ids — 失败的 case_id 列表

    为什么需要 retried_cases 而不只是 total_attempts？
        retried_cases 直接告诉你"有多少 case 不稳定"，
        total_attempts 告诉你"总共浪费了多少次请求"。
        两者结合才能评估网络稳定性和模型响应稳定性。
    """
    total = len(results)
    passed = sum(1 for r in results if r.passed)
    failed = total - passed
    return {
        "total": total,
        "passed": passed,
        "failed": failed,
        "pass_rate": calc_pass_rate(results),
        "avg_latency_ms": calc_avg_latency(results),
        "total_attempts": sum(r.attempt for r in results),
        "retried_cases": sum(1 for r in results if r.attempt > 1),
        "failed_case_ids": [r.case_id for r in results if not r.passed],
    }


# ================================================================
# 报告 Payload 构造
# ================================================================

def build_report_payload(model: str, results: list[EvalResult]) -> dict[str, Any]:
    """
    构造完整的报告 payload，作为 report_*.json 的内容。

    报告 schema（所有字段都必须存在）：
        model           — 使用的模型名称（便于版本对比）
        total           — case 总数
        passed          — 通过数
        failed          — 失败数
        pass_rate       — 通过率（0-1）
        avg_latency_ms  — 平均延迟（毫秒）
        total_attempts  — 所有 case 的请求次数之和
        retried_cases   — 发生重试的 case 数
        failed_case_ids — 失败的 case_id 列表
        results         — 每条 case 的详细结果列表

    为什么把 model 写进 report？
        改模型之后跑同一套 case，对比两份 report，
        model 字段直接告诉你差别来自哪里。
        这是"可比较报告"的最基本要求。

    为什么需要 failed_case_ids？
        翻到最后不用逐条找，直接定位失败 case。
        对于有几十上百条 case 的评测集尤其重要。
    """
    from datetime import datetime

    stats = aggregate_results(results)
    return {
        "model": model,
        "timestamp": datetime.now().isoformat(),
        **stats,
        "results": [eval_result_to_dict(r) for r in results],
    }


# ================================================================
# 报告渲染（教学友好的文本输出）
# ================================================================

def render_report_summary(report: dict[str, Any]) -> list[str]:
    """
    把报告 payload 渲染成人类可读的摘要行。

    返回 list[str] 而不是直接 print 的原因：
        1. 调用方可以选择 print() 或 join 后写入文件或日志
        2. 测试可以检查特定行的内容而不依赖 stdout 捕获

    渲染格式设计原则：
        - 最重要的信息（通过率、失败列表）放最靠前
        - 次要信息（延迟、重试）放后面
        - 每条失败 case 单独一行，附上原因（便于快速定位）
    """
    lines: list[str] = []
    pass_pct = round(report.get("pass_rate", 0) * 100, 1)
    lines.append(f"模型：{report.get('model', '?')}")
    lines.append(
        f"通过：{report.get('passed', '?')} / {report.get('total', '?')}"
        f"  （{pass_pct}%）"
    )
    lines.append(
        f"平均延迟：{report.get('avg_latency_ms', '?')} ms  "
        f"重试 case 数：{report.get('retried_cases', '?')}"
    )

    failed_ids = report.get("failed_case_ids", [])
    if failed_ids:
        lines.append(f"失败 case_id：{', '.join(failed_ids)}")

    for item in report.get("results", []):
        status = "PASS" if item.get("passed") else "FAIL"
        latency = item.get("latency_ms", "?")
        attempt = item.get("attempt", "?")
        line = f"  [{status}] {item.get('case_id', '?')}  {latency} ms  attempt={attempt}"
        lines.append(line)
        if not item.get("passed") and item.get("reasons"):
            for reason in item["reasons"]:
                lines.append(f"         - {reason}")

    return lines


# ================================================================
# 统计信息（用于 demo 和调试输出）
# ================================================================

def eval_stats(results: list[EvalResult]) -> dict[str, Any]:
    """
    快速统计：总数、通过、失败、稳定（attempt=1）vs 重试。

    这个函数主要给 demo.py 和交互式调试使用，
    对外提供的完整契约请用 aggregate_results()。
    """
    return {
        "total": len(results),
        "passed": sum(1 for r in results if r.passed),
        "failed": sum(1 for r in results if not r.passed),
        "stable_cases": sum(1 for r in results if r.attempt == 1),
        "retried_cases": sum(1 for r in results if r.attempt > 1),
        "avg_latency_ms": calc_avg_latency(results),
    }
