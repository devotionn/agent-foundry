"""
Phase 3 / Unit 15 — 作品集打磨
================================
这个脚本做三件事：
  1. 扫描所有项目，输出结构化作品集概览（代码行数、文件数、技术栈）
  2. 为每个核心项目生成亮点卡片（用于简历和 GitHub README）
  3. 生成 GitHub README 模板 / 简历项目描述模板

输出：
  - 控制台：作品集总览报告
  - 文件：data/portfolio_report.md（可直接复制到 GitHub README）

运行：python portfolio_builder.py
"""

import os
import sys
from pathlib import Path
from textwrap import dedent

ROOT_DIR = Path(__file__).parent.parent.parent.parent
PROJECTS_DIR = ROOT_DIR / "projects"
OUTPUT_DIR = Path(__file__).parent / "data"

SEP = "=" * 62
SEP2 = "-" * 62


# ================================================================
# 1. 项目扫描 — 统计代码量和技术栈
# ================================================================

PROJECT_META = {
    # phase1
    "unit1-llm-api": {
        "title": "LLM API 基础",
        "desc": "用 OpenAI SDK 调用大模型：同步/流式输出、多轮对话、Token 计算",
        "key_files": ["hello_llm.py", "chatbot.py"],
        "tech": ["openai", "python"],
        "phase": 1,
    },
    "unit2-prompt-engineering": {
        "title": "Prompt 工程",
        "desc": "系统化 Prompt 技巧：角色设定、思维链、少样本、结构化输出",
        "key_files": ["prompt_techniques.py", "structured_chatbot.py"],
        "tech": ["openai", "python"],
        "phase": 1,
    },
    "unit3-async-python": {
        "title": "Python 异步编程",
        "desc": "asyncio 深度实战：事件循环、gather、Semaphore、并发 API 调用",
        "key_files": ["async_basics.py"],
        "tech": ["asyncio", "aiohttp", "python"],
        "phase": 1,
    },
    "unit4-function-calling": {
        "title": "Function Calling",
        "desc": "工具调用协议：@tool 装饰器、并行工具调用、Agent 循环实现",
        "key_files": ["function_calling_basics.py", "multi_tool_agent.py"],
        "tech": ["openai", "function-calling", "python"],
        "phase": 1,
    },
    "unit5-smart-assistant": {
        "title": "星智 CLI 助手 v1",
        "desc": "Phase 1 综合项目：CLI 交互助手，支持天气/计算/笔记/时间 4 类工具，多轮对话",
        "key_files": ["main.py", "assistant.py", "tools.py", "demo.py"],
        "tech": ["openai", "function-calling", "asyncio", "python"],
        "phase": 1,
        "highlight": True,
    },
    # phase2
    "unit10-langchain": {
        "title": "LangChain LCEL 基础",
        "desc": "LCEL 管道迁移：ChatPromptTemplate、OutputParser、RunnableParallel、结构化链",
        "key_files": ["langchain_runtime_demo.py", "lcel_migration.py", "lcel_real_demo.py", "structured_chain_lab.py"],
        "tech": ["langchain", "lcel", "python"],
        "phase": 2,
    },
    "unit11-langgraph": {
        "title": "LangGraph Agent",
        "desc": "有状态工作流：StateGraph 条件路由、create_react_agent、MemorySaver 持久记忆",
        "key_files": ["react_agent_real.py", "langgraph_runtime_demo.py", "state_graph_lab.py", "tool_workflow_agent.py"],
        "tech": ["langgraph", "langchain", "python"],
        "phase": 2,
    },
    "unit12-rag": {
        "title": "RAG 知识库问答",
        "desc": "检索增强生成：手写分块（chunk_text）、LocalEmbeddings 词频向量化、最小 RAG 问答、来源追溯",
        "key_files": ["retrieval_basics.py", "local_rag_qa.py"],
        "tech": ["python", "rag", "local-embeddings"],
        "phase": 2,
    },
    "unit13-vectordb": {
        "title": "向量数据库",
        "desc": "持久化向量检索：ChromaDB CRUD、FAISS 索引（Flat/HNSW）对比、元数据过滤、持久化 RAG",
        "key_files": ["vectordb_basics_new.py", "persistent_rag.py"],
        "tech": ["chromadb", "faiss", "python"],
        "phase": 2,
    },
    "unit14-rag-agent": {
        "title": "星智 Agent v3（RAG 增强版）",
        "desc": "Phase 2 综合项目：LangGraph 状态图 + 关键词路由 + LocalEmbeddings RAG + 内置评估框架",
        "key_files": ["rag_agent_graph.py", "langgraph_rag_runtime.py", "eval_runner.py"],
        "tech": ["langgraph", "python", "rag", "local-embeddings"],
        "phase": 2,
        "highlight": True,
    },
}


