"""
Phase 2 / Unit 10 — LangChain 共享纯逻辑层（unit10_shared.py）
================================================================
这个文件是 Unit 10 的"纯函数仓库"——所有可离线测试的逻辑都放这里。

为什么要有这一层？
    Unit 10 有三条不同的教学轨道：
        概念轨    ：lcel_migration.py     — 先建立映射，不 import langchain
        离线框架轨：langchain_runtime_demo.py — 真正用 langchain_core，fake model
        真实链路轨：lcel_real_demo.py         — 真实 ChatOpenAI / DashScope

    这三条轨道都需要"加载数据文件、验证契约、构建 prompt、校验结果"。
    如果每个脚本各自实现，就会出现 3 份重复逻辑。
    把它们集中到这里，所有脚本 import 同一套函数——一处改动全部生效。

和 Unit 9 的区别：
    Unit 9 的 unit9_shared.py 服务的是运行时 session 状态管理。
    Unit 10 的 unit10_shared.py 服务的是"LangChain 概念映射与结构化输出"的教学演示。

文件结构：
    §1 路径与常量
    §2 数据文件加载与校验
    §3 Prompt case 处理
    §4 Parser case 处理（结构化输出）
    §5 LCEL 映射表
    §6 Debug / 调试视图构建
    §7 StudyCard 契约
    §8 Fake model 输出构建（离线 demo 用）
    §9 Runtime chain result 契约
    §10 Session snapshot 渲染（教学用）
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# ================================================================
# §1 路径与常量
# ================================================================

THIS_DIR = Path(__file__).resolve().parent
DATA_DIR = THIS_DIR / "data"

PROMPT_CASES_FILE = DATA_DIR / "prompt_cases.json"
PARSER_CASES_FILE = DATA_DIR / "parser_cases.json"
RUNTIME_CASES_FILE = DATA_DIR / "runtime_cases.json"

# StudyCard 的必要字段（LCEL 学习卡片契约）
STUDY_CARD_REQUIRED_KEYS: frozenset[str] = frozenset({
    "concept",
    "why_it_exists",
    "phase1_handwritten_version",
    "langchain_version",
    "pitfall",
})

# LCEL 四阶段链路名称（smoke test 可以断言这些名称存在）
LCEL_STAGE_NAMES: tuple[str, ...] = (
    "PromptTemplate",
    "ChatModel",
    "OutputParser",
    "Structured Object",
)

# Prompt case 必须字段
REQUIRED_PROMPT_CASE_KEYS: frozenset[str] = frozenset({
    "topic", "audience", "style", "goal",
})

# Parser case 必须字段
REQUIRED_PARSER_CASE_KEYS: frozenset[str] = frozenset({
    "case_id", "raw_output",
})

# ================================================================
# §2 数据文件加载与校验
# ================================================================

def load_prompt_cases(path: Path | None = None) -> list[dict[str, str]]:
    """
    加载 prompt_cases.json。

    返回 list[dict]，每个 dict 是一个 prompt 演示 case。
    要求文件是 JSON 数组，每个元素含 topic / audience / style / goal 四个字段。

    为什么不直接 json.load？
        显式校验让"数据格式错误"和"逻辑 bug"清楚隔离。
        调用方可以假设函数返回时数据一定是合法结构。
    """
    file_path = path or PROMPT_CASES_FILE
    raw = json.loads(Path(file_path).read_text(encoding="utf-8"))
    validate_prompt_cases(raw)
    return raw


def validate_prompt_cases(data: list[Any]) -> None:
    """校验 prompt_cases.json 结构完整性，失败抛 ValueError。"""
    if not isinstance(data, list) or len(data) == 0:
        raise ValueError("prompt_cases.json 必须是非空列表")
    for i, case in enumerate(data):
        missing = REQUIRED_PROMPT_CASE_KEYS - set(case.keys())
        if missing:
            raise ValueError(f"prompt_cases[{i}] 缺少字段：{sorted(missing)}")


def load_parser_cases(path: Path | None = None) -> list[dict[str, Any]]:
    """
    加载 parser_cases.json。

    每个 case 必须有 case_id 和 raw_output。
    可选字段：expect_valid（bool）、expect_error_contains（str）。
    """
    file_path = path or PARSER_CASES_FILE
    raw = json.loads(Path(file_path).read_text(encoding="utf-8"))
    validate_parser_cases(raw)
    return raw


def validate_parser_cases(data: list[Any]) -> None:
    """校验 parser_cases.json 结构完整性，失败抛 ValueError。"""
    if not isinstance(data, list) or len(data) == 0:
        raise ValueError("parser_cases.json 必须是非空列表")
    for i, case in enumerate(data):
        missing = REQUIRED_PARSER_CASE_KEYS - set(case.keys())
        if missing:
            raise ValueError(f"parser_cases[{i}] 缺少字段：{sorted(missing)}")


def load_runtime_cases(path: Path | None = None) -> list[dict[str, Any]]:
    """
    加载 runtime_cases.json（离线框架 demo 使用的案例）。

    每个 case 至少需要 case_id 和 topic 字段。
    """
    file_path = path or RUNTIME_CASES_FILE
    raw = json.loads(Path(file_path).read_text(encoding="utf-8"))
    if not isinstance(raw, list) or len(raw) == 0:
        raise ValueError("runtime_cases.json 必须是非空列表")
    for i, case in enumerate(raw):
        if "case_id" not in case or "topic" not in case:
            raise ValueError(f"runtime_cases[{i}] 缺少 case_id 或 topic 字段")
    return raw


# ================================================================
# §3 Prompt case 处理
# ================================================================

def render_handwritten_prompt(case: dict[str, str]) -> str:
    """
    把 prompt case 渲染成"Phase 1 手写版"的 prompt 字符串。

    这是 Phase 1 里那种 f-string 手写 prompt 风格的直接等价物：
        f"系统：你是{role}导师，风格：{style}。\\n用户：{goal}"

    对应的 LangChain 版本是 ChatPromptTemplate.from_messages([...]).invoke(case)。
    两者输出语义完全等价，只是 LangChain 版本还会把字符串封装成
    ChatPromptValue（含 SystemMessage + HumanMessage），可以直接传给 ChatModel。
    """
    topic = case['topic']
    audience = case['audience']
    style = case['style']
    goal = case['goal']
    return (
        f"系统：你是一位{audience}导师，回答风格要求：{style}。\n"
        f"用户：请围绕\u201c{topic}\u201d完成任务：{goal}。"
    )


def render_lcel_prompt_equivalent(case: dict[str, str]) -> str:
    """
    展示"如果用 LangChain ChatPromptTemplate 会怎么写"的教学说明。

    不实际 import langchain，只返回等价代码字符串。
    用于 lcel_migration.py 的概念映射演示。
    """
    system = f"你是一位{case['audience']}导师，回答风格要求：{case['style']}。"
    human = "请围绕\u201c" + case['topic'] + "\u201d完成任务：" + case['goal'] + "。"
    return (
        f'# LangChain 等价写法（概念演示，不直接执行）:\n'
        f'from langchain_core.prompts import ChatPromptTemplate\n'
        f'template = ChatPromptTemplate.from_messages([\n'
        f'    ("system", "{system}"),\n'
        f'    ("human", "{human}"),\n'
        f'])\n'
        f'# template.invoke(case) 返回 ChatPromptValue，可直接传给 ChatModel'
    )


# ================================================================
# §4 Parser case 处理（结构化输出）
# ================================================================

def extract_json_object(raw_text: str) -> str:
    """
    从 LLM 原始输出中定位并提取 JSON 对象字符串。

    这是"提取层"——只做一件事：找到 JSON 对象的边界，返回原始字符串。
    不解析，不校验业务字段，只剥掉噪音包装。

    处理的噪音类型：
        • ```json\\n...\\n``` 代码块
        • ``` 代码块（无语言标注）
        • JSON 对象前后的文字说明

    为什么独立成一层？
        • 失败时只说"找不到 JSON 对象边界"，原因明确
        • 可以单独测试各种 LLM 输出格式
        • downstream 的 json.loads 可以假设输入是干净的 JSON 字符串

    对应 LangChain 里的 JsonOutputParser.parse()：
        LangChain 的 JsonOutputParser 内部也做了类似的清洗，
        但它不分层——我们拆开是为了让每步的失败都有明确的原因。
    """
    text = raw_text.strip()

    # 去掉 markdown 代码块（```json 或 ``` 开头）
    if text.startswith("```"):
        lines = text.splitlines()
        # 去掉第一行（```json 或 ```）
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        # 去掉最后一行（```）
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()

    # 定位 JSON 对象边界
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise ValueError(
            f"未找到合法 JSON 对象边界（{{ 和 }} 配对不完整）\n"
            f"原始文本前 100 字：{raw_text[:100]!r}"
        )
    return text[start: end + 1]


