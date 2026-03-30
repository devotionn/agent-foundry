# Support Ops Agent — 后端架构设计

**版本：** 0.1.0  
**日期：** 2026-03-29  
**配套文档：** `data-model.md`、`../api/api-contract.md`

---

## 一、总体结构

```
apps/api/                         ← FastAPI 应用根
├── main.py                       ← app 创建、lifespan、middleware
├── config.py                     ← Pydantic Settings，读取 .env
├── deps.py                       ← FastAPI Depends 工厂（db、auth、pagination）
│
├── routers/                      ← HTTP 层（仅路由分发，不含业务逻辑）
│   ├── tickets.py
│   ├── messages.py
│   ├── reviews.py
│   ├── assignments.py
│   ├── drafts.py
│   ├── agent_runs.py
│   ├── knowledge.py
│   ├── eval.py
│   ├── traces.py
│   └── admin.py
│
├── services/                     ← 业务逻辑层（唯一允许含判断/分支的层）
│   ├── ticket_service.py
│   ├── review_service.py
│   ├── draft_service.py
│   ├── assignment_service.py
│   ├── knowledge_service.py
│   ├── eval_service.py
│   └── agent_run_service.py
│
├── repositories/                 ← 数据访问层（仅 SQL，不含业务规则）
│   ├── ticket_repo.py
│   ├── message_repo.py
│   ├── draft_repo.py
│   ├── audit_repo.py
│   ├── agent_run_repo.py
│   ├── knowledge_repo.py
│   └── eval_repo.py
│
├── workers/                      ← 后台任务（非 HTTP 路径上的异步工作）
│   ├── agent_worker.py           ← 接收 ticket_id，驱动 agent pipeline
│   └── reindex_worker.py         ← 触发 KB 全量重建
│
├── audit/                        ← 审计模块（跨所有 service 调用）
│   ├── logger.py                 ← log_event() 函数，写 audit_events 表
│   └── middleware.py             ← 请求级别 trace_id 注入
│
├── retrieval/                    ← 向量检索封装（不暴露 ChromaDB 细节到 service 层）
│   ├── client.py                 ← ChromaDB 连接管理
│   ├── search.py                 ← search_kb(query, n) → List[Chunk]
│   └── ingest.py                 ← ingest_document(path) → chunk_count
│
├── models/                       ← SQLAlchemy ORM 模型
│   ├── ticket.py
│   ├── message.py
│   ├── draft.py
│   ├── assignment.py
│   ├── review.py
│   ├── agent_run.py
│   ├── agent_step.py
│   ├── audit_event.py
│   ├── knowledge.py
│   └── eval_.py
│
├── schemas/                      ← Pydantic 请求/响应 schema（API 契约层）
│   ├── ticket.py
│   ├── review.py
│   ├── draft.py
│   ├── agent_run.py
│   ├── knowledge.py
│   └── eval_.py
│
├── auth.py                       ← API Key 解析，角色推导，actor label 生成
├── db.py                         ← engine、session factory、Base、init_db()
└── exceptions.py                 ← 统一业务异常类型，映射到 HTTP 状态码

apps/agent/                       ← LangGraph Agent Runtime（独立包，被 api 调用）
├── graph.py                      ← build_graph() → compiled StateGraph
├── state.py                      ← TicketState TypedDict
├── nodes/
│   ├── classify.py
│   ├── retrieve.py
│   ├── draft.py
│   └── hitl_gate.py
└── tools.py                      ← KB 检索工具（调用 retrieval/search.py）

apps/eval/                        ← 离线评测脚本（不是 HTTP 服务）
├── seed_kb.py                    ← 导入 KB 文档到 ChromaDB
└── run_eval.py                   ← 批量回放历史 ticket，输出指标
```

---

## 二、模块边界职责

### 2.1 routers（HTTP 层）

**允许：**

- 解析路径参数、query 参数、请求体
- 调用 Depends 获取 db session、auth actor、pagination
- 调用 service 层的单个函数
- 返回 schema 类型

