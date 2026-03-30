# 测试说明 — Smart Doc Agent

## 概述

测试文件位于工作区的 `tests/` 目录下，与仓库根目录的 `tests/` 是独立的（根目录仅测试课程阶段代码）。

```
tests/
├── conftest.py          ← 共享测试夹具（测试 App、数据库、Mock 嵌入）
├── api/
│   ├── test_documents.py  ← 上传、列表、删除接口
│   ├── test_chat.py       ← 会话创建、发送消息、引用
│   └── test_health.py     ← 健康检查
├── unit/
│   ├── test_chunker.py    ← 分块逻辑
│   ├── test_parser.py     ← 文档解析
│   └── test_embeddings.py ← 嵌入接口 + 本地备用
└── integration/
    └── test_rag_pipeline.py  ← 端到端：摄取 → 检索 → 生成
```

---

## 运行测试

### 全部测试（离线，无需 API Key）

```bash
cd workspaces/smart-doc-agent
# 使用仓库 venv 或安装依赖
pytest tests/ -v
```

### 指定测试文件

```bash
pytest tests/api/test_documents.py -v
pytest tests/unit/test_chunker.py -v
```

### 带覆盖率报告

```bash
pytest tests/ --cov=apps/api --cov-report=term-missing
```

### 仅集成测试（需要 DASHSCOPE_API_KEY）

```bash
INTEGRATION=1 pytest tests/integration/ -v
```

---

## 测试夹具

### `conftest.py` 提供

```python
@pytest.fixture
def client() -> TestClient
    # FastAPI 同步 HTTPX 测试客户端

@pytest.fixture
async def async_client() -> AsyncGenerator[AsyncClient]
    # 用于异步接口测试的 HTTPX 异步客户端

@pytest.fixture
def sample_pdf_bytes() -> bytes
    # 用于上传测试的最小有效 PDF 二进制

@pytest.fixture
def sample_text_content() -> str
    # 用于分块/嵌入测试的约 2000 字文本

@pytest.fixture
def mock_embeddings()
    # LocalEmbeddings（无需 API Key）
```

### 测试隔离

- 每个测试获得一个全新的内存 SQLite 数据库（非开发库）
- 每个测试获得一个全新的临时 ChromaDB 集合
- LLM 调用默认使用 Mock；仅集成测试调用真实 API

---

## 测试覆盖率要求

| 区域                           | 最低覆盖率 | 备注                       |
| ------------------------------ | ---------- | -------------------------- |
| RAG 流水线（分块、嵌入、检索） | 80%        | 核心业务逻辑               |
| API 接口                       | 70%        | 正常路径 + 关键错误路径    |
| LangGraph 工作流               | 60%        | Mock LLM，真实图执行       |
| 前端组件                       | 关键交互   | 使用 React Testing Library |

---

## 各测试套件覆盖范围

### `test_documents.py`

- 上传 PDF → 201，返回 doc_id
- 上传超大文件 → 413
- 上传错误类型（.exe）→ 422
- 列出文档 → 分页结果
- 删除文档 → 204，从数据库和向量库中移除
- 获取不存在的文档 → 404

### `test_chat.py`

- 创建会话 → 201，返回 session_id
- 发送消息 → 200，返回答案及引用
- 知识库中无文档时发送消息 → 优雅返回错误答案
- 会话上下文在多轮消息间保留记忆
- 删除会话 → 204

### `test_chunker.py`

- 空文本 → 返回空列表
- 短文本（小于 chunk_size）→ 返回单个分块
- 长文本 → 分块数量正确，带有重叠
- 支持中文文本

### `test_parser.py`

- 解析有效 PDF → 非空文本
- 解析文本文件 → 内容保留
- 解析 Markdown 文件 → 内容去除标记语法
- 损坏的 PDF → 抛出 `ParseError`

### `test_rag_pipeline.py`（集成）

- 摄取示例文档 → 已嵌入且可检索
- 与文档相关的查询 → top-k 结果数 > 0
- 与文档无关的查询 → 分数低于阈值
- 完整链路：摄取 → 查询 → 带引用的落地答案

---

## Mock 策略

| 组件             | 单元测试               | 集成测试            |
| ---------------- | ---------------------- | ------------------- |
| LLM（qwen-plus） | `unittest.mock.patch`  | 真实 API 调用       |
| 嵌入             | `LocalEmbeddings` 备用 | 真实 DashScope 调用 |
| 数据库           | 内存 SQLite            | 临时文件 SQLite     |
| ChromaDB         | 临时临时客户端         | 临时持久化路径      |

---

## 前端测试

前端测试使用 **Vitest** + **React Testing Library**。

```bash
cd apps/web
npm test          # 执行一次
npm run test:watch  # 监听模式
```

### 覆盖内容

- `DocumentUploader`：渲染、拖拽事件、显示进度
- `ChatWindow`：渲染消息、处理空状态
- `MessageBubble`：渲染用户/助手/错误状态
- `CitationCard`：渲染摘录和来源链接
- `useChat` 钩子：乐观更新、错误回滚
- API 客户端：请求结构、错误解析