def parse_json_payload(json_str: str) -> dict[str, Any]:
    """
    解析 JSON 字符串，返回 Python dict。

    这是"解析层"——只做 json.loads，把语法错误单独暴露出来。

    为什么不把 extract_json_object 和 parse_json_payload 合并？
        分层让失败类型精确：
            提取失败 → "模型输出里没有 JSON 对象"
            解析失败 → "JSON 语法错误"（漏逗号、引号用错等）
        合并后只有一个通用异常，排查时分不清哪一步出问题。
    """
    try:
        result = json.loads(json_str)
    except json.JSONDecodeError as e:
        raise ValueError(f"JSON 解析失败：{e}\n输入前 200 字：{json_str[:200]!r}") from e
    if not isinstance(result, dict):
        raise ValueError(f"期望 JSON 对象（dict），实际得到 {type(result).__name__}")
    return result


# ================================================================
# §5 LCEL 映射表
# ================================================================

def lcel_mapping_table() -> list[dict[str, str]]:
    """
    Phase 1 手写版 → LangChain 框架版 的映射关系表。

    这是 Unit 10 最核心的教学载体：
    "你在 Phase 1 手写的每一层，LangChain 里都有一个名字。"

    每条映射包含：
        phase1       — Phase 1 的手写实现方式
        framework    — LangChain 对应的抽象
        why_matters  — 为什么这个映射重要（用于文档自动生成）
    """
    return [
        {
            "phase1": "手写 f-string 拼接 prompt",
            "framework": "PromptTemplate / ChatPromptTemplate",
            "why_matters": "把变量注入和模板分离，支持类型检查和复用",
        },
        {
            "phase1": "自己决定：下一步调哪个函数",
            "framework": "Runnable 管道（| 运算符）",
            "why_matters": "每个步骤都实现 .invoke()，用 | 串联，换步骤只改一行",
        },
        {
            "phase1": "手写 extract_json_object() + json.loads()",
            "framework": "JsonOutputParser / PydanticOutputParser",
            "why_matters": "Parser 只负责解析，不负责业务校验——职责还是分层的",
        },
        {
            "phase1": "client.chat.completions.create(...)",
            "framework": "ChatOpenAI(model=..., base_url=..., api_key=...)",
            "why_matters": "ChatOpenAI 实现了 Runnable 接口，可以直接放进管道",
        },
        {
            "phase1": "asyncio.gather 并行多调用",
            "framework": "RunnableParallel({'key1': chain1, 'key2': chain2})",
            "why_matters": "抽象层级更高：不需要手写 gather，并行逻辑声明式",
        },
        {
            "phase1": "返回 raw_text 后手写 parse",
            "framework": "chain.stream() 逐 token 流式输出",
            "why_matters": "流式输出和同步调用共享同一个链定义，只换调用方式",
        },
        {
            "phase1": "print(response) 查看中间态",
            "framework": "分段 .invoke() 或 LangSmith 回调观察中间态",
            "why_matters": "调试可观测性内置在框架接口里，不需要临时加 print",
        },
    ]