def count_lines(path: Path) -> int:
    try:
        return len(path.read_text(encoding="utf-8").splitlines())
    except Exception:
        return 0


def scan_project(unit_name: str) -> dict:
    """扫描项目目录，统计代码行数和文件数"""
    phase_dir = "phase1-foundations" if PROJECT_META[unit_name]["phase"] == 1 else "phase2-agent-core"
    proj_dir = PROJECTS_DIR / phase_dir / unit_name
    if not proj_dir.exists():
        return {"lines": 0, "files": 0, "dir_exists": False}

    py_files = list(proj_dir.rglob("*.py"))
    total_lines = sum(count_lines(f) for f in py_files)
    return {"lines": total_lines, "files": len(py_files), "dir_exists": True}


# ================================================================
# 2. 作品集总览报告
# ================================================================

def demo_portfolio_overview() -> None:
    print(f"\n{SEP}")
    print("演示1：作品集总览扫描")
    print(SEP)

    phase1_total_lines = 0
    phase2_total_lines = 0

    print(f"\n  {'单元':<28} {'文件数':>5} {'代码行':>7}  技术栈")
    print(f"  {SEP2}")

    for unit, meta in PROJECT_META.items():
        stats = scan_project(unit)
        mark = " [*]" if meta.get("highlight") else ""
        phase_tag = f"[P{meta['phase']}]"
        tech_str = " / ".join(meta["tech"][:3])
        print(f"  {phase_tag} {meta['title']:<22}{mark:>4}  {stats['files']:>3}个  {stats['lines']:>5}行  {tech_str}")
        if meta["phase"] == 1:
            phase1_total_lines += stats["lines"]
        else:
            phase2_total_lines += stats["lines"]

    total = phase1_total_lines + phase2_total_lines
    print(f"\n  Phase 1 小计：{phase1_total_lines} 行")
    print(f"  Phase 2 小计：{phase2_total_lines} 行")
    print(f"  全部合计：{total} 行代码（{len(PROJECT_META)} 个项目，{sum(1 for m in PROJECT_META.values() if m.get('highlight')) * 1} 个综合项目）")
    print(f"\n  [*] = 综合项目（适合作为简历主打展示）")

    print("\n[OK] 演示1 完成")


# ================================================================
# 3. 项目亮点卡片（用于简历）
# ================================================================

HIGHLIGHT_CARDS = {
    "unit5-smart-assistant": {
        "name": "星智 CLI 智能助手（Phase 1 综合项目）",
        "stack": "Python asyncio + OpenAI Function Calling",
        "what_built": "一个支持多工具调用的 CLI 对话助手",
        "features": [
            "4 类工具（天气查询 / 数学计算 / 笔记管理 / 时间获取）",
            "基于 Function Calling 协议，LLM 自主决策调用哪个工具",
            "异步并发架构，同时调用多个工具时响应无阻塞",
            "多轮对话记忆，上下文连贯",
        ],
        "metrics": "5 个核心文件，约 400 行代码，工具扩展零 if-else",
        "resume_line": (
            "开发 CLI 智能助手，基于 OpenAI Function Calling 实现 4 类工具自动路由，"
            "asyncio 并发架构，工具调用零硬编码"
        ),
    },
    "unit14-rag-agent": {
        "name": "星智 Agent v3 — RAG 增强版（Phase 2 综合项目）",
        "stack": "LangGraph StateGraph + LocalEmbeddings + 关键词路由",
        "what_built": "一个有知识库检索、路由决策、可批量评估的 RAG Agent",
        "features": [
            "LangGraph StateGraph 实现路由 → 检索 → 生成完整有状态工作流",
            "LocalEmbeddings 词频向量化：Counter + 余弦相似度，零外部 API 依赖",
            "route_query() 关键词路由：自动区分技术 / 职场 / 通用三类问题",
            "内置评估框架（eval_runner.py）：可批量测试 RAG 回答准确率",
        ],
        "metrics": "3 个核心文件，约 400 行代码，端到端 RAG Pipeline，支持离线评估",
        "resume_line": (
            "构建 Agentic RAG 系统：LangGraph 有状态工作流 + 关键词路由 + "
            "LocalEmbeddings 本地词频检索，集成评估框架进行系统性准确率测试"
        ),
    },
}


def demo_highlight_cards() -> None:
    print(f"\n{SEP}")
    print("演示2：项目亮点卡片（简历用）")
    print(SEP)

    for unit, card in HIGHLIGHT_CARDS.items():
        print(f"\n  {'='*50}")
        print(f"  项目：{card['name']}")
        print(f"  技术栈：{card['stack']}")
        print(f"  一句话：{card['what_built']}")
        print(f"  核心亮点：")
        for f in card["features"]:
            print(f"    - {f}")
        print(f"  数据指标：{card['metrics']}")
        print(f"\n  [简历描述]：")
        print(f"  {card['resume_line']}")

    print("\n[OK] 演示2 完成")


