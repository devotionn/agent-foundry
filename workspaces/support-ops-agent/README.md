# Support Ops Agent

> Internal support operations workbench — NOT a chatbot.  
> Ticket-centric, operator-facing, HITL-first.

## 项目概述

Support Ops Agent 是一个内部支持工单处理工作台。核心价值：

- **自动分类**：工单进入后自动分类、优先级评分、风险识别
- **知识库检索**：从 KB 检索相关段落，生成草稿回复
- **Human-in-the-loop**：低置信度/高风险工单必须经人工审批
- **审计追踪**：所有操作全链路可查，audit log 不可篡改

## 目录结构

```
support-ops-agent/
├── apps/
│   ├── api/          # FastAPI 后端（Python 3.11）
│   ├── web/          # Next.js 15 前端 Operator Console
│   └── worker/       # 独立后台 worker 进程（可选）
│
├── packages/
│   ├── agent/        # LangGraph pipeline（19 节点）
│   ├── retrieval/    # ChromaDB 向量检索封装
│   ├── domain/       # 共享领域枚举 + 常量
│   └── shared/       # 工具函数（logging, security）
│
├── docs/             # 设计文档（PRD / 架构 / API / Agent / 安全 / Eval）
├── infra/            # Docker Compose / Makefile
└── tests/            # 分层测试（unit / integration / e2e）
```

## 快速开始

### 方式一：Docker Compose（推荐）

```bash
# 1. 复制环境变量并填入 API Key
cp .env.example .env
# 编辑 .env，填入 DASHSCOPE_API_KEY

# 2. 一键启动（Postgres + API + Worker + Web）
docker compose up --build
# API 容器在启动时自动执行 alembic upgrade head
# Worker 在 API 健康后开始轮询任务队列

# API:  http://localhost:8000
# Web:  http://localhost:3000
# Docs: http://localhost:8000/docs  (DEBUG=true 时可用)
```

### 方式二：本地开发（SQLite）

```bash
# 1. 复制环境变量
cp .env.example .env

# 2. 安装 Python 依赖（需要 Python 3.11+）
cd apps/api
pip install -r requirements.txt

# 3. 启动 API（开发模式下 CREATE_DB_ON_STARTUP=true，自动建表）
uvicorn main:app --reload --port 8000

# 4. 启动 Worker（另开终端）
cd apps/worker
python worker.py

# 5. 启动前端（另开终端）
cd apps/web
npm install
npm run dev
```

### 方式三：本地开发 + Alembic（迁移工作流）

```bash
# 进入 API 目录
cd apps/api

# 仅首次：为已有数据库打标（跳过 create_all 创建的表）
python -m alembic stamp head

# 日常：应用所有待执行迁移
python -m alembic upgrade head

# 生成新迁移（修改 ORM 模型后）
python -m alembic revision --autogenerate -m "describe change"
```

### 运行测试

```bash
cd apps/api
# 全套测试（172 tests，全离线）
python -m pytest tests/ -q

# 仅集成测试（包含 worker/eval 集成）
python -m pytest tests/integration/ -v

# 仅 API 合约测试
python -m pytest tests/api/ -v
```

## 关键设计文档

| 文档         | 路径                                      |
| ------------ | ----------------------------------------- |
| 产品需求     | docs/product/prd.md                       |
| UI/UX 规范   | docs/product/ui-spec.md                   |
| 后端架构     | docs/architecture/backend.md              |
| 数据模型     | docs/architecture/data-model.md           |
| API 契约     | docs/api/api-contract.md                  |
| Agent 工作流 | docs/agent/workflow.md                    |
| State 契约   | docs/agent/state-contract.md              |
| 检索 & HITL  | docs/agent/retrieval-and-hitl.md          |
| Eval 方案    | docs/quality/eval-plan.md                 |
| 可观测性     | docs/quality/observability.md             |
| 安全 & 权限  | docs/security/security-and-permissions.md |

## 技术栈

| 层              | 技术                                                   |
| --------------- | ------------------------------------------------------ |
| API             | Python 3.11, FastAPI 0.115, SQLAlchemy 2.0 async       |
| 数据库          | PostgreSQL 16 (生产) / SQLite (dev/test)               |
| 迁移            | Alembic 1.13（支持 async engine）                      |
| 任务队列        | DB-backed job queue（`jobs` 表 + worker lease + 心跳） |
| Agent           | LangGraph 0.2                                          |
| 向量库          | ChromaDB 0.5                                           |
| LLM / Embedding | DashScope (qwen-plus, text-embedding-v1)               |
| 前端            | Next.js 15, TypeScript, Tailwind CSS                   |

## Phase 计划

| Phase   | 内容                                            | 状态 |
| ------- | ----------------------------------------------- | ---- |
| Phase 1 | Scaffold — 目录、配置、health endpoint、DB 连接 | ✅   |
| Phase 2 | 工单 CRUD + Agent pipeline 基础节点             | ✅   |
| Phase 3 | HITL 审批流 + KB 管理                           | ✅   |
| Phase 4 | Eval + 可观测性 + 安全加固 + Docker             | ✅   |
| Phase 5 | 生产执行层 — 持久任务队列 + Postgres + Alembic  | ✅   |

## Phase 5 新增功能

| 功能                         | 说明                                                                                       |
| ---------------------------- | ------------------------------------------------------------------------------------------ |
| **持久任务队列 (`jobs` 表)** | AGENT_RUN / INGEST 任务持久化到 DB；API 重启后任务不丢失                                   |
| **Worker 进程**              | `apps/worker/worker.py` — 独立进程、轮询任务、lease 续约、失败重试、自动心跳               |
| **Lease + Heartbeat**        | 每个任务有过期时间；Worker 每 30s 延长 lease；Worker 挂掉后任务被其他 Worker 重新领取      |
| **Retry + 死信**             | 最多重试 3 次；超过后状态变 DEAD，保留在 DB 供排查                                         |
| **PostgreSQL 正式路径**      | `docker compose up` 启动 Postgres 16；API / Worker 均连接 Postgres；SQLite 仍用于 dev/test |
| **Alembic 迁移**             | `alembic/versions/` 包含两个迁移：初始 schema（0001）、jobs 表（0002）                     |
| **生产 entrypoint**          | API 容器启动时自动执行 `alembic upgrade head`，无需手动建表                                |
| **CREATE_DB_ON_STARTUP**     | 默认 true（SQLite dev 免迁移）；Postgres 生产路径设为 false，交由 Alembic 管理             |

## Phase 4 新增功能

| 功能                    | 说明                                                                      |
| ----------------------- | ------------------------------------------------------------------------- |
| **EvalResult 模型**     | 每次 pipeline 运行自动记录 eval 指标（分类置信度、检索质量、HITL 触发等） |
| **EvalRunner**          | 离线 eval 框架，读取 JSONL cases，支持 10 种 assertion 类型               |
| **GET /eval/summary**   | 聚合 eval 指标，供 manager/admin 查看（按日期范围过滤）                   |
| **GET /admin/settings** | 实时查看 + PATCH 修改运行时配置（admin only）                             |
| **GET /audit**          | 带过滤器的 audit log 查询（manager/admin only）                           |
| **输入净化**            | `sanitize.py` — 截断超长输入、去除 null bytes、检测 6 类注入模式          |
| **角色权限收紧**        | manager 不得提交 review；全局异常处理器防止 stack trace 泄漏              |
| **Eval & Audit 前端**   | Console 新增 Eval Dashboard 和 Audit Log 页面                             |
| **Docker Compose**      | `docker compose up` 一键启动 api + web                                    |