**禁止（这些逻辑绝对不能出现在 router）：**

- 任何 `if` 判断业务状态
- 直接调用 ORM 模型（`db.get(Ticket, id)` 在 router 里是错误的）
- 直接调用 ChromaDB / LLM
- 在 route 函数体内写 audit log
- 启动 `asyncio.create_task` 或 background task（由 service 层负责）
- 事务管理（不能在 router 里写 `await db.commit()`）

```python
# ✅ 正确
@router.post("/{ticket_id}/reviews/", response_model=ReviewRead, status_code=201)
async def approve_ticket(
    ticket_id: str,
    payload: ApproveRequest,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(get_actor_label),
):
    return await review_service.approve(db, ticket_id, payload, actor)

# ❌ 错误 — 业务逻辑渗透进 router
@router.post("/{ticket_id}/approve")
async def approve_ticket(ticket_id: str, ...):
    ticket = await db.get(Ticket, ticket_id)
    if ticket.status not in ("PENDING_REVIEW", "AUTO_DRAFT"):
        raise HTTPException(400, ...)
    ticket.status = "APPROVED"
    await db.commit()
    await audit_logger.log(...)  # ← 这一切都不应在 router 里
```

---

### 2.2 services（业务逻辑层）

**职责：**

- 实施业务规则（状态机转换合法性校验、权限规则）
- 协调多个 repository 操作，在同一事务内完成
- 决定是否触发后台 worker
- 调用 audit logger
- 抛出业务异常（`TicketNotFound`、`InvalidTransition` 等）

**原则：**

- 每个 public 方法对应一个完整的业务用例
- 同一事务内的多步数据库操作必须在 service 内完成，不拆到调用方
- service 不直接操作 HTTP（不 raise `HTTPException`，抛自定义异常，由 exception handler 转换）

```python
# ticket_service.py 示例结构
class TicketService:
    async def create(db, payload, actor) -> Ticket
    async def list(db, filters, pagination) -> Page[Ticket]
    async def get_or_404(db, ticket_id) -> Ticket
    async def run_agent(db, ticket_id, actor) -> AgentRun  # 触发 worker
    async def assign(db, ticket_id, assignee, actor) -> TicketAssignment
    async def close(db, ticket_id, actor) -> Ticket

# review_service.py
class ReviewService:
    async def approve(db, ticket_id, payload, actor) -> Review
    async def escalate(db, ticket_id, payload, actor) -> Review
    async def reject(db, ticket_id, payload, actor) -> Review
```

---

### 2.3 repositories（数据访问层）

**职责：**

- 封装所有 SQL / ORM 操作
- 不含任何业务规则判断
- 每个方法接收 `db: AsyncSession`，不自己管理事务

**原则：**

- 方法命名语义化：`find_by_id`、`list_by_status`、`count_by_category`
- 不在 repository 里 `commit()` — commit 由 service 统一管理
- 复杂查询（报表、聚合）可绕过 ORM，使用 `text()` 或 `select()`

```python
# ticket_repo.py 示例结构
class TicketRepository:
    async def find_by_id(db, ticket_id) -> Ticket | None
    async def list(db, filters, limit, offset) -> list[Ticket]
    async def count(db, filters) -> int
    async def update_status(db, ticket_id, new_status) -> Ticket
    async def find_by_status(db, status) -> list[Ticket]
```

---

### 2.4 workers（后台任务）

**是什么：**

- 从 HTTP 请求路径上解耦的长时任务
- MVP 使用 `asyncio.create_task()` + 独立 DB session 实现
- 后续可无缝替换为 Celery / ARQ（接口保持不变）

**agent_worker.py — 核心 worker**

