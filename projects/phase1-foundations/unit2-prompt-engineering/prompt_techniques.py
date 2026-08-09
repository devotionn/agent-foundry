"""
Unit 2 - Prompt Engineering 实战
==================================
知识点：
  1. Zero-shot / Few-shot / Chain-of-Thought 三种提示策略
  2. 结构化输出（JSON）与健壮解析
  3. 任务型 Prompt：总结、翻译、改写、关键词
  4. Prompt 当数据管理：输入样例、schema、任务说明都可配置

运行方式：
  python prompt_techniques.py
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

from unit2_shared import extract_json_text, load_prompt_cases, parse_json_response

ROOT_DIR = THIS_DIR.parents[2]
load_dotenv(dotenv_path=ROOT_DIR / ".env")

MODEL = os.getenv("DEFAULT_MODEL", "qwen-plus")
SEP = "=" * 55
EXTRA = {"enable_thinking": False}  # 关闭思维链，节省 token
PROMPT_CASES = load_prompt_cases()


_client: OpenAI | None = None


def get_client() -> OpenAI:
    """Create a live client on demand; importing prompt helpers stays offline."""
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


def call_llm(messages: list[dict[str, str]], temperature: float = 0.3) -> str:
    """统一的 LLM 调用封装，方便复用与后续扩展。"""
    response = get_client().chat.completions.create(
        model=MODEL,
        messages=messages,
        temperature=temperature,
        max_tokens=1000,
        extra_body=EXTRA,
    )
    return (response.choices[0].message.content or "").strip()


def get_sentiment_cases() -> list[dict[str, str]]:
    """Return richer sentiment cases when available, while keeping backward compatibility."""
    if "sentiment_cases" in PROMPT_CASES:
        return PROMPT_CASES["sentiment_cases"]

    return [
        {"text": review, "expected_label": ""}
        for review in PROMPT_CASES.get("sentiment_reviews", [])
    ]


def build_sentiment_messages(review: str, strategy: str) -> list[dict[str, str]]:
    """Build messages for Zero-shot or Few-shot sentiment classification."""
    if strategy == "few":
        return [
            {"role": "system", "content": PROMPT_CASES["few_shot_system"]},
            {"role": "user", "content": f"评论：{review}"},
        ]

    return [
        {
            "role": "system",
            "content": "判断以下评论的情感：正面、负面、或中性。只输出情感标签，不要解释。",
        },
        {"role": "user", "content": review},
    ]


def normalize_sentiment_label(raw_label: str) -> str:
    """
    Normalize likely sentiment variants so Unit 2 can compare semantics and format separately.
    """
    cleaned = (raw_label or "").strip()
    for prefix in ("情感：", "情感:", "标签：", "标签:"):
        cleaned = cleaned.replace(prefix, "")
    lowered = cleaned.lower()

    if "正面" in cleaned or "积极" in cleaned or "positive" in lowered:
        return "正面"
    if "负面" in cleaned or "消极" in cleaned or "negative" in lowered:
        return "负面"
    if "中性" in cleaned or "neutral" in lowered:
        return "中性"

    return cleaned


def build_structured_output_messages(raw_text: str) -> list[dict[str, str]]:
    """Build the JSON extraction prompt."""
    system_prompt = PROMPT_CASES.get(
        "structured_output_system",
        """你是一个信息提取助手。
从用户提供的文本中提取结构化信息。严格只返回 JSON，不要任何其他文字。

