"""
Unit 2 - 结构化对话机器人（角色扮演 + 画像提取）
=====================================================
知识点：
  1. System Prompt 定义角色、范围、风格和边界
  2. 用 LLM 分析对话历史，提取结构化用户画像
  3. 自然语言对话和 JSON 输出可以在同一个应用里共存
  4. 把“分析 Prompt”和“展示逻辑”拆开，代码更清晰也更容易测试

运行方式：
  python structured_chatbot.py
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

THIS_DIR = Path(__file__).resolve().parent
if str(THIS_DIR) not in sys.path:
    sys.path.insert(0, str(THIS_DIR))

from unit2_shared import count_turns, format_history_as_text, load_prompt_cases, parse_json_response

ROOT_DIR = THIS_DIR.parents[2]
load_dotenv(dotenv_path=ROOT_DIR / ".env")

PROMPT_CASES = load_prompt_cases()

MODEL = os.getenv("DEFAULT_MODEL", "qwen-plus")
EXTRA = {"enable_thinking": False}
SEP = "=" * 55


_client: OpenAI | None = None


def get_client() -> OpenAI:
    """延迟创建客户端，使画像/历史等纯函数可被离线复用。"""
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

CAREER_ADVISOR_PROMPT = PROMPT_CASES["career_advisor_prompt"]
ANALYSIS_SYSTEM_PROMPT = PROMPT_CASES["analysis_system_prompt"]
ANALYSIS_SCHEMA = PROMPT_CASES["analysis_schema"]

PROFILE_LABELS = {
    "current_role": "当前职位",
    "experience_years": "工作年限",
    "target_role": "目标职位",
    "main_concern": "主要困惑",
    "skills_mentioned": "提到的技能",
    "urgency": "求职紧迫度",
}


def new_conversation_history() -> list[dict[str, str]]:
    """Create a fresh conversation history with the system prompt."""
    return [{"role": "system", "content": CAREER_ADVISOR_PROMPT}]


def build_analysis_prompt(history: list[dict[str, str]]) -> str:
    """Build the meta-prompt that extracts a structured career profile from conversation history."""
    history_text = format_history_as_text(history)
    schema_text = json.dumps(ANALYSIS_SCHEMA, ensure_ascii=False, indent=2)
    return (
        "根据以下对话，提取用户的职业信息。\n"
        "严格只返回 JSON，缺失字段用 null，不要补充对话里没有出现的信息。\n\n"
        f"JSON 格式：\n{schema_text}\n\n"
        f"对话内容：\n{history_text}"
    )


def safe_parse_profile(raw_text: str) -> dict:
    """Parse the analyzer response into a profile dict, falling back to an empty dict on failure."""
    try:
        data = parse_json_response(raw_text)
        return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, TypeError, ValueError):
        return {}


def render_profile(profile: dict) -> list[str]:
    """Format a profile dict into terminal-friendly lines."""
    lines = []
    for key, value in profile.items():
        if value in (None, "", []):
            continue
        label = PROFILE_LABELS.get(key, key)
        lines.append(f"     {label}：{value}")
    return lines


def analyze_conversation(history: list[dict[str, str]]) -> dict:
    """
    Use one LLM call to analyze the conversation produced by another LLM call.

    This is the Unit 2 meta-prompt pattern: dialogue generation first,
    structured extraction second.
    """
    if count_turns(history) < 2:
        return {}

    response = get_client().chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": ANALYSIS_SYSTEM_PROMPT},
            {"role": "user", "content": build_analysis_prompt(history)},
        ],
        temperature=0.0,
        max_tokens=350,
        extra_body=EXTRA,
    )
    raw_text = (response.choices[0].message.content or "").strip()
    return safe_parse_profile(raw_text)


def chat() -> None:
    conversation_history = new_conversation_history()

    print(SEP)
    print("  职路 — AI 职业规划顾问")
    print(SEP)
    print("  命令：quit=退出 | analyze=分析画像 | clear=重置")
    print("-" * 55)
    print("[职路] 我是职路，你的 AI 职业顾问。")
    print("       请告诉我你目前的情况和职业困惑？")

    while True:
        try:
            user_input = input("\n[你] ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\n\n祝求职顺利！")
            break

        if not user_input:
            continue

        lowered = user_input.lower()
        if lowered == "quit":
            print("\n祝求职顺利！")
            break

        if lowered == "analyze":
            print("\n正在分析你的用户画像...")
            profile = analyze_conversation(conversation_history)
            if profile:
                print("  [画像]")
                for line in render_profile(profile):
                    print(line)
            else:
                print("  还没有足够的对话信息，请至少完整聊 2 轮后再分析。")
            continue

        if lowered == "clear":
            conversation_history = new_conversation_history()
            print("[OK] 对话已重置")
            continue

        conversation_history.append({"role": "user", "content": user_input})

        print("\n[职路] ", end="", flush=True)
        full_reply = ""
        stream = get_client().chat.completions.create(
            model=MODEL,
            messages=conversation_history,
            temperature=0.7,
            max_tokens=400,
            stream=True,
            extra_body=EXTRA,
        )

        for chunk in stream:
            delta = chunk.choices[0].delta
            if delta.content is not None:
                print(delta.content, end="", flush=True)
                full_reply += delta.content

        print()
        conversation_history.append({"role": "assistant", "content": full_reply})

        turns = count_turns(conversation_history)
        if turns > 0 and turns % 5 == 0:
            print(f"\n  [提示] 已对话 {turns} 轮，输入 analyze 查看你的职业画像")


if __name__ == "__main__":
    chat()
