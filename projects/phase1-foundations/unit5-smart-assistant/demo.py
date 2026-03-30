"""Unit 5 non-interactive demo script."""

from __future__ import annotations

import asyncio
import io
import sys
from pathlib import Path

if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

from rich.console import Console
from rich.rule import Rule

from assistant import SmartAssistant
from unit5_shared import ASSISTANT_CASES, load_demo_questions

console = Console()


async def run_demo() -> None:
    """Run the bundled smoke demo without entering the REPL."""
    questions = load_demo_questions()
    console.print(Rule(f"{ASSISTANT_CASES['assistant_name']} 自动演示", style="cyan"))
    console.print(f"[dim]共 {len(questions)} 个演示问题。[/dim]\n")

    assistant = SmartAssistant(console)
    for index, question in enumerate(questions, start=1):
        console.print(Rule(f"演示 {index}/{len(questions)}", style="dim cyan"))
        console.print(f"[bold blue]用户：[/bold blue]{question}\n")
        console.print(f"[bold green]{ASSISTANT_CASES['assistant_name']} > [/bold green]", end="")
        await assistant.chat(question)
        console.print()

    saved_path = assistant.save_session("demo_run.json")
    stats = assistant.get_stats()
    console.print(Rule("演示完成", style="cyan"))
    console.print(
        f"[dim]会话统计：{stats['user_messages']} 问 / {stats['final_responses']} 答 / "
        f"{stats['tool_calls']} 条工具结果 | 已保存：{saved_path.name}[/dim]"
    )


if __name__ == "__main__":
    asyncio.run(run_demo())