JSON 格式：
{
  "name": "姓名",
  "age": 数字或 null,
  "location": "城市或 null",
  "experience_years": 数字或 null,
  "skills": ["技能", "技能"],
  "current_role": "当前职位或 null",
  "expected_salary": "期望薪资或 null"
}""",
    )
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": raw_text},
    ]


def build_task_messages(system_prompt: str, article: str) -> list[dict[str, str]]:
    """Build messages for task-style prompts."""
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": article},
    ]


def demo_zero_vs_few_shot() -> None:
    print("\n" + SEP)
    print("  演示1：Zero-shot vs Few-shot 对比")
    print(SEP)

    sentiment_cases = get_sentiment_cases()

    print("\n【Zero-shot】直接描述任务：")
    for case in sentiment_cases:
        review = case["text"]
        expected = case.get("expected_label", "")
        raw_result = call_llm(build_sentiment_messages(review, strategy="zero"))
        normalized = normalize_sentiment_label(raw_result)
        print(
            f"  '{review[:20]}...' → {raw_result}"
            f"  [归一化: {normalized}{f' | 期望: {expected}' if expected else ''}]"
        )

    print("\n【Few-shot】给出示例后：")
    for case in sentiment_cases:
        review = case["text"]
        expected = case.get("expected_label", "")
        raw_result = call_llm(build_sentiment_messages(review, strategy="few"))
        normalized = normalize_sentiment_label(raw_result)
        print(
            f"  '{review[:20]}...' → {raw_result}"
            f"  [归一化: {normalized}{f' | 期望: {expected}' if expected else ''}]"
        )

    print("\n  观察重点：")
    print("  1. Zero-shot 往往语义正确，但格式容易漂移")
    print("  2. Few-shot 通过示例把格式压得更稳定")
    print("  3. 归一化逻辑用于区分“语义对了”和“格式也对了”")


def demo_chain_of_thought() -> None:
    print("\n" + SEP)
    print("  演示2：Chain-of-Thought（思维链）")
    print(SEP)

    problem = PROMPT_CASES["cot_problem"]

    print("\n【不用 CoT - 直接回答】")
    direct_result = call_llm(
        [{"role": "user", "content": f"计算：{problem}，直接给出数字答案。"}],
        temperature=0.0,
    )
    print(f"  答案：{direct_result}")

    print("\n【使用 CoT - 分步推理】")
    cot_result = call_llm(
        [
            {"role": "system", "content": "请一步步思考，列出计算过程，最后给出答案。"},
            {"role": "user", "content": problem},
        ],
        temperature=0.0,
    )
    print(f"  {cot_result}")


def demo_structured_output() -> None:
    print("\n" + SEP)
    print("  演示3：结构化输出（JSON）")
    print(SEP)

    raw_text = PROMPT_CASES["profile_text"]
    expected_keys = PROMPT_CASES.get(
        "structured_output_expected_keys",
        [
            "name",
            "age",
            "location",
            "experience_years",
            "skills",
            "current_role",
            "expected_salary",
        ],
    )

    raw_result = call_llm(build_structured_output_messages(raw_text), temperature=0.0)

    print(f"\n原始文本：{raw_text.strip()}")
    print(f"\nAI 提取结果（原始）：\n{raw_result}")
    print(f"\n清洗后的 JSON 文本：\n{extract_json_text(raw_result)}")

    try:
        data = parse_json_response(raw_result)
        missing = [key for key in expected_keys if key not in data]
        print("\n[OK] 解析成功！")
        print(json.dumps(data, ensure_ascii=False, indent=2))
        if missing:
            print(f"\n[WARN] 缺少字段：{missing}")
    except json.JSONDecodeError as exc:
        print(f"\n[ERR] JSON 解析失败：{exc}")
        print("   技巧：先看原始输出，再看清洗结果，最后才改 Prompt。")


def demo_task_prompts() -> None:
    print("\n" + SEP)
    print("  演示4：任务型 Prompt")
    print(SEP)

    article = PROMPT_CASES["article"]
    tasks = PROMPT_CASES["task_prompts"]

    for task_name, config in tasks.items():
        result = call_llm(build_task_messages(config["system"], article))
        preview = result[:150] + ("..." if len(result) > 150 else "")
        print(f"\n{task_name}：")
        print(f"  {preview}")


if __name__ == "__main__":
    print(SEP)
    print("  Unit 2 - Prompt Engineering 实战")
    print(SEP)

    demo_zero_vs_few_shot()
    demo_chain_of_thought()
    demo_structured_output()
    demo_task_prompts()

    print("\n" + SEP)
    print("  [DONE] Unit 2 prompt_techniques.py 全部演示完成")
    print("  下一步：运行 structured_chatbot.py 体验结构化对话")
    print(SEP)
