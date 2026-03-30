"""Unit 5 CLI entrypoint."""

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

from rich.box import ROUNDED
from rich.console import Console
from rich.panel import Panel
from rich.rule import Rule

from assistant import SmartAssistant
from tools import execute_tool, list_tools
from unit5_shared import ASSISTANT_CASES, load_demo_questions

console = Console()


def render_help_text() -> str:
    """Build help text from the data file so docs and CLI stay aligned."""
    lines = [f"{ASSISTANT_CASES['assistant_name']} 命令列表：", ""]
    for item in ASSISTANT_CASES["cli_commands"]:
        lines.append(f"{item['command']:<18} {item['purpose']}")
    return "\n".join(lines)


def print_banner() -> None:
    """Render the startup banner."""
    examples = load_demo_questions()[:3]
    example_text = "\n".join(f"- {item}" for item in examples)
    console.print(
        Panel(
            f"[bold cyan]{ASSISTANT_CASES['assistant_name']}[/bold cyan]\n"
            "Phase 1 综合项目：流式输出 + Function Calling + 本地工具层\n\n"
            "示例问题：\n"
            f"{example_text}\n\n"
            "输入 /help 查看命令，输入 /quit 退出。",
            border_style="cyan",
            box=ROUNDED,
            padding=(1, 2),
        )
    )


async def handle_command(command_text: str, assistant: SmartAssistant) -> bool:
    """Handle slash commands. Return False when the app should exit."""
    parts = command_text.strip().split(maxsplit=1)
    verb = parts[0].lower()
    arg = parts[1].strip() if len(parts) > 1 else ""

    if verb in {"/quit", "/exit", "/q"}:
        console.print(Panel("会话结束。继续保持输出。", border_style="cyan", box=ROUNDED))
        return False
    if verb in {"/help", "/h", "/?"}:
        console.print(Panel(render_help_text(), border_style="dim", box=ROUNDED))
        return True
    if verb == "/tools":
        console.print(Rule("可用工具", style="cyan"))
        console.print(list_tools())
        console.print(Rule(style="dim"))
        return True
    if verb in {"/clear", "/new", "/reset"}:
        assistant.clear()
        console.print("[dim]对话已清空，只保留 system prompt。[/dim]")
        return True
    if verb in {"/history", "/hist"}:
        count = int(arg) if arg.isdigit() else 8
        history = assistant.get_recent_history(count)
        if not history:
            console.print("[dim]当前没有可见历史消息。[/dim]")
            return True
        console.print(Rule(f"最近 {len(history)} 条消息", style="cyan"))
        for message in history:
            role = "你" if message["role"] == "user" else ASSISTANT_CASES["assistant_name"]
            console.print(f"[bold]{role}[/bold] > {message['content']}")
            console.print()
        console.print(Rule(style="dim"))
        return True
    if verb == "/save":
        path = assistant.save_session(arg or None)
        console.print(f"[green]已保存会话：[/green]{path}")
        return True
    if verb == "/stats":
        stats = assistant.get_stats()
        console.print(
            Panel(
                f"用户消息：{stats['user_messages']}\n"
                f"Assistant 消息：{stats['assistant_messages']}\n"
                f"最终答复：{stats['final_responses']}\n"
                f"工具轮次：{stats['tool_rounds']}\n"
                f"工具结果：{stats['tool_calls']}\n"
                f"总消息数：{stats['total_messages']}\n"
                f"已持续：{stats['elapsed']}\n"
                f"模型：{stats['model']}",
                title="会话统计",
                border_style="cyan",
                box=ROUNDED,
            )
        )
        return True
    if verb == "/quote":
        result = execute_tool("random_quote", {"category": arg or "all"})
        console.print(Panel(result, border_style="yellow", box=ROUNDED))
        return True

    console.print(f"[yellow]未知命令：{verb}[/yellow]，输入 /help 查看帮助。")
    return True


async def main() -> None:
    """Run the interactive REPL."""
    print_banner()
    assistant = SmartAssistant(console)

    while True:
        try:
            user_input = console.input("[bold blue]你 > [/bold blue]").strip()
        except (KeyboardInterrupt, EOFError):
            console.print("\n[dim]已中断，会话结束。[/dim]")
            break

        if not user_input:
            continue
        if user_input.startswith("/"):
            should_continue = await handle_command(user_input, assistant)
            if not should_continue:
                break
            continue

        console.print()
        console.print(f"[bold green]{ASSISTANT_CASES['assistant_name']} > [/bold green]", end="")
        await assistant.chat(user_input)
        console.print()


if __name__ == "__main__":
    asyncio.run(main())