def validate_mapping_table(table: list[dict[str, str]]) -> None:
    """
    校验映射表结构完整性。

    每条映射必须有 phase1 / framework / why_matters 三个字段。
    """
    required = {"phase1", "framework", "why_matters"}
    for i, row in enumerate(table):
        missing = required - set(row.keys())
        if missing:
            raise ValueError(f"mapping_table[{i}] 缺少字段：{sorted(missing)}")


# ================================================================
# §6 Debug / 调试视图构建
# ================================================================

def build_chain_debug_view(case: dict[str, str]) -> dict[str, Any]:
    """
    构建一个"链路调试视图"，展示一个 prompt case 经过 LCEL 链的各个阶段。

    这是 Unit 10 的核心教学对象：
    把"一个 prompt case → LCEL 各阶段"可视化出来，让学生看清楚
    "我的输入在每个阶段变成什么"。

    返回结构：
        input         — 原始输入 case dict
        prompt        — 渲染后的 prompt 字符串（手写版等价）
        stages        — LCEL 链路各阶段名称
        stage_inputs  — 每个阶段的逻辑输入说明（教学用）
        stage_outputs — 每个阶段的逻辑输出说明（教学用）
        why_now       — 这条链路说明了什么教学要点
    """
    prompt = render_handwritten_prompt(case)
    return {
        "input": case,
        "prompt": prompt,
        "stages": list(LCEL_STAGE_NAMES),
        "stage_inputs": {
            "PromptTemplate": f"dict: {list(case.keys())}",
            "ChatModel": "ChatPromptValue (SystemMessage + HumanMessage)",
            "OutputParser": "AIMessage (模型原始输出)",
            "Structured Object": "JSON 字符串（来自 AIMessage.content）",
        },
        "stage_outputs": {
            "PromptTemplate": "ChatPromptValue (渲染后的消息列表)",
            "ChatModel": "AIMessage (LLM 响应)",
            "OutputParser": "dict (解析后的 Python 对象)",
            "Structured Object": "StudyCard (业务校验后的状态契约)",
        },
        "why_now": (
            "Phase 1 已经会手写这些步骤，Phase 2 需要建立映射：\n"
            "  手写版：拼字符串 → 调 API → json.loads → 手写校验\n"
            "  框架版：PromptTemplate | ChatModel | OutputParser | Validator\n"
            "核心差异不是语法，而是'统一接口 + 可组合性'"
        ),
    }


