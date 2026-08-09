"""
Unit 4 - Multi-tool agent.

Run:
  python multi_tool_agent.py

Commands in interactive mode:
  quit / exit   Exit the session
  reset         Clear chat history except the system prompt
  history       Show the current message history preview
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
    TOOL_MAP as BASE_TOOL_MAP,
    TOOL_SCHEMAS as BASE_TOOL_SCHEMAS,
    build_tool_result_message,
    execute_tool as execute_shared_tool,
    get_current_time,
    load_tool_cases,
    safe_load_tool_args,
    summarize_tool_call,
    validate_tool_registry,
)

ROOT_DIR = THIS_DIR.parents[2]
load_dotenv(dotenv_path=ROOT_DIR / ".env")

MODEL = os.getenv("DEFAULT_MODEL", "qwen-plus")
EXTRA = {"enable_thinking": False}
NOTES_DIR = ROOT_DIR / ".agent_notes"
NOTES_DIR.mkdir(exist_ok=True)
UNIT4_CASES = load_tool_cases()


_client: OpenAI | None = None


def get_client() -> OpenAI:
    """Delay external-client construction until the interactive agent runs."""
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

SEARCH_FIXTURES = {
    "python": [
        "Python 官网：https://www.python.org",
        "Python 文档：https://docs.python.org/zh-cn/3/",
        "Python 教程：https://www.runoob.com/python3/",
    ],
    "langchain": [
        "LangChain 官网：https://www.langchain.com",
        "LangChain 文档：https://docs.langchain.com/",
        "LangChain GitHub：https://github.com/langchain-ai/langchain",
    ],
    "llm": [
        "LLM 通常指大语言模型，核心基础是 Transformer。",
        "常见模型包括 GPT、Qwen、GLM、Llama、Mistral。",
        "LLM 应用常见能力包括检索、工具调用、工作流编排。",
    ],
}


def web_search(query: str, num_results: int = 3) -> str:
    """Return stub search results so the agent can demonstrate search behavior offline."""
    lowered = (query or "").lower()
    for key, items in SEARCH_FIXTURES.items():
        if key in lowered:
            results = items[:num_results]
            break
    else:
        results = [
            f"关于 '{query}' 的结果 1：这是一个模拟搜索结果。",
            f"关于 '{query}' 的结果 2：真实项目里这里会接入搜索 API。",
        ][:num_results]

    return "\n".join(f"{idx + 1}. {item}" for idx, item in enumerate(results))


def sanitize_note_title(title: str) -> str:
    """Sanitize a note title so it becomes a safe filename."""
    cleaned = "".join(char for char in (title or "") if char.isalnum() or char in "_ -()")
    cleaned = cleaned.strip().replace(" ", "_")
    return cleaned or "note"


def note_writer(title: str, content: str) -> str:
    """Write a markdown note into .agent_notes for the advanced tool demo."""
    filename = f"{sanitize_note_title(title)}.md"
    path = NOTES_DIR / filename
    body = f"# {title}\n\n> 创建时间：{get_current_time()}\n\n{content}\n"
    path.write_text(body, encoding="utf-8")
    return f"笔记已保存：{path.name}"


def list_notes() -> str:
    """List saved markdown notes."""
    notes = sorted(NOTES_DIR.glob("*.md"))
    if not notes:
        return "当前没有笔记。"
    lines = [f"{idx + 1}. {note.stem}" for idx, note in enumerate(notes)]
    return "当前笔记：\n" + "\n".join(lines)


EXTRA_TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "搜索指定主题的参考信息。适用于需要补充背景知识或链接时。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "搜索关键词"},
                    "num_results": {"type": "integer", "description": "返回结果数，默认 3"},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "note_writer",
            "description": "把结构化信息或总结写成 Markdown 笔记。适用于用户明确要求记录、保存、整理内容时。",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "笔记标题"},
                    "content": {"type": "string", "description": "笔记正文"},
                },
                "required": ["title", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_notes",
            "description": "列出当前已经保存的笔记标题。",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
]

TOOLS = [*BASE_TOOL_SCHEMAS, *EXTRA_TOOL_SCHEMAS]
TOOL_MAP = {
    **BASE_TOOL_MAP,
    "web_search": web_search,
    "note_writer": note_writer,
    "list_notes": list_notes,
}
validate_tool_registry(TOOLS, TOOL_MAP)

SYSTEM_PROMPT = """你是一个务实的 AI 助手，能够通过工具完成真实任务。
原则：
1. 需要精确信息时优先调用工具，不要凭空猜。
2. 如果一个问题天然需要多个工具，允许连续调用并整合结果。
3. 工具失败时如实说明失败点，并继续给出当前最合理的帮助。
4. 回答简洁直接，不要把内部协议细节暴露给用户。
"""


def execute_tool(name: str, args: dict[str, Any]) -> str:
    """Dispatch all agent tools through one unified entry point."""
    return execute_shared_tool(name, args, tool_map=TOOL_MAP)


class MultiToolAgent:
    """A stateful Function Calling agent with extra search and note tools."""

    MAX_TOOL_ROUNDS = 5

    def __init__(self, system_prompt: str = SYSTEM_PROMPT):
        self.messages: list[Any] = [{"role": "system", "content": system_prompt}]

    def chat(self, user_input: str, verbose: bool = True) -> str:
        """Handle one user turn and return the final assistant text."""
        self.messages.append({"role": "user", "content": user_input})

        for round_idx in range(self.MAX_TOOL_ROUNDS):
            force_text = round_idx == self.MAX_TOOL_ROUNDS - 1
            response = get_client().chat.completions.create(
                model=MODEL,
                messages=self.messages,
                tools=TOOLS,
                tool_choice="none" if force_text else "auto",
                max_tokens=800,
                extra_body=EXTRA,
            )
            choice = response.choices[0]

            if choice.finish_reason == "stop":
                self.messages.append(choice.message)
                return choice.message.content or "(无回复)"

            if choice.finish_reason == "tool_calls":
                tool_calls = choice.message.tool_calls or []
                self.messages.append(choice.message)
                if verbose:
                    print(f"  [第{round_idx + 1}轮触发 {len(tool_calls)} 个工具]")
                for tc in tool_calls:
                    args = safe_load_tool_args(tc.function.arguments)
                    if verbose:
                        print(f"    -> {summarize_tool_call(tc.function.name, args)}")
                    result = execute_tool(tc.function.name, args)
                    if verbose:
                        print(f"    <- {result}")
                    self.messages.append(build_tool_result_message(tc.id, result))
                continue

            self.messages.append(choice.message)
            return choice.message.content or "(回答被截断)"

        return "工具调用轮次已达到上限，请把问题拆小一点再试。"

    def reset(self) -> None:
        """Clear the conversation while keeping the system prompt."""
        self.messages = [self.messages[0]]

    def show_history(self) -> None:
        """Print a compact preview of the current message history."""
        print("\n当前消息历史")
        print("-" * 40)
        for idx, message in enumerate(self.messages):
            if isinstance(message, dict):
                role = message.get("role", "?")
                content = message.get("content", "") or ""
            else:
                role = getattr(message, "role", "?")
                content = getattr(message, "content", "") or ""
                tool_calls = getattr(message, "tool_calls", None) or []
                if tool_calls:
                    content = f"[tool_calls={len(tool_calls)}] {content}"
            preview = content[:100] + ("..." if len(content) > 100 else "")
            print(f"[{idx:02d}] {role:10s} | {preview}")
        print("-" * 40)


def run_demo() -> None:
    """Run the predefined advanced-agent questions from the Unit 4 data file."""
    agent = MultiToolAgent()

    print("\n" + "=" * 60)
    print("  Multi-Tool Agent 自动演示")
    print("=" * 60)

    for idx, question in enumerate(UNIT4_CASES["agent_demo_questions"], 1):
        print(f"\n[问题{idx}] 用户：{question}")
        answer = agent.chat(question)
        print(f"AI：{answer}")

    print("\n" + "=" * 60)
    print("  自动演示完成")
    print("=" * 60)


def run_interactive() -> None:
    """Launch an interactive REPL for the advanced multi-tool agent."""
    agent = MultiToolAgent()

    print("\n" + "=" * 60)
    print("  Multi-Tool Agent 交互模式")
    print("  命令：quit=退出  reset=清空历史  history=查看消息")
    print("=" * 60)

    while True:
        try:
            user_input = input("\n你：").strip()
        except (KeyboardInterrupt, EOFError):
            print("\n退出。")
            break

        if not user_input:
            continue
        if user_input.lower() in {"quit", "exit"}:
            print("退出。")
            break
        if user_input.lower() == "reset":
            agent.reset()
            print("[历史已清空]")
            continue
        if user_input.lower() == "history":
            agent.show_history()
            continue

        answer = agent.chat(user_input)
        print(f"AI：{answer}")


if __name__ == "__main__":
    run_demo()

    print("\n是否进入交互模式？(y/n): ", end="")
    try:
        choice = input().strip().lower()
    except (KeyboardInterrupt, EOFError):
        choice = "n"

    if choice == "y":
        run_interactive()
    else:
        print("退出。")