```
触发条件：ticket_service.run_agent() 调用后
输入参数：run_id: str, ticket_id: str
执行步骤：
  1. 从 DB 读取 ticket（开新 session）
  2. 更新 ticket.status = CLASSIFYING
  3. 写 audit event: status_change OPEN → CLASSIFYING
  4. 调用 agent.graph.ticket_pipeline.invoke(state)
  5. 每个节点完成后写一条 agent_steps 记录
  6. pipeline 完成后，将结果写入：
     - tickets（category, priority, confidence, status）
     - ticket_drafts（draft content, kb_sources）
     - agent_runs（status=COMPLETED, duration_ms）
     - eval_runs（预填分类结果）
  7. 写 audit event: pipeline_complete
  8. 如有异常：写 agent_runs.status=FAILED，写 audit event: pipeline_error
```

**关键约束：**

- worker 内使用独立的 `AsyncSessionLocal()`，不复用 HTTP 请求的 session
- worker 内的所有 DB 操作必须有 try/except，失败不能静默
- worker 不读取 HTTP request 对象（解耦）

---

### 2.5 audit（审计模块）

**log_event() 签名：**

```python
async def log_event(
    db: AsyncSession,
    ticket_id: str,
    actor: str,            # "agent" | "operator:a3b4xxxx" | "admin:b5c6xxxx"
    action: str,           # 见下方 Action 枚举
    from_status: str | None = None,
    to_status: str | None = None,
    detail: dict | None = None,   # 任意 JSON，会序列化存储
    trace_id: str | None = None,  # 来自请求中间件注入的 X-Trace-ID
) -> AuditEvent
```

**Action 枚举（不可随意扩展，需保持稳定）：**

```
ticket.created         → 工单创建
ticket.status_change   → 状态流转
ticket.assigned        → 分配给操作员
ticket.closed          → 手动关闭
agent.pipeline_started → pipeline 启动
agent.pipeline_complete → pipeline 完成
agent.pipeline_failed  → pipeline 失败
review.approved        → 操作员审批
review.escalated       → 操作员升级
review.rejected        → 操作员拒绝
draft.edited           → 草稿被修改（编辑前和编辑后内容都记录）
knowledge.imported     → KB 文档导入
knowledge.reindexed    → KB 全量重建
eval.run_created       → eval run 生成
```

**middleware.py — trace_id 注入：**

```python
@app.middleware("http")
async def inject_trace_id(request: Request, call_next):
    trace_id = request.headers.get("X-Trace-ID") or str(uuid.uuid4())
    request.state.trace_id = trace_id
    response = await call_next(request)
    response.headers["X-Trace-ID"] = trace_id
    return response
```

trace_id 从 `request.state` 传递给 service，再传给 `log_event()`。

---

### 2.6 retrieval（检索层）

**search.py — 对外接口：**

```python
@dataclass
class Chunk:
    content: str
    source: str          # knowledge_source name
    doc_id: str          # knowledge_documents.id
    chunk_index: int
    similarity: float    # ChromaDB distance → converted to [0,1]

async def search_kb(
    query: str,
    n_results: int = 4,
    filter_source: str | None = None,
) -> list[Chunk]
```

**ingest.py — 文档导入：**

```python
async def ingest_document(
    source_name: str,
    content: str,
    chunk_size: int = 400,
    overlap: int = 50,
) -> int  # 返回写入的 chunk 数量
```

**原则：**

- ChromaDB client 作为模块级单例，懒加载初始化
- service 层只知道 `Chunk` dataclass，不知道 ChromaDB 存在
- ChromaDB collection name 固定为 `kb_docs`，通过 `source` metadata 区分文档

---

### 2.7 agent runtime（apps/agent）

**与 api 的关系：**

- `apps/agent` 是独立的 Python 包，被 `apps/api` 的 `agent_worker.py` import
- agent 内部不 import 任何 `apps/api` 的 service/repo（单向依赖）
- agent 访问 KB 通过 `retrieval.search_kb()` 调用（共享模块）
- agent 的输入从 worker 传入，输出返回给 worker 写库（agent 不直接写 DB）

**状态流：**