def render_debug_snapshot(view: dict[str, Any]) -> list[str]:
    """
    把 build_chain_debug_view() 的结果渲染成可读的调试快照。

    返回 list[str]（逐行输出，调用方可选择 print 或 join）。
    """
    lines: list[str] = []
    case = view["input"]
    lines.append(f"主题：{case.get('topic', '(未知)')}")
    lines.append(f"受众：{case.get('audience', '(未知)')}")
    lines.append("")
    lines.append("── 手写版 Prompt ──")
    lines.append(view["prompt"])
    lines.append("")
    lines.append("── LCEL 链路各阶段 ──")
    for stage in view["stages"]:
        inp = view["stage_inputs"].get(stage, "-")
        out = view["stage_outputs"].get(stage, "-")
        lines.append(f"  {stage}")
        lines.append(f"    输入：{inp}")
        lines.append(f"    输出：{out}")
    lines.append("")
    lines.append("── 教学要点 ──")
    lines.append(view["why_now"])
    return lines


# ================================================================
# §7 StudyCard 契约
# ================================================================

@dataclass
class StudyCard:
    """
    Unit 10 的核心状态契约：LangChain 学习卡片。

    这个 dataclass 对应 structured_chain_lab.py 里
    validate_study_card() 验证通过后的最终状态。

    为什么用 dataclass 而不是 dict？
        dict: 下游使用时需要 payload["concept"] —— field 名有拼写风险
        dataclass: 下游使用时可以 card.concept —— IDE 补全，类型检查明确
        Pydantic:  比 dataclass 多一层自动校验，但 Unit 10 的教学重点是
                   "理解分层校验"，手动写校验层更清晰，所以用 dataclass

    字段说明：
        concept                   — 核心概念名称
        why_it_exists             — 为什么这个概念存在（解决什么问题）
        phase1_handwritten_version — Phase 1 手写版的做法描述
        langchain_version         — LangChain 框架版的做法描述
        pitfall                   — 最常见的误解或陷阱
    """
    concept: str
    why_it_exists: str
    phase1_handwritten_version: str
    langchain_version: str
    pitfall: str