# ================================================================
# 4. 技术栈汇总（面试自我介绍用）
# ================================================================

SKILL_MATRIX = {
    "LLM & Prompt": {
        "skills": ["OpenAI API", "流式输出", "Function Calling", "Prompt Engineering（CoT/少样本/角色）"],
        "proficiency": "熟练",
        "since_unit": "Unit 1-2",
    },
    "Python 后端": {
        "skills": ["asyncio / gather / Task", "aiohttp", "TypedDict / Annotated", "pathlib / dotenv"],
        "proficiency": "熟练",
        "since_unit": "Unit 3",
    },
    "LangChain": {
        "skills": ["LCEL 管道", "ChatPromptTemplate", "OutputParser", "RunnableWithMessageHistory", "RunnableParallel"],
        "proficiency": "熟练",
        "since_unit": "Unit 10",
    },
    "LangGraph": {
        "skills": ["StateGraph", "条件路由", "create_react_agent", "MemorySaver", "流式输出"],
        "proficiency": "熟练",
        "since_unit": "Unit 11",
    },
    "RAG 系统": {
        "skills": ["手写分块（chunk_text）", "LocalEmbeddings 词频向量化", "余弦相似度检索", "来源追溯", "评估框架"],
        "proficiency": "熟练",
        "since_unit": "Unit 12-14",
    },
    "向量数据库": {
        "skills": ["FAISS（Flat/HNSW）", "ChromaDB（持久化/CRUD/元数据过滤）", "langchain-chroma"],
        "proficiency": "熟练",
        "since_unit": "Unit 13",
    },
}


def demo_skill_matrix() -> None:
    print(f"\n{SEP}")
    print("演示3：技术栈矩阵（面试自我介绍）")
    print(SEP)
    print()

    for domain, info in SKILL_MATRIX.items():
        print(f"  [{domain}] ({info['proficiency']}，{info['since_unit']}开始)")
        for s in info["skills"]:
            print(f"    + {s}")
        print()

    # 生成一段自我介绍
    intro = dedent("""
    [技术自我介绍模板]

    我在过去几个月系统学习了 AI Agent 开发的完整技术栈。
    
    基础层面：熟悉 OpenAI API 的调用方式，掌握 Function Calling 协议和 Prompt
    工程（思维链/少样本/角色设定），Python asyncio 异步编程可以处理并发 API 调用。
    
    框架层面：熟练使用 LangChain LCEL 构建 RAG 链，用 LangGraph StateGraph 构建
    有状态的 Agent 工作流，理解 ReAct 模式和条件路由的设计原理。
    
    数据层面：实践了 ChromaDB 和 FAISS 两种向量数据库，了解 Flat/HNSW 索引的
    原理和选型，能实现持久化知识库和元数据过滤检索。同时理解 LocalEmbeddings 
    词频向量化的实现原理，掌握嵌入层的可替换设计模式。
    
    项目层面：构建了两个端到端项目——
    1. 星智 CLI 助手：OpenAI Function Calling + asyncio 并发架构
    2. 星智 Agent v3：LangGraph StateGraph + 关键词路由 + LocalEmbeddings RAG + 评估框架
    """).strip()

    print(f"\n  {intro}")
    print("\n[OK] 演示3 完成")


# ================================================================
# 5. GitHub README 模板生成
# ================================================================

