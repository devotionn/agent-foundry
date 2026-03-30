"""
Phase 3 / Unit 16 �?简历与面试准备
=====================================
�?LLM 驱动的面试准备工具集�?
  1. 技术题分类自测 �?覆盖 LangChain/LangGraph/RAG/向量数据�?Python 高频考点
  2. 模拟面试�?�?LLM 扮演 AI 工程师岗位面试官，追问并点评
  3. 简历描述优�?�?把模糊描述升级为量化版本
  4. STAR 法则优化 �?将项目故事结构化为面试标准格�?
  5. 综合评估报告 �?技术深�?/ 表达清晰�?/ 亮点密度 三维打分

运行：python interview_prep.py
"""

import os
import sys
from pathlib import Path
from textwrap import dedent

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI

ROOT_DIR = Path(__file__).parent.parent.parent.parent
load_dotenv(dotenv_path=ROOT_DIR / ".env")

OUTPUT_DIR = Path(__file__).parent / "data"

_API_KEY = os.getenv("DASHSCOPE_API_KEY") or os.getenv("OPENAI_API_KEY")
LLM_AVAILABLE = bool(_API_KEY)

llm = ChatOpenAI(
    model=os.getenv("DEFAULT_MODEL", "qwen3-coder-plus"),
    api_key=_API_KEY or "offline",
    base_url=os.getenv("BASE_URL"),
    temperature=0.4,
    max_tokens=600,
    model_kwargs={"extra_body": {"enable_thinking": False}},
) if LLM_AVAILABLE else None

SEP = "=" * 62
SEP2 = "-" * 62

# ================================================================
# 高频面试题题库（按类别分组）
# ================================================================

INTERVIEW_QUESTIONS = {
    "LangChain": [
        "LCEL �?| 管道符底层是什么原理？Runnable 接口定义了哪些方法？",
        "RunnableWithMessageHistory 和手动维�?history 有什么区别？什么场景用哪个�?,
        "OutputParser 解析失败时应该怎么处理？有哪些容错策略�?,
    ],
    "LangGraph": [
        "create_react_agent 和手�?StateGraph 的适用场景各是什么？",
        "LangGraph �?MemorySaver �?SqliteSaver 有什么区别？生产中用哪个�?,
        "如何�?LangGraph 中实现并发调用多个工具后合并结果�?,
        "条件�?add_conditional_edges 和普�?add_edge 的区别？",
    ],
    "RAG": [
        "chunk_size �?chunk_overlap 如何影响 RAG 质量？你会怎么调优�?,
        "MMR 检索和普通相似度检索的区别？MMR 适合什么场景？",
        "CRAG（自我纠�?RAG）的核心思路是什么？和普�?RAG 相比多了哪些步骤�?,
        "如何评估一�?RAG 系统的质量？有哪些量化指标？",
    ],
    "向量数据�?: [
        "FAISS �?IndexFlatL2、IndexIVFFlat、IndexHNSWFlat 分别适合什么规模？",
        "ChromaDB 的元数据过滤语法是什么？$and/$or 如何组合�?,
        "向量数据库和传统关系数据库的本质区别是什么？",
    ],
    "Python 异步": [
        "asyncio.gather �?asyncio.wait 有什么区别？分别用在什么场景？",
        "如何�?asyncio.Semaphore 限制并发 API 调用数量�?,
        "Python �?GIL �?asyncio 有影响吗？CPU 密集型任务该用什么？",
    ],
    "系统设计": [
        "设计一个支�?10 万用户的企业知识库问答系统，架构是什么？",
        "RAG 系统出现幻觉，你会从哪些维度排查�?,
        "如何�?RAG Agent 加上权限控制，防止用户越权访问文档？",
    ],
}

# ================================================================
# 演示 1：面试题分类自测（LLM 给出参考答案）
# ================================================================