def validate_study_card(payload: dict[str, Any]) -> dict[str, Any]:
    """
    校验 StudyCard 契约：字段存在性 + 非空字符串。

    这是"业务校验层"——只做一件事：
    确保所有必要字段存在且是非空字符串。

    为什么不在这里做 json.loads？
        这一层假设 payload 已经是 dict（parse_json_payload 已经完成）。
        保持单一职责：parse_json_payload 负责语法，validate_study_card 负责语义。

    为什么要显式校验而不直接转成 StudyCard dataclass？
        因为这里要返回"明确的错误信息"，而不是在 dataclass 构造函数里
        因缺少字段抛出通用的 TypeError。
        精确的错误信息可以直接放进修复 prompt（见 structured-output.md §5）。
    """
    missing = STUDY_CARD_REQUIRED_KEYS - payload.keys()
    if missing:
        raise ValueError(f"缺少字段：{sorted(missing)}")
    for key in STUDY_CARD_REQUIRED_KEYS:
        val = payload.get(key)
        if not isinstance(val, str):
            raise ValueError(f"字段 {key!r} 必须是字符串，实际类型：{type(val).__name__}")
        if not val.strip():
            raise ValueError(f"字段 {key!r} 不能是空字符串或仅空白")
    return payload


def study_card_from_dict(payload: dict[str, Any]) -> StudyCard:
    """
    把经过 validate_study_card() 验证的 dict 转成 StudyCard 对象。

    调用前必须先调 validate_study_card()，否则可能抛 KeyError。
    """
    return StudyCard(
        concept=payload["concept"],
        why_it_exists=payload["why_it_exists"],
        phase1_handwritten_version=payload["phase1_handwritten_version"],
        langchain_version=payload["langchain_version"],
        pitfall=payload["pitfall"],
    )


def build_contract_prompt() -> str:
    """
    构造要求 LLM 输出 StudyCard 格式的 system prompt 片段。

    这是"约束层"（见 structured-output.md §2）：
    告诉模型应该输出什么格式，字段名和 StudyCard 完全对应。
    """
    fields = ", ".join(sorted(STUDY_CARD_REQUIRED_KEYS))
    return (
        f"你必须以纯 JSON 格式输出一个对象（不要加 Markdown 代码块），"
        f"包含以下字段：{fields}。"
        f"每个字段的值必须是非空字符串。"
    )


# ================================================================
# §8 Fake model 输出构建（离线 demo 用）
# ================================================================

def build_fake_model_output(topic: str, *, as_json_string: bool = True) -> str:
    """
    构建 fake model 的输出 payload。

    这是 langchain_runtime_demo.py 里 fake_model() 使用的核心函数。
    把 fake payload 的构建逻辑集中到 shared 层有三个好处：
        1. langchain_runtime_demo.py 和 lcel_real_demo.py 可以复用同一份 payload
        2. 测试可以直接验证 payload 结构，不需要 mock 整个 fake_model
        3. 修改 StudyCard 契约时只需改这一处

    参数：
        topic         — 一般从 prompt case 的 topic 字段来
        as_json_string — True:  返回 JSON 字符串（用于 fake model 返回值）
                          False: 返回 dict（用于直接校验）
    """
    payload: dict[str, str] = {
        "concept": topic,
        "why_it_exists": (
            f"{topic} 存在是为了给 Phase 1 手写的各步骤赋予统一接口和可组合性，"
            f"让 Prompt / Model / Parser 可以用 | 连接成声明式管道。"
        ),
        "phase1_handwritten_version": (
            "在 Phase 1 里，你自己拼 prompt 字符串，直接调用 "
            "client.chat.completions.create()，然后手写 extract_json_object() + "
            "json.loads() 清洗输出。"
        ),
        "langchain_version": (
            f"在 Phase 2 里，同样的流程变成：\n"
            f"ChatPromptTemplate | ChatOpenAI | JsonOutputParser\n"
            f"每一步都实现了 Runnable.invoke() 接口，可以用 | 串联。"
        ),
        "pitfall": (
            f"最常见的误解：把 bind() 当成 prompt 变量注入。"
            f"实际上 bind() 是给链绑定额外参数（比如 tools），"
            f"prompt 变量注入是通过 template.invoke(dict) 完成的。"
        ),
    }
    if as_json_string:
        return json.dumps(payload, ensure_ascii=False)
    return payload  # type: ignore[return-value]