def demo_readme_generator() -> None:
    print(f"\n{SEP}")
    print("演示4：GitHub README 模板生成")
    print(SEP)

    readme = dedent("""
    # 星智 Agent v3 — RAG 增强 AI 助手

    > 基于 LangGraph StateGraph + LocalEmbeddings + 关键词路由构建的 RAG Agent，支持技术 / 职场问题分类检索和批量评估。

    ## 功能演示

    ```
    Q: LangGraph 的 StateGraph 和 create_react_agent 有什么区别？
    [路由: tech] [检索相关片段...]
    A: StateGraph 提供完全控制，适合自定义节点和条件路由；
       create_react_agent 是便捷封装，适合标准 ReAct 场景...

    Q: 如何量化简历项目的技术深度？  ← 职场类问题
    [路由: career] [检索职场知识库...]
    A: 用三类指标：规模（N文档/N工具）、评估（准确率X%）、对比（优于基线Y%）...
    ```

    ## 技术架构

    ```
    用户输入
      ↓
    LangGraph StateGraph
      ├── route_node      → route_query() 关键词路由（tech / career / general）
      ├── retrieve_node   → LocalEmbeddings 词频检索（chunk_text + 余弦相似度）
      └── answer_node     → 基于检索片段生成回答 / 直接回答
    eval_runner.py — 批量评估 RAG 准确率
    ```

    ## 技术栈

    | 层次 | 技术 |
    |------|------|
    | Agent 框架 | LangGraph 0.2（StateGraph，手写节点） |
    | LLM 调用 | LangChain 0.3 + OpenAI 兼容接口 |
    | 嵌入 / 检索 | LocalEmbeddings（Counter 词频 + 余弦相似度，零 API 依赖） |
    | 文档分块 | 手写 chunk_text()（chunk_size=180，overlap=30） |
    | 评估框架 | eval_runner.py 批量评估脚本 |

    ## 快速开始

    ```bash
    # 1. 安装依赖
    pip install -r requirements.txt

    # 2. 配置 API Key
    cp .env.example .env
    # 编辑 .env 填入你的 API Key

    # 3. 运行路由与检索演示（离线，无需 API）
    python projects/phase2-agent-core/unit14-rag-agent/rag_agent_graph.py

    # 4. 运行完整 LangGraph RAG 演示
    python projects/phase2-agent-core/unit14-rag-agent/langgraph_rag_runtime.py

    # 5. 运行批量评估
    python projects/phase2-agent-core/unit14-rag-agent/eval_runner.py
    ```

    ## 项目结构

    ```
    unit14-rag-agent/
    ├── rag_agent_graph.py       # 路由逻辑、节点定义、图构建演示
    ├── langgraph_rag_runtime.py # LangGraph 完整运行时，StateGraph 工作流
    └── eval_runner.py           # 批量评估框架
    ```
    """).strip()

    print("\n  [生成的 GitHub README（unit14-rag-agent）]")
    print()
    # 缩进打印
    for line in readme.split("\n"):
        print(f"  {line}")

    # 同时写到文件
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    readme_path = OUTPUT_DIR / "unit14_readme_template.md"
    readme_path.write_text(readme, encoding="utf-8")
    print(f"\n  [已保存到] {readme_path}")
    print("\n[OK] 演示4 完成")


# ================================================================
# 6. 完整作品集报告写入 Markdown
# ================================================================

def demo_export_report() -> None:
    print(f"\n{SEP}")
    print("演示5：导出完整作品集报告 Markdown")
    print(SEP)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUTPUT_DIR / "portfolio_report.md"

    lines = [
        "# AI 工程师学习作品集",
        "",
        "> 从零开始系统学习 AI Agent 开发，历时约 4 个月完成 Phase 1 + Phase 2，共 14 个单元 37 个代码文件。",
        "",
        "## 核心项目",
        "",
    ]

    for unit, card in HIGHLIGHT_CARDS.items():
        meta = PROJECT_META[unit]
        stats = scan_project(unit)
        lines += [
            f"### {card['name']}",
            f"",
            f"**技术栈**：{card['stack']}",
            f"",
            f"**项目描述**：{card['what_built']}",
            f"",
            "**核心亮点**：",
        ]
        for f in card["features"]:
            lines.append(f"- {f}")
        lines += [
            f"",
            f"**数据指标**：{card['metrics']}",
            f"",
            f"**简历描述（直接可用）**：",
            f"> {card['resume_line']}",
            f"",
        ]

    lines += [
        "## 完整技术栈",
        "",
    ]
    for domain, info in SKILL_MATRIX.items():
        lines.append(f"**{domain}**（{info['proficiency']}）：" + "、".join(info["skills"]))
        lines.append("")

    lines += [
        "## 所有项目一览",
        "",
        "| 阶段 | 单元 | 内容 | 技术 |",
        "| ---- | ---- | ---- | ---- |",
    ]
    for unit, meta in PROJECT_META.items():
        stats = scan_project(unit)
        tech = " / ".join(meta["tech"][:3])
        mark = " ⭐" if meta.get("highlight") else ""
        lines.append(f"| Phase {meta['phase']} | {meta['title']}{mark} | {meta['desc'][:40]}... | {tech} |")

    lines += [
        "",
        "---",
        "",
        "*由 `portfolio_builder.py` 自动生成*",
    ]

    out_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"\n  [已写入] {out_path}")
    print(f"  总行数：{len(lines)} 行")
    print("\n[OK] 演示5 完成")


# ================================================================
# 主程序
# ================================================================

if __name__ == "__main__":
    print(SEP)
    print("  Phase 3 / Unit 11 — 作品集打磨")
    print("  扫描项目 | 生成亮点卡片 | 技术矩阵 | README 模板 | 报告导出")
    print(SEP)

    demo_portfolio_overview()
    demo_highlight_cards()
    demo_skill_matrix()
    demo_readme_generator()
    demo_export_report()

    print(f"\n{SEP}")
    print("  [DONE] 作品集打磨完成！")
    print(f"  生成文件位于 projects/phase3-landing/unit15-portfolio/data/")
    print(SEP)
