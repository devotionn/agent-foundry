"""
Unit 6 演示：观察双层记忆（滑动窗口 + 摘要压缩）如何接管长对话。

运行方式：
  python demo.py

观察要点：
  - 前几轮：has_summary=False，recent_messages 在增长
  - 超过 SUMMARY_TRIGGER 条后：has_summary=True，summary_preview 出现
  - 压缩后：recent_messages 回落到 WINDOW_SIZE 以内
  - 运行结束后打开 data/sessions.json，能直接看到 summary 写了什么
"""

import sys
from pathlib import Path

# 把本目录加入 sys.path，以便 import 同级模块
_THIS_DIR = Path(__file__).resolve().parent
if str(_THIS_DIR) not in sys.path:
    sys.path.insert(0, str(_THIS_DIR))

from memory_assistant import MemoryAssistant
from unit6_shared import load_memory_cases

DATA_FILE = _THIS_DIR / "data" / "memory_cases.json"


def show_separator(label: str) -> None:
    print(f"\n{'=' * 10} {label} {'=' * 10}")


def demo_main() -> None:
    cases = load_memory_cases(DATA_FILE)
    config = cases["config"]
    turns = cases["turns"]

    bot = MemoryAssistant()
    session_id = cases["session_id"]
    bot.reset_session(session_id)

    print("=" * 55)
    print("  Unit 6 — 双层记忆演示")
    print(f"  窗口大小 WINDOW_SIZE = {config['window_size']}")
    print(f"  压缩阈值 SUMMARY_TRIGGER = {config['summary_trigger']}")
    print(f"  共 {len(turns)} 轮对话")
    print("=" * 55)

    for idx, turn in enumerate(turns, start=1):
        question = turn["text"] if isinstance(turn, dict) else turn
        teaching_note = turn.get("teaching_note", "") if isinstance(turn, dict) else ""

        result = bot.chat(session_id, question)

        show_separator(f"第 {idx} 轮")
        print(f"用户：{question}")
        print(f"助手：{result['answer'][:200]}{'...' if len(result['answer']) > 200 else ''}")
        print(
            f"记忆状态 → "
            f"has_summary={result['has_summary']} | "
            f"recent={result['recent_message_count']} 条 | "
            f"total_turns={result['total_turns']}"
        )

        if result["has_summary"]:
            print(f"摘要预览：{result['summary_preview']}")

        if teaching_note:
            print(f"[教学提示] {teaching_note}")

    # ── 最终快照 ─────────────────────────────────────────
    show_separator("最终会话快照")
    snapshot = bot.inspect_session(session_id)
    print("summary：")
    print(snapshot["summary"] if snapshot["summary"] else ("  (本次对话未触发摘要，"
          "可增加轮次或调小 summary_trigger 参数来观察压缩效果)"))
    print(f"\nrecent_messages（共 {len(snapshot['recent_messages'])} 条）：")
    for msg in snapshot["recent_messages"]:
        role_label = {"user": "[用户]", "assistant": "[助手]"}.get(msg["role"], msg["role"])
        print(f"  {role_label} {msg['content'][:70]}{'...' if len(msg['content']) > 70 else ''}")

    print(f"\n[info] sessions.json 已写入：{bot.store.file_path}")
    print("       打开这个文件，直接观察 summary / recent_messages 的真实内容。")


if __name__ == "__main__":
    demo_main()