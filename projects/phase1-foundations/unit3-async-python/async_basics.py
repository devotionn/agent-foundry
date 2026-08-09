"""
Unit 3 - Python async programming for LLM applications.

Run:
  python async_basics.py
"""

from __future__ import annotations

import asyncio
import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv
from openai import AsyncOpenAI, OpenAI

THIS_DIR = Path(__file__).resolve().parent
if str(THIS_DIR) not in sys.path:
    sys.path.insert(0, str(THIS_DIR))

from unit3_shared import (
    build_summary_messages,
    build_user_messages,
    compute_speedup,
    describe_concurrency_plan,
    estimate_batch_rounds,
    format_batch_result,
    load_async_cases,
    validate_async_cases,
)

ROOT_DIR = THIS_DIR.parents[2]
load_dotenv(dotenv_path=ROOT_DIR / ".env")

ASYNC_CASES = load_async_cases()
SETTINGS = ASYNC_CASES["demo_settings"]
MODEL = os.getenv("DEFAULT_MODEL", "qwen-plus")
BASE_URL = os.getenv("BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")
SEP = "=" * 55
EXTRA = {"enable_thinking": False}


def require_api_key() -> str:
    """Validate credentials at the live-call boundary, not during import."""
    api_key = os.getenv("DASHSCOPE_API_KEY")
    if not api_key:
        raise RuntimeError("未找到 DASHSCOPE_API_KEY；请先配置项目根目录 .env")
    return api_key


def get_async_client() -> AsyncOpenAI:
    return AsyncOpenAI(api_key=require_api_key(), base_url=BASE_URL)


def sync_call(prompt: str) -> str:
    """Synchronous call: the next request must wait for this one to finish."""
    client = OpenAI(api_key=require_api_key(), base_url=BASE_URL)
    response = client.chat.completions.create(
        model=MODEL,
        messages=build_user_messages(prompt),
        max_tokens=30,
        extra_body=EXTRA,
    )
    return (response.choices[0].message.content or "").strip()


async def async_call(prompt: str, sem: asyncio.Semaphore, client: AsyncOpenAI) -> str:
    """
    Async call: waiting for network I/O no longer blocks the whole program.

    The caller must pass in the shared semaphore. Creating a new semaphore
    inside each call would remove the concurrency limit entirely.
    """
    async with sem:
        response = await client.chat.completions.create(
            model=MODEL,
            messages=build_user_messages(prompt),
            max_tokens=30,
            extra_body=EXTRA,
        )
    return (response.choices[0].message.content or "").strip()


def demo_sync_vs_async() -> None:
    """Compare blocking sync calls with concurrent async calls."""
    prompts = ASYNC_CASES["season_prompts"]
    concurrency = int(SETTINGS["sync_vs_async_concurrency"])

    print("\n" + SEP)
    print("  演示1：同步串行 vs 异步并发 速度对比")
    print(SEP)
    print(f"  {describe_concurrency_plan(len(prompts), concurrency)}")

    print("\n【同步串行】逐个调用（每个都要等上一个完成）：")
    t0 = time.perf_counter()
    sync_results = []
    for prompt in prompts:
        result = sync_call(prompt)
        sync_results.append(result)
        print(f"  {prompt} -> {result}")
    sync_time = time.perf_counter() - t0
    print(f"  耗时：{sync_time:.2f}s")

    print("\n【异步并发】同时发出所有请求（网络等待时间重叠）：")

    async def run_all_async() -> float:
        sem = asyncio.Semaphore(concurrency)
        t0 = time.perf_counter()
        async with get_async_client() as client:
            results = await asyncio.gather(
                *[async_call(prompt, sem, client) for prompt in prompts]
            )
        elapsed = time.perf_counter() - t0
        for prompt, result in zip(prompts, results):
            print(f"  {prompt} -> {result}")
        print(f"  耗时：{elapsed:.2f}s")
        return elapsed

    async_time = asyncio.run(run_all_async())
    speedup = compute_speedup(sync_time, async_time)

    print(f"\n[结论] 异步并发比同步串行快约 {speedup:.2f}x")
    print("  关键不是 CPU 更强，而是等待时间被重叠了。")


async def fetch_answer(
    question: str,
    idx: int,
    sem: asyncio.Semaphore,
    client: AsyncOpenAI,
) -> dict[str, str | int]:
    """Fetch one short answer while making task ordering visible in the logs."""
    print(f"  [任务{idx}] 开始：{question[:15]}...")
    async with sem:
        response = await client.chat.completions.create(
            model=MODEL,
            messages=build_user_messages(question),
            max_tokens=50,
            extra_body=EXTRA,
        )
    answer = (response.choices[0].message.content or "").strip()
    print(f"  [任务{idx}] 完成：{answer[:30]}...")
    return {"question": question, "answer": answer, "idx": idx}