```python
# graph.py 输入 / 输出
initial_state = TicketState(
    ticket_id=ticket_id,
    subject=ticket.subject,
    body=ticket.body,
    # 其余字段 None / []
)

final_state = ticket_pipeline.invoke(initial_state)
# final_state 包含：
#   category, priority, confidence
#   kb_chunks: list[dict]
#   draft_reply: str
#   status: "PENDING_REVIEW" | "AUTO_DRAFT"
#   steps: list[StepLog]  ← 每个节点写一条
#   error: str | None
```

**StepLog 结构（用于写 agent_steps 表）：**

```python
@dataclass
class StepLog:
    node_name: str
    started_at: datetime
    duration_ms: int
    input_summary: dict
    output_summary: dict
    llm_model: str | None
    prompt_tokens: int | None
    completion_tokens: int | None
    error: str | None
```

---

## 三、同步与异步边界

```
HTTP Request Path（同步返回）
─────────────────────────────────────────────────────────
  POST /tickets                  → 同步，创建 ticket，返回 ticket 对象
  POST /tickets/{id}/agent/runs  → 同步创建 run 记录（status=QUEUED），
                                   触发 background task，立即返回 run_id
  POST /tickets/{id}/reviews/    → 同步，审批/升级，返回 review 对象
  GET  /tickets/*                → 同步，查询，返回列表/详情
  POST /knowledge/sources        → 同步，创建 source 记录，
                                   触发 background ingest，返回 source_id
─────────────────────────────────────────────────────────

Background Task Path（异步执行，不阻塞 HTTP）
─────────────────────────────────────────────────────────
  agent_worker               ← 触发自 POST /tickets/{id}/agent/runs
  reindex_worker             ← 触发自 POST /knowledge/reindex
─────────────────────────────────────────────────────────

轮询模式（前端）
─────────────────────────────────────────────────────────
  前端每 5s 轮询 GET /tickets/{id}
  通过 ticket.status 判断 pipeline 是否完成
  无需 WebSocket / SSE（MVP 阶段）
─────────────────────────────────────────────────────────
```

---

## 四、事务、幂等、乐观锁使用位置

### 4.1 事务（Transaction）

| 操作                         | 事务范围                                               | 说明                                 |
| ---------------------------- | ------------------------------------------------------ | ------------------------------------ |
| `review_service.approve()`   | ticket status 更新 + draft.is_final=True + audit event | 三步必须原子，任一失败全部回滚       |
| `review_service.escalate()`  | ticket.status + assignment + audit event               | 同上                                 |
| `agent_worker` 写结果        | ticket 更新 + draft 创建 + eval_run 创建 + audit event | 同一 `async with session.begin()` 块 |
| `knowledge_service.import()` | source 记录 + document 记录 + audit event              | source 和 doc 必须一起提交           |

**实现方式：**

```python
# service 层使用显式事务
async def approve(db: AsyncSession, ticket_id, payload, actor):
    async with db.begin():
        ticket = await ticket_repo.find_by_id(db, ticket_id)
        _assert_reviewable(ticket)             # 业务规则校验
        old_status = ticket.status
        ticket = await ticket_repo.update_status(db, ticket_id, TicketStatus.APPROVED)
        draft = await draft_repo.set_final(db, ticket_id, payload.final_reply)
        await audit_logger.log_event(db, ticket_id, actor,
                                      "review.approved",
                                      from_status=old_status,
                                      to_status=TicketStatus.APPROVED,
                                      detail={"edited": draft.was_edited})
    return ticket
    # db.begin() 退出时自动 commit 或 rollback
```

---

### 4.2 幂等（Idempotency）

| 操作                            | 幂等机制                                                                                    | 理由                     |
| ------------------------------- | ------------------------------------------------------------------------------------------- | ------------------------ |
| `POST /tickets`                 | 客户端可传 `idempotency_key`（`tickets.idempotency_key` 唯一索引）；重复提交返回已有 ticket | 防止网络重试创建重复工单 |
| `POST /tickets/{id}/agent/runs` | 若 ticket 已有 `status NOT IN (OPEN)` 的 run，返回 409 + 已有 run 信息                      | 防止 pipeline 被触发两次 |
| `POST /knowledge/reindex`       | 全局锁（Redis / DB flag）；正在进行时返回 409 + 当前进度                                    | 防止并发重建             |

