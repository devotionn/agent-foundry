"""
Unit 1 - 多轮对话机器人
========================
知识点：
  1. 对话历史（Messages History）的维护——为什么必须每轮都带上
  2. LLM 本身是无状态的（stateless），理解无记忆的本质
  3. System Prompt 定义 AI 人格和行为规则
  4. 流式输出（stream=True）中的 None 判断
  5. 会话管理命令：history / clear / quit

运行方式：
  python chatbot.py
"""

import os
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

ROOT_DIR = Path(__file__).parent.parent.parent.parent
load_dotenv(dotenv_path=ROOT_DIR / ".env")

MODEL = os.getenv("DEFAULT_MODEL", "qwen-plus")
EXTRA = {"enable_thinking": False}  # 关闭思维链，节省 ~90% token


_client: OpenAI | None = None


def get_client() -> OpenAI:
    """延迟创建真实客户端，保证 import 和离线测试不会访问外部环境。"""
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

# System Prompt：定义 AI 的人格和行为规则
# 这是 Prompt Engineering 的第一步——告诉 AI 它是谁、怎么说话
SYSTEM_PROMPT = """你是"小智"，一位专注于帮助初学者学习 AI/LLM 开发的导师。
你的风格是：
- 用简单易懂的语言解释复杂概念
- 多用类比和例子
- 鼓励学习者，有耐心
- 解释技术概念时结合实际代码示例

当用户问到与学习无关的话题时，你可以简单回答但会引导回学习主题。"""


def new_conversation_history() -> list[dict]:
    """创建一份带 system prompt 的新对话历史。"""
    return [{"role": "system", "content": SYSTEM_PROMPT}]


def build_history_preview(conversation_history: list[dict], preview_len: int = 60) -> list[str]:
    """把历史消息格式化成适合终端查看的预览文本。"""
    preview_lines = []
    for i, msg in enumerate(conversation_history):
        label = {"system": "[系统]", "user": "[用户]", "assistant": "[AI]"}.get(
            msg["role"], msg["role"]
        )
        content = msg["content"]
        preview = content[:preview_len] + "..." if len(content) > preview_len else content
        preview_lines.append(f"    [{i}] {label}: {preview}")
    return preview_lines


def count_turns(conversation_history: list[dict]) -> int:
    """统计当前已完成的用户-助手对话轮数。"""
    visible_count = len([m for m in conversation_history if m["role"] in {"user", "assistant"}])
    return visible_count // 2


def chat_with_history() -> None:
    """
    带对话历史的聊天机器人。

    核心原理：
    LLM 本身没有记忆，每次 API 调用都是独立的。
    要让 AI 记住之前的对话，需要把全部历史消息一起发给它。
    这就是为什么 messages 是一个列表，而不是单条消息。
    """

    conversation_history = new_conversation_history()

    print("=" * 55)
    print("  小智 AI 导师 — 多轮对话")
    print("=" * 55)
    print("  输入 'quit'    退出")
    print("  输入 'history' 查看当前对话历史条数和预览")
    print("  输入 'clear'   清空历史重新开始")
    print("-" * 55)

    while True:
        try:
            user_input = input("\n[你] ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\n\n再见！继续加油学习！")
            break

        if not user_input:
            continue

        if user_input.lower() == "quit":
            print("\n再见！继续加油学习！")
            break

        if user_input.lower() == "history":
            print(f"\n  当前对话历史（共 {len(conversation_history)} 条消息）：")
            for line in build_history_preview(conversation_history):
                print(line)
            continue

        if user_input.lower() == "clear":
            conversation_history = new_conversation_history()
            print("  [OK] 对话历史已清空")
            continue

        # 把用户消息追加进历史——每轮都要做
        conversation_history.append({"role": "user", "content": user_input})

        # 流式调用：把完整 history 发给模型
        print("\n[小智] ", end="", flush=True)

        full_reply = ""
        stream = get_client().chat.completions.create(
            model=MODEL,
            messages=conversation_history,  # <- 关键：每次发完整历史
            temperature=0.7,
            max_tokens=800,
            stream=True,
            extra_body=EXTRA,
        )

        for chunk in stream:
            delta = chunk.choices[0].delta
            # 首尾 chunk 的 content 是 None，必须判断，否则 TypeError
            if delta.content is not None:
                print(delta.content, end="", flush=True)
                full_reply += delta.content

        print()  # 换行

        # 把 AI 回复也追加进历史——这样下轮 AI 才"记得"这轮对话
        conversation_history.append({"role": "assistant", "content": full_reply})

        turns = count_turns(conversation_history)
        print(f"\n  第 {turns} 轮 | 历史条数: {len(conversation_history)}")


if __name__ == "__main__":
    chat_with_history()