async def demo_gather_and_order(sem: asyncio.Semaphore, client: AsyncOpenAI) -> None:
    """Show that gather preserves submission order, not completion order."""
    print("\n" + SEP)
    print("  演示2：asyncio.gather 并发 + 结果顺序")
    print(SEP)
    print("\n注意观察：任务启动顺序和完成顺序可能不同。")
    print("但 gather 的返回值，永远按传入顺序排列。\n")

    questions = ASYNC_CASES["gather_questions"]
    results = await asyncio.gather(
        *[fetch_answer(question, i + 1, sem, client) for i, question in enumerate(questions)]
    )

    print("\n[结果] 最终结果（顺序固定）：")
    for result in results:
        print(f"  Q: {result['question'][:25]}...")
        print(f"  A: {result['answer'][:50]}")
        print()


async def demo_async_streaming(client: AsyncOpenAI) -> None:
    """Demonstrate token-style streaming with async iteration."""
    case = ASYNC_CASES["streaming_case"]

    print("\n" + SEP)
    print("  演示3：异步流式输出")
    print(SEP)
    print("\n[AI] ", end="", flush=True)

    stream = await client.chat.completions.create(
        model=MODEL,
        messages=build_user_messages(case["user_prompt"], system_prompt=case["system_prompt"]),
        max_tokens=300,
        stream=True,
        extra_body=EXTRA,
    )
    async for chunk in stream:
        delta = chunk.choices[0].delta
        if delta.content is not None:
            print(delta.content, end="", flush=True)

    print("\n")


async def safe_llm_call(
    prompt: str,
    sem: asyncio.Semaphore,
    client: AsyncOpenAI,
    timeout: float = 15.0,
) -> str:
    """Production-style wrapper with timeout handling and readable degradation."""
    try:
        result = await asyncio.wait_for(async_call(prompt, sem, client), timeout=timeout)
        return result
    except asyncio.TimeoutError:
        return f"[超时：{timeout}s 内未响应]"
    except Exception as error:
        return f"[错误：{type(error).__name__}: {str(error)[:80]}]"


async def demo_batch_with_error_handling(sem: asyncio.Semaphore, client: AsyncOpenAI) -> None:
    """Batch calls where one degraded request does not take down the whole batch."""
    print("\n" + SEP)
    print("  演示4：批量调用 + 容错处理")
    print(SEP)

    tasks = ASYNC_CASES["batch_tasks"]
    timeout = float(SETTINGS["batch_timeout_seconds"])

    print(f"\n并发发送 {len(tasks)} 个请求（带超时保护）：")
    print(f"  {describe_concurrency_plan(len(tasks), int(SETTINGS['main_concurrency']))}")

    results = await asyncio.gather(
        *[safe_llm_call(task, sem, client, timeout=timeout) for task in tasks],
        return_exceptions=True,
    )

    for task, result in zip(tasks, results):
        print(f"  {format_batch_result(task, result)}")


async def summarize(
    text: str,
    style: str,
    sem: asyncio.Semaphore,
    client: AsyncOpenAI,
) -> str:
    """Summarize the same article in different styles."""
    async with sem:
        response = await client.chat.completions.create(
            model=MODEL,
            messages=build_summary_messages(text, style),
            max_tokens=50,
            extra_body=EXTRA,
        )
    return (response.choices[0].message.content or "").strip()


async def demo_multi_style_summary(sem: asyncio.Semaphore, client: AsyncOpenAI) -> None:
    """Generate multiple summaries in parallel for the same article."""
    print("\n" + SEP)
    print("  演示5：并发生成多风格摘要（实际场景）")
    print(SEP)

    article = ASYNC_CASES["summary_article"]
    styles = ASYNC_CASES["summary_styles"]

    print(f"\n原文：{article.strip()[:60]}...\n")
    print(f"并发生成 {len(styles)} 种风格摘要：")
    print(f"  {describe_concurrency_plan(len(styles), int(SETTINGS['main_concurrency']))}")

    t0 = time.perf_counter()
    results = await asyncio.gather(
        *[summarize(article, style, sem, client) for style in styles]
    )
    elapsed = time.perf_counter() - t0

    for style, result in zip(styles, results):
        print(f"  [{style}] {result}")
    print(f"\n  耗时 {elapsed:.2f}s 完成 {len(styles)} 个并发请求")


async def main() -> None:
    """Run the async section of Unit 3."""
    sem = asyncio.Semaphore(int(SETTINGS["main_concurrency"]))
    notes = ASYNC_CASES["teaching_notes"]

    print(SEP)
    print("  Phase 1 / Unit 3 - Python 异步编程实战")
    print(SEP)
    print(f"  核心心智模型：{notes['core_goal']}")
    print(f"  gather 规则：{notes['gather_order_rule']}")
    print(f"  流控原因：{notes['semaphore_reason']}")

    async with get_async_client() as client:
        await demo_gather_and_order(sem, client)
        await demo_async_streaming(client)
        await demo_batch_with_error_handling(sem, client)
        await demo_multi_style_summary(sem, client)

    print("\n" + SEP)
    print("  [DONE] Unit 3 async_basics.py 全部演示完成")
    print("  核心收获：IO 密集型任务用 async，CPU 密集型任务用 multiprocessing")
    print("  下一步：Unit 4 - Function Calling")
    print(SEP)


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

    demo_sync_vs_async()
    asyncio.run(main())

