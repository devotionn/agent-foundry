"""
Unit 7 — 结构化输出共享层（unit7_shared.py）
============================================
这个模块只做纯数据处理，完全不调用 LLM API。

四层职责：
    1. 清洗层：clean_model_output()   — 去除控制字符、归一化空白
    2. 提取层：extract_json_object()  — 从原始文本里找到 JSON 块
    3. 解析层：parse_json_payload()   — json.loads，统一报错格式
    4. 校验层：validate_task_plan()   — 字段存在 + 枚举合法 + 业务约束

为什么非要四层？
    - 清洗层解决"模型输出有噪音"的问题
    - 提取层解决"模型加了 Markdown 包装"的问题
    - 解析层解决"JSON 语法错误"的问题
    - 校验层解决"格式正确但业务非法"的问题

每一层处理不同类型的错误，分开才能把"哪里出了问题"精确反馈给修复模型。
测试直接 import 这个模块，不需要任何 API Key。

核心概念：TaskPlan 是状态契约——模型输出越过这道门槛，才能被后续程序消费。
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

THIS_DIR = Path(__file__).resolve().parent
DATA_DIR = THIS_DIR / "data"
PLANNER_CASES_FILE = DATA_DIR / "planner_cases.json"

# ================================================================
# 枚举常量：schema 里的合法值集合
# ================================================================

VALID_INTENTS: frozenset[str] = frozenset({"answer", "tool", "write_note", "clarify"})
VALID_RESPONSE_MODES: frozenset[str] = frozenset({"direct", "run_tool", "ask_user"})

# ================================================================
# 数据契约：TaskPlan
# ================================================================

PLAN_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "user_goal":      {"type": "string",          "description": "用户目标的一句话概括"},
        "intent":         {"type": "string",          "enum": sorted(VALID_INTENTS),
                           "description": "意图类型：answer/tool/write_note/clarify"},
        "response_mode":  {"type": "string",          "enum": sorted(VALID_RESPONSE_MODES),
                           "description": "响应方式：direct/run_tool/ask_user"},
        "tool_name":      {"type": ["string", "null"], "description": "工具名；run_tool 模式必填"},
        "ask_back":       {"type": ["string", "null"], "description": "追问内容；ask_user 模式必填"},
        "steps":          {"type": "array",            "items": {"type": "string"},
                           "minItems": 2, "maxItems": 5,
                           "description": "2-5 条执行步骤"},
        "success_signal": {"type": "string",           "description": "判断任务成功的信号"},
        "confidence":     {"type": "number",           "minimum": 0, "maximum": 1,
                           "description": "模型对结果的置信度 0-1"},
    },
    "required": [
        "user_goal", "intent", "response_mode", "tool_name",
        "ask_back", "steps", "success_signal", "confidence",
    ],
}

REQUIRED_PLAN_FIELDS: frozenset[str] = frozenset(PLAN_SCHEMA["required"])


@dataclass
class TaskPlan:
    """
    一次任务规划的完整结构化状态——这是 Unit 7 的核心概念。

    为什么用 dataclass 而不是直接保留 dict？
        dict 是松散容器，任何人都能往里加字段或删字段。
        dataclass 是状态契约：字段固定、类型明确，
        传给任何函数，接收方都知道能拿到什么、不能拿到什么。
        这和 LangGraph 的 State schema 是同一个思想。

    字段存在的原因：
        user_goal      — 保留用户原始意图（用于后续 debug 和评测）
        intent         — 意图分类，驱动"该做什么"的路由
        response_mode  — 响应方式，驱动"怎么做"的路由
        tool_name      — run_tool 时指定工具，工作流中的分支 key
        ask_back       — ask_user 时追问内容，让模型把"需要补充"外化出来
        steps          — 执行步骤，可用于 UI 显示或子任务编排
        success_signal — 成功判断依据，可用于自动评测
        confidence     — 置信度，低置信度可触发人工确认
    """
    user_goal: str
    intent: str
    response_mode: str
    tool_name: str | None
    ask_back: str | None
    steps: list[str]
    success_signal: str
    confidence: float


def task_plan_to_dict(plan: TaskPlan) -> dict[str, Any]:
    """把 TaskPlan 转成可 JSON 序列化的字典。"""
    return asdict(plan)


def task_plan_from_dict(data: dict[str, Any]) -> TaskPlan:
    """从字典还原 TaskPlan（用于测试和持久化场景）。"""
    return TaskPlan(
        user_goal=str(data["user_goal"]),
        intent=str(data["intent"]),
        response_mode=str(data["response_mode"]),
        tool_name=data.get("tool_name"),
        ask_back=data.get("ask_back"),
        steps=list(data.get("steps", [])),
        success_signal=str(data.get("success_signal", "")),
        confidence=float(data.get("confidence", 0.0)),
    )


# ================================================================
# 数据文件加载与校验
# ================================================================

REQUIRED_CASES_KEYS: frozenset[str] = frozenset({"cases", "valid_payloads", "invalid_payloads"})


def load_planner_cases(file_path: Path = PLANNER_CASES_FILE) -> dict[str, Any]:
    """加载并校验 planner_cases.json。"""
    raw = json.loads(file_path.read_text(encoding="utf-8"))
    validate_planner_cases(raw)
    return raw


def validate_planner_cases(data: dict[str, Any]) -> None:
    """
    校验 planner_cases.json 的结构完整性。

    为什么要写这个校验？
        教学数据文件经常被手动修改——一旦缺少关键字段，
        运行时报错会很难懂。主动校验可以把"数据结构不对"
        和"逻辑本身有 bug"这两种错误清楚地区分开。
    """
    missing = REQUIRED_CASES_KEYS - set(data.keys())
    if missing:
        raise ValueError(f"planner_cases.json 缺少必要字段：{missing}")
    if not isinstance(data.get("cases"), list) or len(data["cases"]) == 0:
        raise ValueError("planner_cases.json cases 必须是非空列表")
    if not isinstance(data.get("valid_payloads"), list) or len(data["valid_payloads"]) == 0:
        raise ValueError("planner_cases.json valid_payloads 必须是非空列表")
    if not isinstance(data.get("invalid_payloads"), list) or len(data["invalid_payloads"]) == 0:
        raise ValueError("planner_cases.json invalid_payloads 必须是非空列表")


# ================================================================
# 第一层：清洗层 — clean_model_output()
# ================================================================

def clean_model_output(text: str) -> str:
    """
    清洗模型原始输出。

    这一层解决"噪音"问题：
    - 首尾空白（tab、换行、空格）
    - 全角引号（"" -> ""）有时模型会用中文引号包裹字符串键

    为什么需要专门的清洗层？
        JSON 标准对空白和引号有严格要求。
        模型输出的小噪音——比如首尾加了个空行——
        不应该让后续的 JSON 提取直接失败。
        清洗层让后续层只需要关心核心问题。
    """
    text = text.strip()
    # 全角引号替换为标准双引号（中文输入法常见问题）
    text = text.replace("\u201c", '"').replace("\u201d", '"')
    # 全角冒号/逗号（有时出现在 JSON key-value 之间）
    text = text.replace("\uff1a", ":").replace("\uff0c", ",")
    return text


# ================================================================
# 第二层：提取层 — extract_json_object()
# ================================================================

def extract_json_object(text: str) -> str:
    """
    从模型输出的原始文本中提取 JSON 主体。

    防御的典型情况：
    1. 用 Markdown 代码块包裹：```json { ... } ```
    2. JSON 前有解释文字："好的，这是结果：{ ... }"
    3. JSON 后有注释："注意：以上是规划结果"
    4. 只有 JSON 本体（最理想情况，也要处理）

    为什么不直接 json.loads(text)？
        模型"偶尔不遵守只输出 JSON"的指令是已知问题，
        尤其在首次调用或模型在思考时。
        直接 loads 会让这类错误一律报 JSONDecodeError，
        掩盖了真正的原因（格式包装）。
        单独一层提取，可以精确报告"找不到 JSON 块"。
    """
    cleaned = clean_model_output(text)

    # 步骤 1：去掉 Markdown 代码块包装
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned).strip()
        cleaned = re.sub(r"\s*```$", "", cleaned).strip()

    # 步骤 2：用正则定位最外层 {} JSON 对象
    match = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if not match:
        raise ValueError(
            f"在模型输出中找不到 JSON 对象。\n"
            f"原始文本（前 200 字）：{text[:200]!r}"
        )
    return match.group(0)


# ================================================================
# 第三层：解析层 — parse_json_payload()
# ================================================================

def parse_json_payload(json_text: str) -> dict[str, Any]:
    """
    把 JSON 字符串解析为 Python dict。

    这是单独一层的原因：
    - 把 JSONDecodeError 包装成更友好的报错信息
    - 明确区分"提取成功但语法错误"和"根本没找到 JSON"

    注意：这一步成功只说明 JSON 语法正确，
    不代表业务含义正确——那是校验层的事。
    """
    try:
        result = json.loads(json_text)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"JSON 语法错误（{exc.msg}，位置 {exc.pos}）。\n"
            f"原文：{json_text[:200]!r}"
        ) from exc
    if not isinstance(result, dict):
        raise ValueError(
            f"JSON 解析结果应为 object（{{...}}），实际是 {type(result).__name__}。"
        )
    return result


# ================================================================
# 第四层：校验层 — validate_task_plan()
# ================================================================

def validate_required_fields(payload: dict[str, Any]) -> None:
    """
    校验所有必填字段是否存在。

    为什么单独一步？
    如果字段根本不存在，后面的枚举/约束校验会报 KeyError，
    错误信息更难懂。先做存在性检查，报错信息一目了然。
    """
    missing = REQUIRED_PLAN_FIELDS - set(payload.keys())
    if missing:
        raise ValueError(f"TaskPlan 缺少必填字段：{sorted(missing)}")


def validate_enum_fields(payload: dict[str, Any]) -> None:
    """
    校验枚举字段的值是否在允许范围内。

    为什么 intent 和 response_mode 要用枚举？
    因为程序后续要对这两个字段做 if/switch 路由。
    如果值不在预期清单里，路由会静默走到默认分支，
    不会报错但也不会执行你期望的逻辑——这是最难查的 bug。
    """
    intent = payload.get("intent")
    if intent not in VALID_INTENTS:
        raise ValueError(
            f"intent 值 {intent!r} 不合法，"
            f"必须是 {sorted(VALID_INTENTS)} 之一。"
        )
    mode = payload.get("response_mode")
    if mode not in VALID_RESPONSE_MODES:
        raise ValueError(
            f"response_mode 值 {mode!r} 不合法，"
            f"必须是 {sorted(VALID_RESPONSE_MODES)} 之一。"
        )


def validate_field_constraints(payload: dict[str, Any]) -> None:
    """
    校验字段之间的业务约束。

    为什么这不能和枚举校验合并？
        枚举校验只管"这个字段自己是否合法"。
        业务约束管"这些字段组合在一起是否成立"。
        两类错误写在一起，报错时难以区分是哪种问题，
        反馈给修复模型时信息也更模糊。

    三条约束：
        1. steps 必须有 2-5 条（太少说明没有实质规划，太多说明规划粒度太细）
        2. confidence 必须在 0-1 之间（LLM 数字幻觉的常见问题）
        3. run_tool 模式必须提供 tool_name（否则后续工具调用无法路由）
        4. ask_user 模式必须提供 ask_back（否则"追问"是空洞的）
    """
    steps = payload.get("steps", [])
    if not isinstance(steps, list) or len(steps) < 2:
        raise ValueError(f"steps 至少需要 2 条，当前 {len(steps) if isinstance(steps, list) else 'None'} 条。")
    if len(steps) > 5:
        raise ValueError(f"steps 最多 5 条，当前 {len(steps)} 条。")

    confidence = payload.get("confidence")
    if not isinstance(confidence, (int, float)) or not (0 <= float(confidence) <= 1):
        raise ValueError(f"confidence 必须是 0-1 之间的数字，当前值：{confidence!r}。")

    mode = payload.get("response_mode")
    if mode == "run_tool" and not payload.get("tool_name"):
        raise ValueError(
            "response_mode=run_tool 时必须提供非空的 tool_name。\n"
            "原因：run_tool 模式代表需要调用外部工具，没有工具名就无法路由。"
        )
    if mode == "ask_user" and not payload.get("ask_back"):
        raise ValueError(
            "response_mode=ask_user 时必须提供非空的 ask_back。\n"
            "原因：ask_user 代表需要向用户追问，没有追问内容就是空追问。"
        )


def validate_task_plan(payload: dict[str, Any]) -> TaskPlan:
    """
    完整校验流程的统一入口：存在性 → 枚举 → 业务约束 → 构造 TaskPlan。

    这个函数是"格式正确的 JSON"到"可信任的程序状态"的边界门。
    越过这个门的 TaskPlan，后续代码可以直接使用它的字段做路由和执行，
    不需要再加防御性判断。

    返回 TaskPlan 而不是 dict 的原因：
        TaskPlan 是状态契约，字段固定，接收方不需要猜"这个 dict 里有什么"。
    """
    validate_required_fields(payload)
    validate_enum_fields(payload)
    validate_field_constraints(payload)

    return TaskPlan(
        user_goal=str(payload["user_goal"]).strip(),
        intent=payload["intent"],
        response_mode=payload["response_mode"],
        tool_name=payload.get("tool_name") or None,
        ask_back=payload.get("ask_back") or None,
        steps=[str(s).strip() for s in payload["steps"]],
        success_signal=str(payload.get("success_signal", "")).strip(),
        confidence=float(payload["confidence"]),
    )


# ================================================================
# 消息构建：build_plan_messages / build_repair_messages
# ================================================================

def build_plan_messages(user_request: str, system_prompt: str) -> list[dict[str, str]]:
    """
    构建第一次规划请求的 messages 列表。

    设计要点：
    - system 消息包含完整的 schema 约束——这是"要求模型输出 JSON"的核心
    - user 消息只包含用户请求——职责清晰
    """
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user",   "content": f"用户请求：{user_request}"},
    ]


def build_repair_messages(
    user_request: str,
    previous_output: str,
    error_message: str,
    system_prompt: str,
) -> list[dict[str, str]]:
    """
    构建修复重试的 messages 列表，把上一次的错误信息显式反馈给模型。

    为什么这个函数独立存在？
        修复请求和初始请求不一样：
        - 它必须告诉模型"哪里错了"（error_message）
        - 它必须告诉模型"上次输出长什么样"（previous_output）
        - 这样模型才能针对性修复，而不是重新生成一个可能完全不同的结果

        如果只是重新发一次初始请求（blinded retry），
        模型可能犯同样的错，甚至生成更不稳定的结果。

    消息结构：
        [system] 原始 schema 约束（不变）
        [user]   原始请求（不变）
        [assistant]  上次输出（让模型知道自己说了什么）
        [user]   明确的错误报告 + 修复指令
    """
    return [
        {"role": "system",    "content": system_prompt},
        {"role": "user",      "content": f"用户请求：{user_request}"},
        {"role": "assistant", "content": previous_output},
        {
            "role": "user",
            "content": (
                "你上一次输出的 JSON 不符合要求，需要修复。\n"
                f"错误原因：{error_message}\n\n"
                "请仔细阅读上面的 schema 约束，只输出修正后的 JSON，不要解释。"
            ),
        },
    ]


# ================================================================
# 输出与调试：render_task_plan / build_validation_report
# ================================================================

def render_task_plan(plan: TaskPlan) -> str:
    """
    把 TaskPlan 渲染成教学友好的可读格式。

    为什么不直接用 json.dumps？
        dumps 输出的是机器格式，字段平铺，看不出逻辑分组。
        render 用缩进和标签明确区分：路由信息、执行信息、元信息，
        让新手一眼看出 TaskPlan 里哪些字段影响"往哪走"，哪些影响"怎么做"。
    """
    lines = [
        "── 路由信息 ───────────────────────────",
        f"  intent        : {plan.intent}",
        f"  response_mode : {plan.response_mode}",
        f"  tool_name     : {plan.tool_name or '(无)'}",
        f"  ask_back      : {plan.ask_back or '(无)'}",
        "── 执行信息 ───────────────────────────",
        f"  user_goal     : {plan.user_goal}",
    ]
    for i, step in enumerate(plan.steps, 1):
        lines.append(f"  步骤 {i}         : {step}")
    lines += [
        f"  success_signal: {plan.success_signal}",
        "── 元信息 ────────────────────────────",
        f"  confidence    : {plan.confidence:.2f}",
    ]
    return "\n".join(lines)


def build_validation_report(
    payload: dict[str, Any],
    error: Exception,
) -> dict[str, Any]:
    """
    构造结构化的校验失败报告（用于调试和日志记录）。

    为什么需要结构化报告？
        如果校验失败只是 print 错误信息，
        后续很难做自动化分析（比如统计哪类错误最常见）。
        结构化报告可以：
        - 送进评测管道做成功率统计
        - 送给修复模型时拿出 error_type 针对性提示
        - 在 demo 里展示"第几步失败"的教学信息
    """
    return {
        "success": False,
        "error_type": type(error).__name__,
        "error_message": str(error),
        "received_keys": sorted(payload.keys()),
        "missing_fields": sorted(REQUIRED_PLAN_FIELDS - set(payload.keys())),
    }


def task_plan_stats(plan: TaskPlan) -> dict[str, Any]:
    """生成教学友好的计划统计快照（用于 demo 打印状态）。"""
    return {
        "intent": plan.intent,
        "response_mode": plan.response_mode,
        "needs_tool": plan.tool_name is not None,
        "needs_clarification": plan.ask_back is not None,
        "step_count": len(plan.steps),
        "confidence": plan.confidence,
    }
