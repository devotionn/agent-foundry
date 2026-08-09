"""Phase 3 / Unit 16: evidence-first interview practice.

The default path is deterministic and offline. Importing this module does not
read secrets, create a client, or send a request. Use ``--live`` explicitly when
you want model feedback after completing the offline practice.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import Protocol


ROOT_DIR = Path(__file__).resolve().parents[3]
OUTPUT_DIR = Path(__file__).parent / "data"


class Invokable(Protocol):
    def invoke(self, messages: list[object]) -> object: ...


INTERVIEW_QUESTIONS = {
    "LangChain": [
        "LCEL 的管道符如何组合 Runnable？invoke、ainvoke、stream、batch 分别解决什么问题？",
        "RunnableWithMessageHistory 和手动维护 history 有什么区别？",
        "OutputParser 解析失败时应该在哪个边界处理？",
    ],
    "LangGraph": [
        "预构建 ReAct Agent 和手写 StateGraph 各适合什么场景？",
        "内存 checkpoint 与持久化 checkpoint 的边界是什么？",
        "如何限制工具循环轮次并留下可诊断状态？",
    ],
    "RAG": [
        "chunk_size 和 chunk_overlap 如何影响召回与上下文噪声？",
        "检索质量、答案质量和引用质量为什么要分开评估？",
        "发现 RAG 幻觉时，你会按什么顺序定位第一失败边界？",
    ],
    "向量数据库": [
        "Flat、IVF、HNSW 的速度、召回率和内存取舍是什么？",
        "为什么相似度阈值不能脱离 embedding 模型和数据分布固定解释？",
        "元数据过滤应该发生在检索链路的哪个边界？",
    ],
    "Python 异步": [
        "asyncio.gather 与 asyncio.wait 的失败语义有什么区别？",
        "Semaphore 限制的是并发量还是请求速率？",
        "CPU 密集任务为什么不能只靠 asyncio 提速？",
    ],
    "系统设计": [
        "如何给企业知识库问答系统设计身份、授权与文档级访问控制？",
        "如何让 Agent 的重试、降级和人工审核都可观察？",
        "上线前你会建立哪些离线基线和在线指标？",
    ],
}


RESUME_SAMPLES = [
    {
        "before": "用 LangGraph 做了一个 RAG Agent",
        "evidence": "实现 route/retrieve/answer 状态流，并用固定问题集记录路由准确率",
    },
    {
        "before": "优化了检索效果",
        "evidence": "在同一 20 题评测集上比较两种 chunk_size，并记录 recall@k",
    },
]


MOCK_INTERVIEW_QA = [
    {
        "question": "你的 Agent 如何防止无限工具循环？",
        "answer": "状态中记录 round_count，路由前检查错误和最大轮次，并测试终止分支。",
        "required_evidence": ["round_count", "最大轮次", "测试"],
    },
    {
        "question": "为什么关键词覆盖率不能代表答案正确？",
        "answer": "关键词会产生事实错误的假阳性，也会漏掉正确改写，因此还要检查引用和事实。",
        "required_evidence": ["假阳性", "引用", "事实"],
    },
]


def _required_text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be non-empty text")
    return value.strip()


def build_star_story(
    *,
    situation: str,
    task: str,
    actions: list[str],
    result: str,
) -> str:
    """Build a STAR answer while keeping claims separate from actions."""
    clean_actions = [_required_text(action, "action") for action in actions]
    if not clean_actions:
        raise ValueError("actions must contain at least one item")
    return "\n".join([
        f"S — {_required_text(situation, 'situation')}",
        f"T — {_required_text(task, 'task')}",
        f"A — {'; '.join(clean_actions)}",
        f"R — {_required_text(result, 'result')}",
    ])


def score_answer_evidence(answer: str, required_terms: list[str]) -> float:
    """Return keyword coverage as a practice signal, never as truth."""
    folded_answer = _required_text(answer, "answer").casefold()
    terms = {
        term.strip().casefold()
        for term in required_terms
        if isinstance(term, str) and term.strip()
    }
    if not terms:
        return 0.0
    return sum(term in folded_answer for term in terms) / len(terms)


def render_question_bank() -> str:
    """Render the maintained question bank without calling a model."""
    lines = ["# AI 工程师面试题库\n"]
    for category, questions in INTERVIEW_QUESTIONS.items():
        lines.append(f"\n## {category}\n")
        lines.extend(f"\n- {question}" for question in questions)
        lines.append("\n")
    return "".join(lines)


def save_question_bank(path: Path | None = None) -> Path:
    """Write a reviewable offline artifact only when explicitly requested."""
    destination = path or OUTPUT_DIR / "interview_questions.md"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(render_question_bank(), encoding="utf-8")
    return destination


def make_live_llm() -> Invokable:
    """Create the optional provider client at the explicit live boundary."""
    from dotenv import load_dotenv
    from langchain_openai import ChatOpenAI

    load_dotenv(ROOT_DIR / ".env")
    api_key = os.getenv("DASHSCOPE_API_KEY") or os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("DASHSCOPE_API_KEY or OPENAI_API_KEY is required for --live")

    kwargs: dict[str, object] = {
        "model": os.getenv("DEFAULT_MODEL", "qwen-plus"),
        "api_key": api_key,
        "temperature": 0.3,
        "max_tokens": 600,
    }
    if base_url := os.getenv("BASE_URL"):
        kwargs["base_url"] = base_url
    return ChatOpenAI(**kwargs)


def ask_live(llm: Invokable, *, system: str, prompt: str) -> str:
    """Invoke a supplied model and normalize its text boundary."""
    from langchain_core.messages import HumanMessage, SystemMessage

    response = llm.invoke([
        SystemMessage(content=system),
        HumanMessage(content=prompt),
    ])
    content = getattr(response, "content", None)
    if not isinstance(content, str) or not content.strip():
        raise RuntimeError("model returned no text content")
    return content.strip()


def demo_tech_quiz(llm: Invokable | None = None) -> None:
    print("\n[1/5] 技术题：先独立回答，再对照证据")
    for category, questions in INTERVIEW_QUESTIONS.items():
        print(f"- {category}: {questions[0]}")
    if llm:
        question = INTERVIEW_QUESTIONS["LangGraph"][2]
        print("\nLive feedback:")
        print(ask_live(
            llm,
            system="你是严格的技术面试教练。区分事实、假设和候选人真实证据，不替候选人编造经历。",
            prompt=f"给这道题提供评分要点和追问，不要直接写背诵稿：{question}",
        ))


def demo_mock_interviewer(llm: Invokable | None = None) -> None:
    print("\n[2/5] 模拟追问：把框架名展开成数据流和失败边界")
    answer = MOCK_INTERVIEW_QA[0]["answer"]
    print(f"示例回答：{answer}")
    if llm:
        print(ask_live(
            llm,
            system="你是 AI 工程面试官。只追问实现细节、失败行为和验证证据。",
            prompt=f"针对这段回答提出一个追问，并指出一个缺失证据：{answer}",
        ))


def demo_resume_optimizer(llm: Invokable | None = None) -> None:
    print("\n[3/5] 简历：动作 + 边界 + 证据，不编造指标")
    for sample in RESUME_SAMPLES:
        print(f"- 原句：{sample['before']}")
        print(f"  已有证据：{sample['evidence']}")
    if llm:
        sample = RESUME_SAMPLES[0]
        print(ask_live(
            llm,
            system="你是技术简历编辑。只能使用给定证据；缺少数字时标注[需补测量]，禁止虚构。",
            prompt=f"将原句改写为一条可核验项目描述。原句：{sample['before']}\n证据：{sample['evidence']}",
        ))


def demo_star_optimizer(llm: Invokable | None = None) -> None:
    print("\n[4/5] STAR：结果必须能回到测量证据")
    story = build_star_story(
        situation="固定评测集上的检索召回不稳定",
        task="定位第一个失败边界并建立可复现基线",
        actions=["记录 retrieval/citation 分层指标", "比较两种 chunk_size"],
        result="保留每次实验配置与结果；未测量提升幅度，不虚构百分比",
    )
    print(story)
    if llm:
        print(ask_live(
            llm,
            system="你是面试教练。检查 STAR 四部分是否有因果跳跃或不可核验主张。",
            prompt=story,
        ))


def demo_comprehensive_eval(llm: Invokable | None = None) -> None:
    print("\n[5/5] 评估：关键词覆盖只是反馈信号")
    for item in MOCK_INTERVIEW_QA:
        score = score_answer_evidence(item["answer"], item["required_evidence"])
        print(f"- {item['question']}\n  evidence coverage={score:.2f}; 仍需人工检查事实和表达")
    if llm:
        transcript = "\n\n".join(
            f"Q: {item['question']}\nA: {item['answer']}" for item in MOCK_INTERVIEW_QA
        )
        print(ask_live(
            llm,
            system="你是面试评审。分别评价技术深度、表达清晰度、证据密度；引用原回答，不虚构项目事实。",
            prompt=transcript,
        ))


DEMOS = {
    "quiz": demo_tech_quiz,
    "mock": demo_mock_interviewer,
    "resume": demo_resume_optimizer,
    "star": demo_star_optimizer,
    "eval": demo_comprehensive_eval,
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Evidence-first AI engineering interview practice")
    parser.add_argument("--live", action="store_true", help="request optional model feedback")
    parser.add_argument("--write-bank", action="store_true", help="write the offline question bank")
    parser.add_argument("--demo", choices=["all", *DEMOS], default="all")
    args = parser.parse_args()

    llm = make_live_llm() if args.live else None
    selected = DEMOS.values() if args.demo == "all" else (DEMOS[args.demo],)
    for demo in selected:
        demo(llm)

    if args.write_bank:
        print(f"\nQuestion bank written to: {save_question_bank()}")
    if not args.live:
        print("\nOffline practice complete. Use --live only after writing your own answer.")


if __name__ == "__main__":
    main()
