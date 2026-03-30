# 架构说明 — Smart Doc Agent

## 系统概述

Smart Doc Agent 是一个生产级智能文档问答系统。用户上传文档（PDF、TXT、Markdown），用自然语言提问，系统检索相关段落并生成带来源引用的答案。

## 高层架构

```
┌─────────────────────────────────────────────────────────────┐
│                        浏览器                                │
│   Next.js 15  ·  React 19  ·  Tailwind  ·  shadcn/ui        │
└─────────────────────────┬───────────────────────────────────┘
                          │  HTTP / Server-Sent Events
┌─────────────────────────▼───────────────────────────────────┐
│                    FastAPI  (apps/api)                        │
│                                                              │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────┐   │
│  │  /documents  │  │   /chat      │  │   /health        │   │
│  └──────┬───────┘  └──────┬───────┘  └──────────────────┘   │
│         │                 │                                   │
│  ┌──────▼───────┐  ┌──────▼────────────────────────────┐    │
│  │  文档服务     │  │      RAG 服务                      │    │
│  │  （摄取）     │  │   （LangGraph 工作流）             │    │
│  └──────┬───────┘  └──────┬────────────────────────────┘    │
│         │                 │                                   │
│  ┌──────▼─────────────────▼──────────────────────────────┐  │
│  │                   RAG 流水线                            │  │
│  │  解析 → 分块 → 嵌入 → 索引      检索 → 评分            │  │
│  └────────────────────┬──────────────────────────────────┘  │
│                        │                                      │
│  ┌─────────────────────▼──────────────────────────────────┐ │
│  │  ChromaDB（向量）   SQLite（元数据 / 对话历史）          │ │
│  └────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────┘
```

## 组件职责

### 前端（`apps/web/`）

- 支持拖放的文档上传
- 文档/知识库管理列表
- 带引用卡片的流式对话界面
- 响应式布局，包含加载/空状态/错误状态

### 后端 API（`apps/api/`）

- FastAPI 应用，带版本路由（`/api/v1/`）
- 请求校验、统一错误响应、速率限制
- 结构化日志，包含 request-id 和 trace-id

### 文档服务

- 接收文件上传，校验类型/大小
- 解析内容（PDF 使用 pypdf，TXT/MD 使用文本读取器）
- 触发摄取流水线（分块 → 嵌入 → 索引）
- 将元数据持久化到 SQLite

### RAG 服务 / LangGraph 工作流

工作流是一个 LangGraph `StateGraph`，包含以下节点：

```
START → retrieve → grade_documents → generate → END
             ↑_______________|  (若未找到文档 → 跳至兜底回答)
```

- **retrieve**：从 ChromaDB 检索 top-k，附加元数据
- **grade_documents**：过滤相关性分数低于阈值的结果
- **generate**：使用检索到的上下文 + 引用模板调用 LLM
- **State**：`AgentState`（query、session_id、documents、answer、citations、is_grounded）

### ChromaDB（向量数据库）

- 每个知识库对应一个持久化集合
- 元数据：`doc_id`、`chunk_index`、`filename`、`source_type`、`char_offset`
- 嵌入：DashScope `text-embedding-v1`（1536 维）；LocalEmbeddings 作为离线备选

### SQLite（元数据存储）

- 表：`documents`、`chat_sessions`、`chat_messages`
- 通过 SQLAlchemy + aiosqlite 异步访问
- 生产迁移路径：PostgreSQL 直接替换（同一套 SQLAlchemy ORM）

## 数据流 — 摄取

```
上传文件
    → 校验（类型、大小、魔数字节）
    → 解析原始文本
    → 分块（滑动窗口，约 512 token / 128 重叠）
    → 嵌入（批量，DashScope 或本地备用）
    → 写入 ChromaDB
    → 在 SQLite 中插入元数据行
    → 返回 doc_id
```

## 数据流 — 查询

```
POST /chat/{session_id}/messages  { "query": "..." }
    → 加载会话上下文（最近 6 轮）
    → LangGraph workflow.invoke(AgentState)
        → retrieve：从 ChromaDB 取 top-5
        → grade：过滤分数 < 0.3 的结果
        → generate：携带 [CONTEXT] + [QUERY] + 引用模板调用 LLM
    → 以 SSE 方式流式返回响应
    → 将消息与引用持久化至 SQLite
```

## 嵌入策略

| 模式      | 提供者          | 模型              | 维度 | 使用场景     |
| --------- | --------------- | ----------------- | ---- | ------------ |
| 生产环境  | DashScope       | text-embedding-v1 | 1536 | 真实部署     |
| 离线/测试 | LocalEmbeddings | TF-IDF 余弦       | 可变 | 无需 API Key |

通过 `.env` 中的 `EMBEDDING_PROVIDER=dashscope|local` 切换。

## 可扩展性说明（生产升级路径）

| 组件       | 当前方案       | 生产升级方案             |
| ---------- | -------------- | ------------------------ |
| 向量数据库 | ChromaDB 本地  | PostgreSQL 中的 pgvector |
| 元数据库   | SQLite         | PostgreSQL               |
| 文件存储   | 本地磁盘       | 对象存储（S3/OSS）       |
| API 服务器 | 单进程 uvicorn | gunicorn + 多 Worker     |
| 嵌入       | DashScope      | OpenAI / 自托管          |

## 技术栈概览

| 层次       | 技术                                                      |
| ---------- | --------------------------------------------------------- |
| 前端       | Next.js 15, React 19, TypeScript, Tailwind CSS, shadcn/ui |
| 后端       | FastAPI, Python 3.12, Pydantic v2                         |
| 工作流     | LangGraph StateGraph                                      |
| LLM 集成   | LangChain（仅模型 / 检索器适配器）                        |
| 向量数据库 | ChromaDB（持久化）                                        |
| 元数据库   | SQLite（开发）/ PostgreSQL（生产）                        |
| ORM        | SQLAlchemy 2.0 async                                      |
| 嵌入       | DashScope text-embedding-v1 / LocalEmbeddings 备用        |
| 日志       | structlog（生产 JSON，开发 pretty）                       |
| 测试       | pytest, pytest-asyncio, httpx                             |
| 部署       | Docker Compose                                            |
