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