def demo_tech_quiz() -> None:
    print(f"\n{SEP}")
    print("演示1：技术题分类自测（LLM 提供参考答案）")
    print(SEP)

    if not LLM_AVAILABLE:
        print("\n  [离线模式] 未检测到 API Key，显示题库结构（跳过 LLM 调用�?)
        for category, questions in INTERVIEW_QUESTIONS.items():
            print(f"\n  [{category}] �?{len(questions)} 道题")
            for q in questions:
                print(f"    �?{q}")
        print("\n[OK] 演示1 完成（离线）")
        return

    # 每个类别取第一题作为演�?
    demo_qs = {cat: qs[0] for cat, qs in INTERVIEW_QUESTIONS.items()}

    answer_prompt = ChatPromptTemplate.from_messages([
        ("system", (
            "你是一位有 5 年经验的 AI 工程师，正在帮助初级工程师准备技术面试。\n"
            "请给出简洁、准确、有深度的回答。包含：核心原理�?-3句）、关键代码或示例（如有）、一句话对比（如适用）。\n"
            "回答控制�?150 字以内�?
        )),
        ("human", "面试题：{question}"),
    ])
    chain = answer_prompt | llm | StrOutputParser()

    for category, question in demo_qs.items():
        print(f"\n  [{category}]")
        print(f"  Q: {question}")
        answer = chain.invoke({"question": question})
        print(f"  A: {answer.strip()}")

    print("\n[OK] 演示1 完成")


# ================================================================
# 演示 2：模拟面试官（追�?+ 点评�?
# ================================================================

def demo_mock_interviewer() -> None:
    print(f"\n{SEP}")
    print("演示2：模拟面试官 �?LLM 扮演面试官追问并点评")
    print(SEP)

    # 模拟：候选人给出一个水平中等的回答，面试官追问并点�?
    scenario = {
        "question": "请介绍一下你�?Agentic RAG 项目（unit14-rag-agent�?,
        "candidate_answer": (
            "我用 LangGraph �?LocalEmbeddings 做了一�?RAG Agent�?
            "可以回答技术问题，有路由功能，测试了几个问题都答对了�?
        ),
    }

    if not LLM_AVAILABLE:
        print("\n  [离线模式] 未检测到 API Key，显示固定样例（跳过 LLM 调用�?)
        print(f"\n  面试题：{scenario['question']}")
        print(f"  候选人答：{scenario['candidate_answer']}")
        print("  [需�?API Key 才能获得 LLM 面试官追问和点评]")
        print("\n[OK] 演示2 完成（离线）")
        return

    interviewer_prompt = ChatPromptTemplate.from_messages([
        ("system", dedent("""
            你是一位资�?AI 工程师面试官，正在面试一�?AI Agent 开发岗位的候选人�?
            
            面试风格�?
            - 专业但友�?
            - 根据候选人的回答，挑�?-2个技术细节深�?
            - 指出回答中含糊或缺失的部�?
            - 给出鼓励性但诚实的点�?
            
            回应格式�?
            1. [追问] 一个具体的技术追�?
            2. [点评] 对这次回答的评价�?0字以内，指出1个优点和1个改进点�?
        """).strip()),
        ("human", "面试题：{question}\n\n候选人回答：{answer}"),
    ])

    response = (interviewer_prompt | llm | StrOutputParser()).invoke({
        "question": scenario["question"],
        "answer": scenario["candidate_answer"],
    })

    print(f"\n  面试题：{scenario['question']}")
    print(f"\n  候选人回答（水平中等）�?)
    print(f"  \"{scenario['candidate_answer']}\"")
    print(f"\n  面试官反应：")
    print(f"  {response.strip()}")

    # 第二轮：候选人补充了细节后，面试官最终评�?
    follow_up_answer = (
        "补充一下：我用 LangGraph StateGraph 手写了路由节点（route_node）和检索节点（retrieve_node），"
        "route_query() 函数用关键词集合自动判断 tech / career / general 三类问题�?
        "向量检索用 shared/local_embeddings.py 里的 LocalEmbeddings—�?
        "基于 Counter 词频 + 余弦相似度，零外�?API 依赖�?
        "最后用 eval_runner.py 批量评估了检索问答准确率，形成了一个可复现的评估闭环�?
    )

    final_eval_prompt = ChatPromptTemplate.from_messages([
        ("system", "你是 AI 工程师面试官。根据候选人的补充回答，给出最终综合评价（技术深�?表达清晰/亮点密度�?-10分，总评一句话）�?),
        ("human", "追加回答：{answer}"),
    ])
    final = (final_eval_prompt | llm | StrOutputParser()).invoke({"answer": follow_up_answer})

    print(f"\n  候选人补充：\"{follow_up_answer[:80]}...\"")
    print(f"\n  面试官最终评价：")
    print(f"  {final.strip()}")
    print("\n[OK] 演示2 完成")


# ================================================================
# 演示 3：简历描述优化（模糊 �?量化�?
# ================================================================

RESUME_SAMPLES = [
    {
        "before": "�?LangChain �?LangGraph 开发了一�?Agent 项目",
        "context": "LangGraph StateGraph + LocalEmbeddings 词频检�?+ 关键词路由，eval_runner.py 批量评估框架",
    },
    {
        "before": "做了一�?RAG 系统，可以回答用户问�?,
        "context": "手写 chunk_text() 分块，LocalEmbeddings（Counter 词频 + 余弦相似度），来源追溯，retrieval_basics.py",
    },
    {
        "before": "实现了异�?API 调用功能",
        "context": "asyncio.gather 并发调用，Semaphore 限流，相比同步版本速度提升明显",
    },
]


def demo_resume_optimizer() -> None:
    print(f"\n{SEP}")
    print("演示3：简历描述优�?�?模糊描述升级为量化版�?)
    print(SEP)

    if not LLM_AVAILABLE:
        print("\n  [离线模式] 显示简历样例（跳过 LLM 优化）：")
        for sample in RESUME_SAMPLES:
            print(f"\n  原描述：{sample['before']}")
            print(f"  背景信息：{sample['context']}")
        print("\n[OK] 演示3 完成（离线）")
        return

    optimize_prompt = ChatPromptTemplate.from_messages([
        ("system", (
            "你是一位专业的技术简历优化师。\n"
            "将含糊的项目描述改写为：动作�?+ 技术栈 + 规模/难点 + 量化成果。\n"
            "要求：一句话，不超过 60 字，不要加废话，直接给改写后的版本�?
        )),
        ("human", "原描述：{before}\n项目背景：{context}"),
    ])
    chain = optimize_prompt | llm | StrOutputParser()

    for sample in RESUME_SAMPLES:
        print(f"\n  原描述：{sample['before']}")
        optimized = chain.invoke(sample)
        print(f"  优化后：{optimized.strip()}")

    print("\n[OK] 演示3 完成")


# ================================================================
# 演示 4：STAR 法则优化（项目介绍结构化�?
# ================================================================

def demo_star_optimizer() -> None:
    print(f"\n{SEP}")
    print("演示4：STAR 法则优化 �?项目故事结构�?)
    print(SEP)

    raw_story = (
        "我做了一�?RAG Agent，用�?LangGraph �?LocalEmbeddings�?
        "一开始检索质量不稳定，词频匹配对同义词没有效果�?
        "后来发现是知识库文档分块太大，把 chunk_size 调小后召回率明显改善�?
        "最后用 eval_runner.py 写了批量评估脚本，可以跑多个测试问题看准确率�?
    )

    if not LLM_AVAILABLE:
        print("\n  [离线模式] 显示原始描述（跳�?LLM 改写）：")
        print(f"  \"{raw_story}\"")
        print("\n  [需�?API Key 才能生成 STAR 结构化版本]")
        print("\n[OK] 演示4 完成（离线）")
        return

    star_prompt = ChatPromptTemplate.from_messages([
        ("system", dedent("""
            你是面试教练。将候选人的项目描述改写为标准 STAR 格式�?
            
            **S（Situation�?*：项目背景和挑战�?句）
            **T（Task�?*：你的具体任务和目标�?句）
            **A（Action�?*：你采取的关键技术行动（2-3个要点，带技术术语）
            **R（Result�?*：可量化的结果（数据/对比�?
            
            语言专业精炼，每项不超过 40 字�?
        """).strip()),
        ("human", "原始描述：{story}"),
    ])

    star_result = (star_prompt | llm | StrOutputParser()).invoke({"story": raw_story})

    print(f"\n  原始描述（未结构化）�?)
    print(f"  \"{raw_story}\"")
    print(f"\n  STAR 结构化后�?)
    for line in star_result.strip().split("\n"):
        print(f"  {line}")

    print("\n[OK] 演示4 完成")


# ================================================================
# 演示 5：综合评�?�?模拟完整面试打分
# ================================================================

MOCK_INTERVIEW_QA = [
    {
        "question": "解释一�?LangGraph �?MemorySaver 工作原理",
        "answer": "MemorySaver �?LangGraph 的内存检查点，通过 thread_id 区分不同对话。每�?invoke 时会把当�?State 存到内存，下次同一 thread_id 调用时恢复历史状态，实现多轮记忆。重启后数据丢失，生产中要换�?SqliteSaver�?,
    },
    {
        "question": "你的项目�?route_query() 是怎么决定路由�?tech 还是 career �?,
        "answer": "route_query() 用关键词集合计数——分别统计技术关键词和职场关键词的命中数，谁多就路由到哪类，都少�?general 直接回答。这是确定性逻辑，优点是可预测、可单测；缺点是语义模糊时可能判断错。生产中可以替换�?LLM 分类，接口不变：同样返回 RouteType 枚举，上�?LangGraph 图不需要改�?,
    },
    {
        "question": "LocalEmbeddings 和真实嵌入模型的核心差异是什么？你的项目为什么用�?,
        "answer": "LocalEmbeddings �?shared/local_embeddings.py 里自己写的，基于 collections.Counter 词频 + 余弦相似度，零外部依赖。核心局限：无法捕获同义词（'笔记�? vs 'laptop' 相似�?0），适合汉字共享词的匹配场景。项目里用它是为了让整个 Phase 2 完全离线可运行，不消�?Token——这是刻意的教学设计。生产替换只需换掉 LocalEmbeddings，上层检索逻辑不变，这就是 embeddings 抽象层的价值�?,
    },
]


def demo_comprehensive_eval() -> None:
    print(f"\n{SEP}")
    print("演示5：综合面试评�?�?三维打分报告")
    print(SEP)

    if not LLM_AVAILABLE:
        print("\n  [离线模式] 显示答题记录（跳�?LLM 评分）：")
        for i, qa in enumerate(MOCK_INTERVIEW_QA, 1):
            print(f"\n  Q{i}: {qa['question']}")
            print(f"  A{i}: {qa['answer'][:100]}...")
        print("\n[OK] 演示5 完成（离线）")
        return

    eval_prompt = ChatPromptTemplate.from_messages([
        ("system", dedent("""
            你是资深 AI 工程师面试官，对候选人�?3 道答题进行综合评估�?
            
            评分维度（各1-10分）�?
            - 技术深度：对原理和实现细节的理解程�?
            - 表达清晰：是否用词精准、逻辑连贯
            - 亮点密度：答案中出现的量化数�?技术细�?踩坑经验
            
            输出格式�?
            技术深度：X/10 �?[一句点评]
            表达清晰：X/10 �?[一句点评]  
            亮点密度：X/10 �?[一句点评]
            综合评价：[2句话，指出最强项和最需改进的地方]
            录用建议：[初级/中级/有条件录�?建议拒绝]
        """).strip()),
        ("human", "{qa_text}"),
    ])

    qa_text = "\n\n".join(
        f"Q{i+1}: {qa['question']}\nA{i+1}: {qa['answer']}"
        for i, qa in enumerate(MOCK_INTERVIEW_QA)
    )

    print(f"  [模拟面试 3 道题答题记录]")
    for i, qa in enumerate(MOCK_INTERVIEW_QA, 1):
        print(f"\n  Q{i}: {qa['question']}")
        print(f"  A{i}: {qa['answer'][:80]}...")

    report = (eval_prompt | llm | StrOutputParser()).invoke({"qa_text": qa_text})

    print(f"\n  {'='*50}")
    print(f"  [综合评估报告]")
    print(f"  {'='*50}")
    for line in report.strip().split("\n"):
        print(f"  {line}")

    print("\n[OK] 演示5 完成")


# ================================================================
# 主程�?
# ================================================================

if __name__ == "__main__":
    print(SEP)
    print("  Phase 3 / Unit 12 �?简历与面试准备")
    print("  技术题自测 | 模拟面试�?| 简历优�?| STAR法则 | 综合打分")
    if not LLM_AVAILABLE:
        print("  [离线模式] 未检测到 API Key，演示将显示题库/样例，跳�?LLM 调用")
    print(SEP)

    demo_tech_quiz()
    demo_mock_interviewer()
    demo_resume_optimizer()
    demo_star_optimizer()
    demo_comprehensive_eval()

    print(f"\n{SEP}")
    print("  [DONE] 面试准备工具全部演示完成�?)
    if LLM_AVAILABLE:
        # 将面试题题库保存到文件，方便离线复盘
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        q_lines = ["# AI 工程师面试题库\n\n"]
        for category, questions in INTERVIEW_QUESTIONS.items():
            q_lines.append(f"## {category}\n\n")
            for q in questions:
                q_lines.append(f"- {q}\n")
            q_lines.append("\n")
        q_path = OUTPUT_DIR / "interview_questions.md"
        q_path.write_text("".join(q_lines), encoding="utf-8")
        print(f"  [已保存题库] {q_path}")
    print(SEP)
