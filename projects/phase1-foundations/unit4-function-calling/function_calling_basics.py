"""
Unit 4 - Function Calling basics.

Run:
  python function_calling_basics.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from openai import OpenAI

THIS_DIR = Path(__file__).resolve().parent
if str(THIS_DIR) not in sys.path:
    sys.path.insert(0, str(THIS_DIR))

from unit4_shared import (
    TOOL_MAP,
    TOOL_SCHEMAS,
    build_tool_result_message,
    calculator,
    execute_tool,
    get_current_time,
    get_weather,
    list_tool_names,
    load_tool_cases,
    normalize_math_expression,
    safe_load_tool_args,
    summarize_tool_call,
    text_stats,
    text_stats_payload,
    validate_tool_cases,
    validate_tool_registry,
)

ROOT_DIR = THIS_DIR.parents[2]
load_dotenv(dotenv_path=ROOT_DIR / ".env")

MODEL = os.getenv("DEFAULT_MODEL", "qwen-plus")
EXTRA = {"enable_thinking": False}
SEP = "=" * 55
TOOL_CASES = load_tool_cases()
TOOL_REGISTRY_INFO = validate_tool_registry()
TOOLS = TOOL_SCHEMAS


_client: OpenAI | None = None


def get_client() -> OpenAI:
    """Create the external client only when the live tool loop starts."""
    global _client
    if _client is not None:
        return _client
    api_key = os.getenv("DASHSCOPE_API_KEY")
    if not api_key:
        raise RuntimeError("未找到 DASHSCOPE_API_KEY；请先配置项目根目录 .env")
    _client = OpenAI(
        api_key=api_key,
        base_url=os.getenv("BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1"),
    )
    return _client


def run_with_tools(
    user_message: str,
    verbose: bool = True,
    tool_choice: str | dict[str, Any] = "auto",
    system_prompt: str | None = None,
    max_rounds: int = 5,
) -> str:
    """Run the standard Function Calling loop until the model returns text."""
    messages: list[Any] = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": user_message})

    for round_idx in range(1, max_rounds + 1):
        response = get_client().chat.completions.create(
            model=MODEL,
            messages=messages,
            tools=TOOLS,
            tool_choice=tool_choice,
            max_tokens=500,
            extra_body=EXTRA,
        )
        choice = response.choices[0]
        finish_reason = choice.finish_reason

        if verbose:
            print(f"  [第{round_idx}轮] finish_reason = {finish_reason}")

        if finish_reason == "stop":
            return choice.message.content or "(无回复)"

        if finish_reason == "tool_calls":
            tool_calls = choice.message.tool_calls or []
            messages.append(choice.message)
            for tc in tool_calls:
                args = safe_load_tool_args(tc.function.arguments)
                if verbose:
                    print(f"  -> {summarize_tool_call(tc.function.name, args)}")
                result = execute_tool(tc.function.name, args)
                if verbose:
                    print(f"  <- {result}")
                messages.append(build_tool_result_message(tc.id, result))
            continue

        return choice.message.content or "(回答被截断)"

    return "(工具调用轮次超限)"


def demo_lifecycle() -> None:
    """Visualize the full protocol for one forced calculator call."""
    question = TOOL_CASES["demo_questions"]["lifecycle"]

    print("\n" + SEP)
    print("演示1：完整生命周期")
    print(SEP)
    print(f"\n用户：{question}")

    messages: list[Any] = [{"role": "user", "content": question}]
    first = get_client().chat.completions.create(
        model=MODEL,
        messages=messages,
        tools=TOOLS,
        tool_choice={"type": "function", "function": {"name": "calculator"}},
        max_tokens=200,
        extra_body=EXTRA,
    )
    choice = first.choices[0]
    tool_calls = choice.message.tool_calls or []
    print(f"\n[步骤1] LLM 决策：finish_reason = '{choice.finish_reason}'")
    print(f"  tool_calls 数量：{len(tool_calls)}")

    if not tool_calls:
        print(f"  AI 直接回答：{choice.message.content}")
        return

    tc = tool_calls[0]
    args = safe_load_tool_args(tc.function.arguments)
    print(f"  工具名：{tc.function.name}")
    print(f"  参数：{args}")

    result = execute_tool(tc.function.name, args)
    print("\n[步骤2] 本地执行工具")
    print(f"  调用：{summarize_tool_call(tc.function.name, args)}")
    print(f"  返回：{result}")

    messages.append(choice.message)
    messages.append(build_tool_result_message(tc.id, result))
    print(f"\n[步骤3] 已追加 tool_call 和 tool result，共 {len(messages)} 条消息")

    final = get_client().chat.completions.create(
        model=MODEL,
        messages=messages,
        tools=TOOLS,
        max_tokens=150,
        extra_body=EXTRA,
    )
    final_choice = final.choices[0]
    print(f"\n[步骤4] LLM 最终回复：finish_reason = '{final_choice.finish_reason}'")
    print(f"  AI：{final_choice.message.content}")


def demo_tool_selection() -> None:
    """Show how the model chooses different tools for different intents."""
    print("\n" + SEP)
    print("演示2：LLM 自主选择工具")
    print(SEP)

    for question in TOOL_CASES["demo_questions"]["selection"]:
        print(f"\n用户：{question}")
        answer = run_with_tools(question)
        print(f"AI：{answer}")


def demo_parallel_tools() -> None:
    """Show one response that may contain multiple tool calls."""
    question = TOOL_CASES["demo_questions"]["parallel"]

    print("\n" + SEP)
    print("演示3：并行工具调用")
    print(SEP)
    print(f"\n用户：{question}")

    messages: list[Any] = [{"role": "user", "content": question}]
    first = get_client().chat.completions.create(
        model=MODEL,
        messages=messages,
        tools=TOOLS,
        tool_choice="auto",
        max_tokens=300,
        extra_body=EXTRA,
    )
    choice = first.choices[0]
    tool_calls = choice.message.tool_calls or []
    print(f"\n[LLM 决策] finish_reason = '{choice.finish_reason}'，tool_calls = {len(tool_calls)}")

    if not tool_calls:
        print(f"  AI 直接回答：{choice.message.content}")
        return

    messages.append(choice.message)
    for tc in tool_calls:
        args = safe_load_tool_args(tc.function.arguments)
        result = execute_tool(tc.function.name, args)
        print(f"  -> {summarize_tool_call(tc.function.name, args)}")
        print(f"  <- {result}")
        messages.append(build_tool_result_message(tc.id, result))

    final = get_client().chat.completions.create(
        model=MODEL,
        messages=messages,
        tools=TOOLS,
        max_tokens=300,
        extra_body=EXTRA,
    )
    print(f"\nAI 综合回答：\n{final.choices[0].message.content}")


def demo_tool_choice() -> None:
    """Compare tool_choice modes: none, auto, required, and forced function."""
    weather_question = TOOL_CASES["demo_questions"]["tool_choice"]
    forced_question = TOOL_CASES["demo_questions"]["forced_tool_question"]

    print("\n" + SEP)
    print("演示4：tool_choice 控制策略")
    print(SEP)
    print(f"\n同一个问题：{weather_question}")

    none_resp = get_client().chat.completions.create(
        model=MODEL,
        messages=[{"role": "user", "content": weather_question}],
        tools=TOOLS,
        tool_choice="none",
        max_tokens=150,
        extra_body=EXTRA,
    )
    print("\n[tool_choice='none']")
    print(f"  {none_resp.choices[0].message.content}")

    auto_resp = get_client().chat.completions.create(
        model=MODEL,
        messages=[{"role": "user", "content": weather_question}],
        tools=TOOLS,
        tool_choice="auto",
        max_tokens=150,
        extra_body=EXTRA,
    )
    auto_reason = auto_resp.choices[0].finish_reason
    print("\n[tool_choice='auto']")
    print(f"  finish_reason = '{auto_reason}'")

    required_resp = get_client().chat.completions.create(
        model=MODEL,
        messages=[{"role": "user", "content": weather_question}],
        tools=TOOLS,
        tool_choice="required",
        max_tokens=150,
        extra_body=EXTRA,
    )
    print("\n[tool_choice='required']")
    print(f"  finish_reason = '{required_resp.choices[0].finish_reason}'")

    forced_resp = get_client().chat.completions.create(
        model=MODEL,
        messages=[{"role": "user", "content": forced_question}],
        tools=TOOLS,
        tool_choice={"type": "function", "function": {"name": "get_current_time"}},
        max_tokens=150,
        extra_body=EXTRA,
    )
    forced_calls = forced_resp.choices[0].message.tool_calls or []
    print("\n[tool_choice=强制指定 get_current_time]")
    for tc in forced_calls:
        print(f"  -> {tc.function.name}({tc.function.arguments})")


def demo_error_handling() -> None:
    """Show how tool failures are converted into readable assistant answers."""
    print("\n" + SEP)
    print("演示5：工具错误处理")
    print(SEP)

    bad_math = TOOL_CASES["demo_questions"]["error_math"]
    bad_city = TOOL_CASES["demo_questions"]["unsupported_city"]

    print("\n[场景A] 计算工具返回错误")
    answer_math = run_with_tools(bad_math, verbose=False, tool_choice={"type": "function", "function": {"name": "calculator"}})
    print(f"  AI：{answer_math}")

    print("\n[场景B] 查询不支持的城市")
    answer_city = run_with_tools(bad_city, verbose=False)
    print(f"  AI：{answer_city}")


if __name__ == "__main__":
    print(SEP)
    print("  Unit 4 - Function Calling 工具调用基础")
    print(SEP)
    print(f"  已加载 {TOOL_REGISTRY_INFO['tool_count']} 个工具：{', '.join(list_tool_names())}")
    print(f"  核心目标：{TOOL_CASES['teaching_notes']['core_goal']}")

    demo_lifecycle()
    demo_tool_selection()
    demo_parallel_tools()
    demo_tool_choice()
    demo_error_handling()

    print("\n" + SEP)
    print("  [DONE] Unit 4 所有演示完成")
    print(SEP)