# ================================================================
# §9 Runtime chain result 契约
# ================================================================

@dataclass
class ChainResult:
    """
    一次 LCEL 链调用的完整结果记录。

    用于 langchain_runtime_demo.py 和 lcel_real_demo.py，
    方便测试断言和 demo 渲染。
    """
    case_id: str
    topic: str
    parsed_payload: dict[str, Any]
    study_card: dict[str, Any]  # validate_study_card 通过后的 dict
    is_valid: bool
    error_message: str = ""


def build_chain_result(
    case_id: str,
    topic: str,
    parsed_payload: dict[str, Any],
) -> ChainResult:
    """
    校验 parsed_payload 并构建 ChainResult。

    如果校验通过，is_valid=True。
    如果校验失败，is_valid=False，error_message 存储失败原因。
    """
    try:
        study_card = validate_study_card(parsed_payload)
        return ChainResult(
            case_id=case_id,
            topic=topic,
            parsed_payload=parsed_payload,
            study_card=study_card,
            is_valid=True,
        )
    except ValueError as e:
        return ChainResult(
            case_id=case_id,
            topic=topic,
            parsed_payload=parsed_payload,
            study_card={},
            is_valid=False,
            error_message=str(e),
        )


def render_chain_result(result: ChainResult) -> list[str]:
    """
    把 ChainResult 渲染成可读的输出行。

    返回 list[str]，调用方 print("\\n".join(lines)) 即可。
    """
    lines: list[str] = []
    lines.append(f"案例：{result.case_id}  主题：{result.topic}")
    if result.is_valid:
        card = result.study_card
        lines.append(f"  ✓ 校验通过")
        lines.append(f"  concept:  {card.get('concept', '')[:60]}")
        lines.append(f"  pitfall:  {card.get('pitfall', '')[:80]}")
    else:
        lines.append(f"  ✗ 校验失败：{result.error_message}")
    return lines


# ================================================================
# §10 Session snapshot 渲染（教学用）
# ================================================================

def render_mapping_table(table: list[dict[str, str]] | None = None) -> list[str]:
    """
    把 lcel_mapping_table() 的结果渲染成可读行。

    如果不传 table，自动调用 lcel_mapping_table() 获取。
    """
    if table is None:
        table = lcel_mapping_table()
    validate_mapping_table(table)
    lines: list[str] = []
    lines.append("Phase 1 手写版 → LangChain 框架版 映射表")
    lines.append("=" * 60)
    for row in table:
        lines.append(f"  手写：{row['phase1']}")
        lines.append(f"  框架：{row['framework']}")
        lines.append(f"  意义：{row['why_matters']}")
        lines.append("")
    return lines


def session_stats(
    cases_loaded: int,
    cases_valid: int,
    mapping_rows: int,
) -> dict[str, Any]:
    """
    快速统计 Unit 10 演示会话指标，供 demo 和调试使用。
    """
    return {
        "cases_loaded": cases_loaded,
        "cases_valid": cases_valid,
        "mapping_rows": mapping_rows,
        "pass_rate": round(cases_valid / max(cases_loaded, 1), 2),
    }