---

### 4.3 乐观锁（Optimistic Locking）

用于防止并发审批同一张工单：

```
tickets 表新增：
  version: int  DEFAULT 0

审批时：
  UPDATE tickets
  SET status=?, version=version+1, updated_at=NOW()
  WHERE id=? AND version=<客户端读到的 version>

若影响行数为 0 → 抛 ConcurrentModificationError → HTTP 409
```

前端在 GET /tickets/{id} 拿到 `version` 字段，审批时随 payload 传回。

---

### 4.4 trace_id 与 run_id

| 字段       | 范围                     | 来源                                      | 写入位置                                               |
| ---------- | ------------------------ | ----------------------------------------- | ------------------------------------------------------ |
| `trace_id` | 单次 HTTP 请求生命周期   | 中间件生成或从 `X-Trace-ID` header 读取   | audit_events.trace_id                                  |
| `run_id`   | 单次 agent pipeline 执行 | `agent_run_service` 在创建 run 记录时生成 | agent_runs.id、agent_steps.run_id、audit_events.detail |

`run_id` 是 agent 执行的唯一标识，可通过 `GET /traces/{ticket_id}` 拿到该 ticket 所有历史 run 的完整 step 链路。

---

## 五、异常体系

```python
# exceptions.py
class AppError(Exception):
    """所有业务异常基类"""
    status_code: int = 500
    error_code: str = "INTERNAL_ERROR"
    message: str = "An unexpected error occurred"

class NotFoundError(AppError):
    status_code = 404
    error_code = "NOT_FOUND"

class InvalidTransitionError(AppError):
    status_code = 400
    error_code = "INVALID_TRANSITION"

class ConcurrentModificationError(AppError):
    status_code = 409
    error_code = "CONCURRENT_MODIFICATION"

class ConflictError(AppError):
    status_code = 409
    error_code = "CONFLICT"

class ForbiddenError(AppError):
    status_code = 403
    error_code = "FORBIDDEN"

class PipelineError(AppError):
    status_code = 500
    error_code = "PIPELINE_ERROR"
```

**全局 exception handler（main.py）：**

```python
@app.exception_handler(AppError)
async def app_error_handler(request, exc: AppError):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": exc.error_code,
            "message": exc.message,
            "trace_id": getattr(request.state, "trace_id", None),
        },
    )
```

---

## 六、技术栈选型

### 6.1 后端运行时

| 技术                  | 版本      | 选型理由                                                                             |
| --------------------- | --------- | ------------------------------------------------------------------------------------ |
| **Python**            | 3.11      | 稳定，asyncio 成熟，LangGraph 官方支持                                               |
| **FastAPI**           | 0.115     | async-first，pydantic v2 原生，OpenAPI 自动生成，与 smart-doc-agent 一致             |
| **SQLAlchemy**        | 2.0 async | Mapped 类型注解，async session，声明式 ORM；不用 Tortoise 是因为 SQLAlchemy 生态更大 |
| **aiosqlite**         | 0.20      | SQLite async 驱动；MVP 不需要 Postgres 的并发压力                                    |
| **LangGraph**         | 0.2       | 有状态工作流，支持条件边；比 LangChain Chains 更适合多步 Agent with state            |
| **ChromaDB**          | 0.5       | 本地持久化向量库，无需独立服务；与 smart-doc-agent 一致                              |
| **pydantic-settings** | 2.5       | 统一配置管理，支持 `.env` 读取，类型安全                                             |

### 6.2 为什么不用这些技术

