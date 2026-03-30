# Smart Doc Agent

> **AI 驱动的文档问答** — 上传 PDF/TXT/Markdown，提问，获得带引用来源的精准回答。

来自 **my-first-agent** 学习课程的全栈毕业项目，展示以下技术：

- **LangGraph** 智能 RAG 工作流（检索 → 评分 → 生成）
- **ChromaDB** 向量数据库，用于语义搜索
- **FastAPI** 异步 REST API，含速率限制和结构化日志
- **Next.js 15** + TypeScript 前端
- 生产级安全、测试与 Docker 部署

---

## 快速开始

### 后端（Python）

```bash
# 1. 复制并填写环境变量
cp .env.example .env

# 2. 安装依赖（使用仓库共享 .venv）
pip install -r apps/api/requirements.txt

# 3. 启动 API 服务器
cd apps/api
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

API 文档地址：http://localhost:8000/docs

### 前端（Node.js）

```bash
cd apps/web
npm install
npm run dev
```

前端地址：http://localhost:3000

### Docker Compose（同时启动两个服务）

```bash
cp .env.example .env        # 填写 DASHSCOPE_API_KEY
docker compose up --build
```

---

## 架构

```
用户
 │
 ▼
Next.js 15 (apps/web)
 │  REST / SSE
 ▼
FastAPI (apps/api)       ← 速率限制、认证、结构化日志
 │
 ├── LangGraph 工作流
 │    START → retrieve → grade_documents → generate → END
 │
 ├── ChromaDB               ← 向量数据库（持久化）
 ├── SQLite + SQLAlchemy    ← 文档与对话元数据
 └── DashScope / Local      ← 嵌入模型提供者（可切换）
```

完整系统图见 [docs/architecture.md](docs/architecture.md)。

---

## 项目结构

```
smart-doc-agent/
├── apps/
│   ├── api/              ← FastAPI 后端
│   │   ├── core/         ← 配置、日志、异常、安全
│   │   ├── db/           ← SQLAlchemy 模型 + 仓储层
│   │   ├── rag/          ← 解析器、分块、嵌入、向量库、检索器
│   │   ├── agent/        ← LangGraph 工作流 + 提示词
│   │   ├── models/       ← Pydantic 请求/响应 Schema
│   │   ├── services/     ← 文档、对话、RAG 服务
│   │   ├── api/v1/       ← FastAPI 路由模块
│   │   ├── tests/        ← pytest 测试套件（36 个测试，全部通过）
│   │   └── main.py       ← 应用入口
│   └── web/              ← Next.js 15 前端
│       └── src/
│           ├── app/      ← Next.js App Router 页面
│           ├── components/
│           ├── hooks/
│           └── lib/
├── docs/
│   ├── architecture.md
│   ├── api.md
│   ├── security.md
│   ├── deployment.md
│   └── testing.md
├── storage/              ← 自动创建：uploads/、indexes/、app.db
├── docker-compose.yml
├── Makefile
├── .env.example
└── .gitignore
```

---

## 环境变量

| 变量名               | 默认值                  | 说明                                  |
| -------------------- | ----------------------- | ------------------------------------- |
| `DASHSCOPE_API_KEY`  | —                       | DashScope LLM 与嵌入所需              |
| `EMBEDDING_PROVIDER` | `dashscope`             | `dashscope` 或 `local`（离线 TF-IDF） |
| `DEFAULT_MODEL`      | `qwen-plus`             | 对话补全模型                          |
| `LOG_FORMAT`         | `pretty`                | `pretty`（开发）或 `json`（生产）     |
| `CORS_ORIGINS`       | `http://localhost:3000` | 逗号分隔的允许来源列表                |

完整列表见 [.env.example](.env.example)

---

## 测试

```bash
# 全部测试（共 36 个）
cd apps/api && python -m pytest tests/ -v

# 仅单元测试（分块器、解析器、安全）
python -m pytest tests/unit/ -v

# API 集成测试（文档、对话、健康检查）
python -m pytest tests/api/ -v
```

---

## 文档

| 文档                                    | 用途                                   |
| --------------------------------------- | -------------------------------------- |
| [architecture.md](docs/architecture.md) | 系统设计、数据流、技术栈               |
| [api.md](docs/api.md)                   | 所有接口规格、请求/响应结构            |
| [security.md](docs/security.md)         | 威胁模型、文件校验、提示注入防御       |
| [deployment.md](docs/deployment.md)     | Docker Compose、环境变量、生产检查清单 |
| [testing.md](docs/testing.md)           | 测试策略、覆盖率要求、测试夹具指南     |
