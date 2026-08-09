"""
Unit 1 - 第一次调用 LLM API
============================
知识点：
  1. 什么是 API 调用（HTTP POST + JSON）
  2. 消息格式：role (system/user/assistant)
  3. 模型参数：temperature、max_tokens、extra_body
  4. 如何安全管理 API 密钥（.env 文件）
  5. API 响应对象结构（choices、usage、finish_reason）
  6. 流式输出（stream=True）

运行方式：
  python hello_llm.py
"""

import json
import os
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

# 第一步：加载环境变量
# .env 文件保存着 API 密钥，绝对不能硬编码到代码里
# 层级：unit1-llm-api -> phase1-foundations -> projects -> 项目根目录（.env 在这里）
ROOT_DIR = Path(__file__).parent.parent.parent.parent
DATA_FILE = Path(__file__).parent / "data" / "demo_cases.json"
load_dotenv(dotenv_path=ROOT_DIR / ".env")

_client: OpenAI | None = None


def get_client() -> OpenAI:
    """Create the network client only when a live demo actually runs.

    Importing a module should stay offline and side-effect free.  This makes the
    pure message-building helpers usable in tests, notebooks and other units.
    """
    global _client
    if _client is not None:
        return _client
    api_key = os.getenv("DASHSCOPE_API_KEY")
    if not api_key:
        raise RuntimeError(
            "未找到 DASHSCOPE_API_KEY；请复制 .env.example 为 .env 并填写密钥"
        )
    _client = OpenAI(
        api_key=api_key,
        base_url=os.getenv("BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1"),
    )
    return _client

MODEL = os.getenv("DEFAULT_MODEL", "qwen-plus")
SEP = "=" * 52
EXTRA = {"enable_thinking": False}  # 关闭思维链，节省 ~90% token


def load_demo_cases() -> dict:
    """读取演示数据，便于学生改数据而不是改业务代码。"""
    return json.loads(DATA_FILE.read_text(encoding="utf-8"))


DEMO_CASES = load_demo_cases()


def build_messages(system_prompt: str, user_prompt: str) -> list[dict]:
    """统一构建 messages，方便在教程里观察 role 和 content 的配合方式。"""
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]


# ================================================================
# 演示 1：第一次调用 LLM + 响应结构解析
# ================================================================
def demo_hello() -> None:
    """第一次 API 调用，顺便看清 response 对象每个字段的含义。"""
    case = DEMO_CASES["hello_intro"]

    print(SEP)
    print("  演示 1：第一次调用 LLM API + 响应结构")
    print(SEP)

    response = get_client().chat.completions.create(
        model=MODEL,
        messages=build_messages(case["system_prompt"], case["user_prompt"]),
        temperature=0.7,
        max_tokens=200,
        extra_body=EXTRA,
    )

    # 最常用：取回复文本
    reply = response.choices[0].message.content

    print(f"\n[问] {case['user_prompt']}")
    print(f"\n[答]\n{reply}")

    # 完整响应结构展示
    print("\n--- response 对象关键字段 ---")
    print(f"  .model                             : {response.model}")
    print(f"  .choices[0].finish_reason          : {response.choices[0].finish_reason}")
    print("    'stop'   = 正常结束")
    print("    'length' = 被 max_tokens 截断，需增大上限")
    print(f"  .usage.prompt_tokens               : {response.usage.prompt_tokens}")
    print(f"  .usage.completion_tokens           : {response.usage.completion_tokens}")
    print(f"  .usage.total_tokens                : {response.usage.total_tokens}")


# ================================================================
# 演示 2：temperature 参数对比
# ================================================================
def demo_temperature() -> None:
    """同一个问题用不同 temperature，观察输出多样性的变化。"""
    case = DEMO_CASES["temperature_case"]
    prompt = case["prompt"]

    print(f"\n{SEP}")
    print("  演示 2：temperature 参数对比")
    print(SEP)
    print(f"[问] {prompt}\n")

    for temp in case["temperatures"]:
        response = get_client().chat.completions.create(
            model=MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=temp,
            max_tokens=30,
            extra_body=EXTRA,
        )
        reply = response.choices[0].message.content.strip()
        print(f"  temperature={temp:.1f}  ->  {reply}")

    print("\n  规律：temperature 越低回答越固定，越高越有创意但也越不稳定")
    print("  注意：本端点 temperature 上限为 1.0，超过会请求报错")


# ================================================================
# 演示 3：流式输出（Streaming）
# ================================================================
def demo_streaming() -> None:
    """stream=True 的完整用法，含 None 判断和 full_reply 拼接。"""
    case = DEMO_CASES["streaming_case"]

    print(f"\n{SEP}")
    print("  演示 3：流式输出（stream=True）")
    print(SEP)

    print(f"\n[问] {case['user_prompt']}")
    print("[答（流式）] ", end="", flush=True)

    stream = get_client().chat.completions.create(
        model=MODEL,
        messages=build_messages(case["system_prompt"], case["user_prompt"]),
        temperature=0.5,
        max_tokens=120,
        stream=True,
        extra_body=EXTRA,
    )

    full_reply = ""
    for chunk in stream:
        delta = chunk.choices[0].delta
        # 首尾 chunk 的 content 是 None，必须判断，否则 TypeError
        if delta.content is not None:
            print(delta.content, end="", flush=True)
            full_reply += delta.content

    print()  # 换行
    print(f"\n  [拼接完整回复] 共 {len(full_reply)} 字符")
    print("  注意：流式模式下 response.usage 不可用，无法直接统计 token 消耗")


# ================================================================
# 主程序
# ================================================================
if __name__ == "__main__":
    demo_hello()
    demo_temperature()
    demo_streaming()

    print(f"\n{SEP}")
    print("  [DONE] Unit 1 hello_llm.py 全部演示完成")
    print("  下一步：运行 chatbot.py 体验多轮对话")
    print(SEP)