| 技术                | 不用的理由                                                                |
| ------------------- | ------------------------------------------------------------------------- |
| **Postgres**        | MVP 单机 SQLite 已够；迁移路径清晰（只需换 DATABASE_URL 和驱动）          |
| **Celery / ARQ**    | MVP 工单量不需要；`asyncio.create_task()` 已足够，Worker 接口设计为可替换 |
| **Redis**           | MVP 无需分布式锁和缓存；全局幂等用 DB unique constraint 实现              |
| **WebSocket / SSE** | 5s 轮询满足 MVP，引入实时推送增加复杂度收益有限                           |
| **Alembic**         | MVP 迭代快，`init_db()` 的 `create_all` 够用；正式产品化前再引入          |
| **LangSmith**       | 内置 agent_steps 表已满足 trace 需求；LangSmith 是可选叠加层              |

### 6.3 未来升级路径

```
SQLite → Postgres:  修改 DATABASE_URL + 换驱动，ORM 代码不变
asyncio.task → ARQ: 将 worker function 移到 ARQ task，签名不变
ChromaDB → Qdrant:  修改 retrieval/client.py，search/ingest 接口不变
DashScope → OpenAI: 修改 config.py 中 base_url，模型 client 不变
```

---

## 七、目录初始化检查清单

实施前，确认以下结构存在：

```
workspaces/support-ops-agent/
├── apps/
│   ├── api/
│   │   ├── __init__.py
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── db.py
│   │   ├── auth.py
│   │   ├── deps.py
│   │   ├── exceptions.py
│   │   ├── routers/        __init__.py + 各 router
│   │   ├── services/       __init__.py + 各 service
│   │   ├── repositories/   __init__.py + 各 repo
│   │   ├── workers/        __init__.py + workers
│   │   ├── audit/          __init__.py + logger.py + middleware.py
│   │   ├── retrieval/      __init__.py + client.py + search.py + ingest.py
│   │   ├── models/         __init__.py + 各 model
│   │   └── schemas/        __init__.py + 各 schema
│   ├── agent/
│   │   ├── __init__.py
│   │   ├── graph.py
│   │   ├── state.py
│   │   ├── tools.py
│   │   └── nodes/
│   └── eval/
│       ├── seed_kb.py
│       └── run_eval.py
├── storage/
│   ├── db/
│   ├── kb/
│   └── kb_docs/
└── tests/
    ├── conftest.py
    ├── test_services/
    ├── test_routers/
    └── test_agent/
```

---

## PHASE 3 ADDITIONS (v0.3.0)

### New Routers

| Router | Prefix | Description |
| ------ | ------ | ----------- |
| knowledge.py | /api/v1/knowledge | CRUD for KnowledgeSource and KnowledgeDocument; POST /knowledge/search |
| traces.py | /api/v1/traces | GET /traces/{id} (unified timeline); GET /traces/{id}/review (latest draft + reviews) |

### New Models

KnowledgeSource: id, name, domain (billing/account/technical/shipping/general), description, is_active
KnowledgeDocument: id, source_id FK, title, content_hash (SHA-256), chunk_count, status (PENDING/INDEXING/INDEXED/FAILED)

### Knowledge Layer

packages/retrieval/
  client.py   - ChromaDB PersistentClient singleton; test-mode ephemeral client
  search.py   - search_kb() with DashScope embedding + text-search fallback

Knowledge ingest flow:
  POST /knowledge/sources/{id}/documents
  -> KnowledgeService.ingest_document() (idempotent by SHA-256)
  -> BackgroundTask: _background_ingest()
     -> _chunk_text() (800 chars, 120 overlap)
     -> _get_embeddings() (DashScope batched)
     -> retrieval.client.ingest_chunks() (ChromaDB upsert)
     -> KnowledgeDocument.status = INDEXED

### AgentStep Persistence

apps/worker/agent_worker.py now persists AgentStep records for 10 key pipeline stages.
These are returned in GET /traces/{id} timeline as type=agent_step events.

### HITL Review Enhancements

- escalate action requires escalate_reason (validated server-side, 422 if missing)
- approve action creates TicketMessage(direction=outbound) automatically
- AuditEvent.detail is richer JSON: includes edited/reject_reason/escalate_to fields