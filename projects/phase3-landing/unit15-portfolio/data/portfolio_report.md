# AI 工程师学习作品集

> 从零开始系统学习 AI Agent 开发，历时约 4 个月完成 Phase 1 + Phase 2，共 14 个单元 37 个代码文件。

## 核心项目

### 星智 CLI 智能助手（Phase 1 综合项目）

**技术栈**：Python asyncio + OpenAI Function Calling

**项目描述**：一个支持多工具调用的 CLI 对话助手

**核心亮点**：
- 4 类工具（天气查询 / 数学计算 / 笔记管理 / 时间获取）
- 基于 Function Calling 协议，LLM 自主决策调用哪个工具
- 异步并发架构，同时调用多个工具时响应无阻塞
- 多轮对话记忆，上下文连贯

**数据指标**：5 个核心文件，约 400 行代码，工具扩展零 if-else

**简历描述（直接可用）**：
> 开发 CLI 智能助手，基于 OpenAI Function Calling 实现 4 类工具自动路由，asyncio 并发架构，工具调用零硬编码

### 星智 Agent v3 — RAG 增强版（Phase 2 综合项目）

**技术栈**：LangGraph StateGraph + LocalEmbeddings + 关键词路由

**项目描述**：一个有知识库检索、路由决策、可批量评估的 RAG Agent

**核心亮点**：
- LangGraph StateGraph 实现路由 → 检索 → 生成完整有状态工作流
- LocalEmbeddings 词频向量化：Counter + 余弦相似度，零外部 API 依赖
- route_query() 关键词路由：自动区分技术 / 职场 / 通用三类问题
- 内置评估框架（eval_runner.py）：可批量测试 RAG 回答准确率

**数据指标**：3 个核心文件，约 400 行代码，端到端 RAG Pipeline，支持离线评估

**简历描述（直接可用）**：
> 构建 Agentic RAG 系统：LangGraph 有状态工作流 + 关键词路由 + LocalEmbeddings 本地词频检索，集成评估框架进行系统性准确率测试

## 完整技术栈

**LLM & Prompt**（熟练）：OpenAI API、流式输出、Function Calling、Prompt Engineering（CoT/少样本/角色）

**Python 后端**（熟练）：asyncio / gather / Task、aiohttp、TypedDict / Annotated、pathlib / dotenv

**LangChain**（熟练）：LCEL 管道、ChatPromptTemplate、OutputParser、RunnableWithMessageHistory、RunnableParallel

**LangGraph**（熟练）：StateGraph、条件路由、create_react_agent、MemorySaver、流式输出

**RAG 系统**（熟练）：手写分块（chunk_text）、LocalEmbeddings 词频向量化、余弦相似度检索、来源追溯、评估框架

**向量数据库**（熟练）：FAISS（Flat/HNSW）、ChromaDB（持久化/CRUD/元数据过滤）、langchain-chroma

## 所有项目一览

| 阶段 | 单元 | 内容 | 技术 |
| ---- | ---- | ---- | ---- |
| Phase 1 | LLM API 基础 | 用 OpenAI SDK 调用大模型：同步/流式输出、多轮对话、Token 计算... | openai / python |
| Phase 1 | Prompt 工程 | 系统化 Prompt 技巧：角色设定、思维链、少样本、结构化输出... | openai / python |
| Phase 1 | Python 异步编程 | asyncio 深度实战：事件循环、gather、Semaphore、并发 AP... | asyncio / aiohttp / python |
| Phase 1 | Function Calling | 工具调用协议：@tool 装饰器、并行工具调用、Agent 循环实现... | openai / function-calling / python |
| Phase 1 | 星智 CLI 助手 v1 ⭐ | Phase 1 综合项目：CLI 交互助手，支持天气/计算/笔记/时间 4 类工... | openai / function-calling / asyncio |
| Phase 2 | LangChain LCEL 基础 | LCEL 管道迁移：ChatPromptTemplate、OutputParse... | langchain / lcel / python |
| Phase 2 | LangGraph Agent | 有状态工作流：StateGraph 条件路由、create_react_agen... | langgraph / langchain / python |
| Phase 2 | RAG 知识库问答 | 检索增强生成：手写分块（chunk_text）、LocalEmbeddings ... | python / rag / local-embeddings |
| Phase 2 | 向量数据库 | 持久化向量检索：ChromaDB CRUD、FAISS 索引（Flat/HNSW... | chromadb / faiss / python |
| Phase 2 | 星智 Agent v3（RAG 增强版） ⭐ | Phase 2 综合项目：LangGraph 状态图 + 关键词路由 + Loc... | langgraph / python / rag |

---

*由 `portfolio_builder.py` 自动生成*