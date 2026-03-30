"""
unit14_shared.py — Unit 14 Agentic RAG 纯逻辑层
================================================
所有可测试的函数和数据类都集中在这里，无副作用，无 API 调用。

三轨架构：
  离线决策轨  route_query / should_retry_retrieval / choose_next_step
  离线评测轨  judge_answer / run_offline_eval / build_eval_summary
  运行时兼容   load_knowledge_docs / format_context_for_prompt (供 runtime 使用)

教学要点：
  1. 纯函数 → 无状态、可重复、完全可测
  2. 数据类 → 比 dict 更安全，字段一目了然，测试断言更精确
  3. 关键词规则路由 → 零成本、可预测；生产中可无缝换成 LLM 路由
  4. 质量门控 → 检索分低于阈值才触发重试，避免垃圾内容进入生成
  5. 离线评测 → 量化验证，防止回归，告别靠感觉的调优
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

# ---------------------------------------------------------------------------
# 路径设置（必须在其他 import 前完成）
# ---------------------------------------------------------------------------
UNIT14_DIR = Path(__file__).resolve().parent
PHASE2_ROOT = UNIT14_DIR.parent
for _p in (PHASE2_ROOT, UNIT14_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from shared.data_utils import load_json, read_source_documents  # noqa: E402

# ---------------------------------------------------------------------------
# §1 常量
# ---------------------------------------------------------------------------

TECH_KEYWORDS: frozenset[str] = frozenset(
    {
        "langchain",
        "langgraph",
        "rag",
        "embedding",
        "chunk",
        "state",
        "agent",
        "prompt",
        "workflow",
        "chroma",
        "faiss",
        "向量",
        "检索",
        "向量数据库",
        "切块",
        "分块",
        "工作流",
        "状态图",
        "agentic",
        "retrieval",
        "pipeline",
        "索引",
    }
)

CAREER_KEYWORDS: frozenset[str] = frozenset(
    {
        "面试",
        "简历",
        "求职",
        "作品集",
        "职业",
        "工作",
        "薪资",
        "跳槽",
        "内推",
        "offer",
        "招聘",
        "岗位",
    }
)

VALID_ROUTES: frozenset[str] = frozenset({"tech", "career", "direct"})
VALID_NEXT_STEPS: frozenset[str] = frozenset(
    {
        "answer_directly",
        "rewrite_query",
        "fallback_to_direct_answer",
        "answer_with_tech_retrieval",
        "answer_with_career_retrieval",
    }
)
VALID_NORMALIZED_STEPS: frozenset[str] = frozenset({"answer", "retry", "fallback"})

DEFAULT_RETRY_THRESHOLD: float = 0.1
DEFAULT_MAX_RETRIES: int = 1
JUDGE_PASS_THRESHOLD: float = 0.5

# 数据文件必填字段
REQUIRED_ROUTE_CASE_KEYS: frozenset[str] = frozenset(
    {"case_id", "type", "question", "expected_route"}
)
REQUIRED_RETRY_CASE_KEYS: frozenset[str] = frozenset(
    {"case_id", "type", "mock_top_score", "threshold", "expected_retry"}
)
REQUIRED_NEXT_STEP_CASE_KEYS: frozenset[str] = frozenset(
    {"case_id", "type", "route", "mock_top_score", "retry_count", "max_retries", "expected_step"}
)
REQUIRED_EVAL_CASE_KEYS: frozenset[str] = frozenset(
    {"case_id", "question", "expected_keywords", "expected_route"}
)

DATA_DIR = UNIT14_DIR / "data"
KNOWLEDGE_DIR = DATA_DIR / "knowledge"

# ---------------------------------------------------------------------------
# §2 数据类
# ---------------------------------------------------------------------------

RouteType = Literal["tech", "career", "direct"]
NextStep = Literal[
    "answer_directly",
    "rewrite_query",
    "fallback_to_direct_answer",
    "answer_with_tech_retrieval",
    "answer_with_career_retrieval",
]


@dataclass
class RouteDecision:
    """路由决策结果，包含完整推理链。"""

    route: str          # "tech" | "career" | "direct"
    score_tech: int     # 命中 TECH_KEYWORDS 数量
    score_career: int   # 命中 CAREER_KEYWORDS 数量
    method: str         # 判定方法，当前固定 "keyword_count"
    reason: str         # 人类可读的推理说明


@dataclass
class RetryDecision:
    """重试决策结果。"""

    should_retry: bool
    best_score: float
    threshold: float
    reason: str


@dataclass
class NextStepDecision:
    """下一步决策结果，包含完整推理链。"""

    step: str           # 完整步骤名，如 "answer_with_tech_retrieval"
    normalized_step: str  # "answer" | "retry" | "fallback"
    route: str
    reason: str
    retry_count: int


@dataclass
class EvalResult:
    """单条评测结果。"""

    case_id: str
    route_actual: str
    route_expected: str
    route_ok: bool
    answer: str
    score: float
    passed: bool
    matched: list[str]
    missed: list[str]


@dataclass
class EvalSummary:
    """批量评测汇总。"""

    passed: int
    total: int
    failed: int
    pass_rate: float
    route_accuracy: float
    results: list[EvalResult]


# ---------------------------------------------------------------------------
# §3 数据加载与校验
# ---------------------------------------------------------------------------


def load_manual_cases(path: str | Path | None = None) -> list[dict]:
    """加载 manual_cases.json，保持向后兼容。"""
    return load_json(path or DATA_DIR / "manual_cases.json")


def load_eval_cases(path: str | Path | None = None) -> list[dict]:
    """加载 eval_cases.json，保持向后兼容。"""
    return load_json(path or DATA_DIR / "eval_cases.json")


def validate_manual_cases(cases: list[dict]) -> None:
    """校验手工测试用例，发现缺字段时抛出 ValueError。"""
    type_to_required = {
        "route": REQUIRED_ROUTE_CASE_KEYS,
        "retry": REQUIRED_RETRY_CASE_KEYS,
        "next_step": REQUIRED_NEXT_STEP_CASE_KEYS,
    }
    for i, case in enumerate(cases):
        case_type = case.get("type", "")
        if case_type not in type_to_required:
            raise ValueError(
                f"manual_cases[{i}] 有未知类型 {case_type!r}，"
                f"合法值：{sorted(type_to_required)}"
            )
        required = type_to_required[case_type]
        missing = required - case.keys()
        if missing:
            raise ValueError(
                f"manual_cases[{i}] (type={case_type!r}) 缺少字段：{sorted(missing)}"
            )
        # 路由校验
        if case_type == "route":
            expected = case.get("expected_route", "")
            if expected not in VALID_ROUTES:
                raise ValueError(
                    f"manual_cases[{i}] expected_route={expected!r} 不在 {VALID_ROUTES}"
                )
        # 下一步校验
        if case_type == "next_step":
            step = case.get("expected_step", "")
            if step not in VALID_NORMALIZED_STEPS:
                raise ValueError(
                    f"manual_cases[{i}] expected_step={step!r} 不在 {VALID_NORMALIZED_STEPS}"
                )


def validate_eval_cases(cases: list[dict]) -> None:
    """校验离线评测用例。"""
    for i, case in enumerate(cases):
        missing = REQUIRED_EVAL_CASE_KEYS - case.keys()
        if missing:
            raise ValueError(
                f"eval_cases[{i}] 缺少字段：{sorted(missing)}"
            )
        route = case.get("expected_route", "")
        if route not in VALID_ROUTES:
            raise ValueError(
                f"eval_cases[{i}] expected_route={route!r} 不在 {VALID_ROUTES}"
            )
        if not isinstance(case.get("expected_keywords"), list):
            raise ValueError(
                f"eval_cases[{i}] expected_keywords 必须是列表"
            )


# ---------------------------------------------------------------------------
# §4 路由逻辑
# ---------------------------------------------------------------------------


def route_query(question: str) -> str:
    """
    把问题路由到正确的知识库。返回 "tech" | "career" | "direct"。

    当前实现：关键词计数（规则引擎，零 API 成本，结果完全可预测）。
    生产升级路径：把本函数替换为 route_query_llm()，接口保持不变。
    """
    decision = route_query_with_decision(question)
    return decision.route


def route_query_with_decision(question: str) -> RouteDecision:
    """路由决策，返回携带完整推理链的 RouteDecision。"""
    lowered = question.lower()
    tech_score = sum(1 for kw in TECH_KEYWORDS if kw in lowered)
    career_score = sum(1 for kw in CAREER_KEYWORDS if kw in lowered)

    if tech_score == 0 and career_score == 0:
        return RouteDecision(
            route="direct",
            score_tech=0,
            score_career=0,
            method="keyword_count",
            reason="无关键词命中，走直接回答路径",
        )
    if tech_score >= career_score:
        return RouteDecision(
            route="tech",
            score_tech=tech_score,
            score_career=career_score,
            method="keyword_count",
            reason=f"技术关键词({tech_score})>= 职业关键词({career_score})",
        )
    return RouteDecision(
        route="career",
        score_tech=tech_score,
        score_career=career_score,
        method="keyword_count",
        reason=f"职业关键词({career_score}) > 技术关键词({tech_score})",
    )


def build_route_explanation(question: str, expected_route: str | None = None) -> dict:
    """为教学演示生成路由解释字典（可直接序列化为 JSON）。"""
    decision = route_query_with_decision(question)
    result: dict = {
        "question": question,
        "route": decision.route,
        "score_tech": decision.score_tech,
        "score_career": decision.score_career,
        "reason": decision.reason,
    }
    if expected_route is not None:
        result["expected_route"] = expected_route
        result["correct"] = decision.route == expected_route
    return result


# ---------------------------------------------------------------------------
# §5 重试/质量门控逻辑
# ---------------------------------------------------------------------------


def should_retry_retrieval(
    hits: list[dict],
    minimum_score: float = DEFAULT_RETRY_THRESHOLD,
) -> bool:
    """
    质量门控：top-K 中最高分低于阈值则触发重试。

    hits 为空或最高分 < minimum_score → True（需要重试）
    """
    if not hits:
        return True
    best = max(float(hit.get("score", 0.0)) for hit in hits)
    return best < minimum_score


def build_retry_decision(
    hits: list[dict],
    minimum_score: float = DEFAULT_RETRY_THRESHOLD,
) -> RetryDecision:
    """返回携带推理链的重试决策。"""
    if not hits:
        return RetryDecision(
            should_retry=True,
            best_score=0.0,
            threshold=minimum_score,
            reason="检索结果为空，触发重试",
        )
    best = max(float(hit.get("score", 0.0)) for hit in hits)
    should_retry = best < minimum_score
    reason = (
        f"最高分 {best:.3f} < 阈值 {minimum_score:.3f}，触发重试"
        if should_retry
        else f"最高分 {best:.3f} >= 阈值 {minimum_score:.3f}，质量合格"
    )
    return RetryDecision(
        should_retry=should_retry,
        best_score=best,
        threshold=minimum_score,
        reason=reason,
    )


# ---------------------------------------------------------------------------
# §6 下一步决策逻辑
# ---------------------------------------------------------------------------


def choose_next_step(
    query_or_route: str,
    hits: list[dict],
    retry_count: int = 0,
    max_retries: int = DEFAULT_MAX_RETRIES,
) -> str:
    """
    综合路由 + 质量门控 → 决定下一步动作。

    query_or_route：可以是问题字符串（自动路由）或已有路由名称。
    返回 NextStep Literal 字符串。
    """
    decision = build_next_step_decision(query_or_route, hits, retry_count, max_retries)
    return decision.step


def build_next_step_decision(
    query_or_route: str,
    hits: list[dict],
    retry_count: int = 0,
    max_retries: int = DEFAULT_MAX_RETRIES,
) -> NextStepDecision:
    """complete decision with reasoning chain."""
    # 解析 route
    if query_or_route in VALID_ROUTES:
        route = query_or_route
    else:
        route = route_query(query_or_route)

    # direct route → 直接回答，不检索
    if route == "direct":
        return NextStepDecision(
            step="answer_directly",
            normalized_step="answer",
            route=route,
            reason="路由为 direct，不需要检索",
            retry_count=retry_count,
        )

    # 检查质量门控
    retry_dec = build_retry_decision(hits)
    if not retry_dec.should_retry:
        step = f"answer_with_{route}_retrieval"
        return NextStepDecision(
            step=step,
            normalized_step="answer",
            route=route,
            reason=f"检索质量合格（{retry_dec.reason}），生成回答",
            retry_count=retry_count,
        )

    # 质量不达标 → 重试或降级
    if retry_count < max_retries:
        return NextStepDecision(
            step="rewrite_query",
            normalized_step="retry",
            route=route,
            reason=f"检索质量不达标（{retry_dec.reason}），重写查询（第{retry_count + 1}次）",
            retry_count=retry_count,
        )
    return NextStepDecision(
        step="fallback_to_direct_answer",
        normalized_step="fallback",
        route=route,
        reason=f"已达最大重试次数 {max_retries}，降级为直接回答",
        retry_count=retry_count,
    )


def normalize_step(step: str) -> str:
    """
    把完整步骤名折叠成三元分类：answer | retry | fallback

    用于测试数据 expected_step 字段，便于比较。
    """
    if step in {
        "answer_directly",
        "answer_with_tech_retrieval",
        "answer_with_career_retrieval",
    }:
        return "answer"
    if step == "rewrite_query":
        return "retry"
    return "fallback"


# ---------------------------------------------------------------------------
# §7 评测逻辑
# ---------------------------------------------------------------------------


def judge_answer(answer: str, expected_keywords: list[str]) -> dict:
    """
    关键词覆盖评分。

    空关键词列表 → score=1.0, passed=True（无约束用例视为通过）
    passed 条件：score >= JUDGE_PASS_THRESHOLD (0.5)
    """
    if not expected_keywords:
        return {"score": 1.0, "passed": True, "matched": [], "missed": []}
    matched = [kw for kw in expected_keywords if kw in answer]
    score = len(matched) / len(expected_keywords)
    return {
        "score": round(score, 2),
        "passed": score >= JUDGE_PASS_THRESHOLD,
        "matched": matched,
        "missed": [kw for kw in expected_keywords if kw not in matched],
    }


def build_eval_result(case: dict, answer: str) -> EvalResult:
    """单条评测，返回 EvalResult 数据类。"""
    question = str(case.get("question", ""))
    route_actual = route_query(question)
    route_expected = str(case.get("expected_route", route_actual))
    keywords = list(case.get("expected_keywords", []))
    judgment = judge_answer(answer, keywords)
    return EvalResult(
        case_id=str(case.get("case_id", "")),
        route_actual=route_actual,
        route_expected=route_expected,
        route_ok=route_actual == route_expected,
        answer=answer,
        score=float(judgment["score"]),
        passed=bool(judgment["passed"]),
        matched=list(judgment["matched"]),
        missed=list(judgment["missed"]),
    )


def run_offline_eval(
    cases: list[dict],
    answers: dict[str, str] | None = None,
) -> dict:
    """
    批量离线评测，保持向后兼容（返回 dict）。

    answers：{case_id → answer_string}，缺失时回退到 case 自带的 answer 字段。
    """
    summary = build_eval_summary(cases, answers)
    results_as_dicts = [
        {
            "case_id": r.case_id,
            "route_ok": r.route_ok,
            "route_actual": r.route_actual,
            "route_expected": r.route_expected,
            "answer": r.answer,
            "score": r.score,
            "passed": r.passed,
            "matched": r.matched,
            "missed": r.missed,
        }
        for r in summary.results
    ]
    return {
        "passed": summary.passed,
        "total": summary.total,
        "failed": summary.failed,
        "pass_rate": summary.pass_rate,
        "route_accuracy": summary.route_accuracy,
        "results": results_as_dicts,
        "details": results_as_dicts,
    }


def build_eval_summary(
    cases: list[dict],
    answers: dict[str, str] | None = None,
) -> EvalSummary:
    """批量离线评测，返回 EvalSummary 数据类。"""
    results: list[EvalResult] = []
    for case in cases:
        case_id = str(case.get("case_id", ""))
        answer = ""
        if answers is not None:
            answer = answers.get(case_id, "")
        if not answer:
            answer = str(case.get("answer", ""))
        results.append(build_eval_result(case, answer))

    total = len(results)
    passed = sum(1 for r in results if r.passed)
    route_ok = sum(1 for r in results if r.route_ok)
    return EvalSummary(
        passed=passed,
        total=total,
        failed=total - passed,
        pass_rate=round(passed / total, 2) if total else 0.0,
        route_accuracy=round(route_ok / total, 2) if total else 0.0,
        results=results,
    )


# ---------------------------------------------------------------------------
# §8 知识库加载（供 runtime 使用）
# ---------------------------------------------------------------------------


def load_knowledge_docs(route: str | None = None) -> list[dict]:
    """
    从 data/knowledge/ 加载 Markdown 文档，返回带 id/source/content 的列表。

    route="tech"    → 只加载 tech-kb.md
    route="career"  → 只加载 career-kb.md
    route=None      → 加载全部
    """
    if not KNOWLEDGE_DIR.exists():
        return []
    all_docs = read_source_documents(KNOWLEDGE_DIR)
    if route is None:
        return all_docs
    prefix = f"{route}-"
    return [doc for doc in all_docs if Path(doc.get("source", "")).name.startswith(prefix)]


def format_context_for_prompt(hits: list[dict]) -> str:
    """
    把 rank_texts() 返回的 hits 拼接成可注入 Prompt 的上下文字符串。

    每个 hit 贡献一个段落，以分隔线隔开。
    """
    if not hits:
        return "(无相关内容)"
    parts: list[str] = []
    for i, hit in enumerate(hits, start=1):
        content = str(hit.get("content", hit.get("text", "")))
        source = str(hit.get("source", ""))
        score = float(hit.get("score", 0.0))
        header = f"[{i}] source={source} score={score:.3f}"
        parts.append(f"{header}\n{content}")
    return "\n---\n".join(parts)


# ---------------------------------------------------------------------------
# §9 渲染助手（不含 print，返回字符串列表，供 UI/demo 使用）
# ---------------------------------------------------------------------------


def render_route_decision(decision: RouteDecision) -> list[str]:
    """生成路由决策的可读摘要行列表。"""
    return [
        f"route      : {decision.route}",
        f"score_tech : {decision.score_tech}",
        f"score_career: {decision.score_career}",
        f"reason     : {decision.reason}",
        f"method     : {decision.method}",
    ]


def render_retry_decision(decision: RetryDecision) -> list[str]:
    """生成重试决策的可读摘要。"""
    return [
        f"should_retry: {decision.should_retry}",
        f"best_score  : {decision.best_score:.3f}",
        f"threshold   : {decision.threshold:.3f}",
        f"reason      : {decision.reason}",
    ]


def render_next_step_decision(decision: NextStepDecision) -> list[str]:
    """生成下一步决策的可读摘要行列表。"""
    return [
        f"step            : {decision.step}",
        f"normalized_step : {decision.normalized_step}",
        f"route           : {decision.route}",
        f"retry_count     : {decision.retry_count}",
        f"reason          : {decision.reason}",
    ]


def render_eval_summary(summary: EvalSummary) -> list[str]:
    """生成评测汇总的可读摘要行列表。"""
    lines = [
        f"passed        : {summary.passed}/{summary.total}",
        f"pass_rate     : {summary.pass_rate:.0%}",
        f"route_accuracy: {summary.route_accuracy:.0%}",
        "",
    ]
    for r in summary.results:
        mark = "OK  " if r.passed else "FAIL"
        lines.append(
            f"  {mark} [{r.case_id}] score={r.score:.2f} "
            f"matched={r.matched} missed={r.missed}"
        )
    return lines


def render_graph_snapshot(
    question: str,
    route: str,
    hits: list[dict],
    answer: str,
) -> list[str]:
    """为 runtime demo 生成图快照的可读摘要。"""
    best_score = max((float(h.get("score", 0.0)) for h in hits), default=0.0)
    return [
        f"question   : {question}",
        f"route      : {route}",
        f"hits       : {len(hits)} chunks, best_score={best_score:.3f}",
        f"answer[:80]: {answer[:80]}{'...' if len(answer) > 80 else ''}",
    ]
