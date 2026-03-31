# 后端架构

## 系统概览

```
HTTP 客户端
    |
    v
+--------------------------------------------------------------+
|  FastAPI  (apps/api/)                                        |
|  POST /v1/tasks/{id}/runs  -> 将 Job 入队，返回 202          |
|  GET  /v1/runs/{id}        -> 轮询运行状态                   |
|  GET  /v1/runs/{id}/steps  -> 每节点执行追踪                 |
|  GET  /v1/runs/{id}/trace  -> 完整时间线 + 治理信息          |
|  GET  /v1/runs/{id}/llm-calls -> LLM 治理记录               |
|  POST /v1/runs/{id}/review -> HITL 审核 + 部分续跑           |
+-------------------------------+------------------------------+
                                |  Postgres（生产）/ SQLite（开发）
                                v
+--------------------------------------------------------------+
|  Worker  (apps/worker/worker.py)                             |
|  轮询 -> 认领 -> 心跳 -> 执行 -> 持久化                      |
+-------------------------------+------------------------------+
                                |
                                v
+--------------------------------------------------------------+
|  LangGraph Runtime  (packages/agent/)                        |
|  ingest_brief -> plan_research -> route_tools ->             |
|  gather_web_evidence -> gather_file_evidence ->              |
|  merge_evidence -> synthesize_findings ->                    |
|  draft_report -> apply_human_review -> END                   |
+--------------------------------------------------------------+
```

**核心不变量**：API 只负责入队；Worker 只负责执行。两者共享同一数据库，但不共享内存。

---

## 四层架构

```
HTTP 请求
    |  Router（apps/api/routers/）     校验，调用 Service
    |  Service（apps/api/services/）   业务逻辑，404 时抛出异常
    |  Repository（apps/api/repositories/）  仅调用 flush()，不执行 commit()
    v  ORM Models（apps/api/models/）  SQLAlchemy 2.0 映射类
```

**事务模型**：`get_db()` 将每个请求包装在 `session.begin()` 中。正常退出时自动提交，异常时自动回滚。

---

## 持久化 — 9 张表

支持两种数据库：

| 环境         | 驱动                                       | 模式初始化方式                           |
| ------------ | ------------------------------------------ | ---------------------------------------- |
| **生产**     | `postgresql+asyncpg`（Postgres 16）        | `alembic upgrade head`（必须）           |
| **本地开发** | `postgresql+asyncpg` 或 `sqlite+aiosqlite` | 推荐 `alembic upgrade head`              |
| **测试/CI**  | `sqlite+aiosqlite`（每个测试用临时文件）   | 通过 conftest 调用 `create_all_tables()` |

通过 `.env` 中的 `DATABASE_URL` 配置：

```bash
# 生产 Postgres（推荐）
DATABASE_URL=postgresql+asyncpg://research_ops:research_ops@localhost:5432/research_ops

# 本地 SQLite（开发快捷方式；也是未设置 DATABASE_URL 时的默认值）
DATABASE_URL=sqlite+aiosqlite:///./data/app.db
```

`create_db_on_startup` 设置（环境变量 `CREATE_DB_ON_STARTUP`，默认 `true`）会在 API 启动时调用 `create_all_tables()`。**这仅为开发/测试快捷方式**——它绕过了 Alembic 的版本表。在任何受管理的环境中，请将其设为 `false`，并在启动 API 前运行 `alembic upgrade head`。

| 表名             | 所属层       | 用途                                                   |
| ---------------- | ------------ | ------------------------------------------------------ |
| `research_tasks` | API          | 简报接入；PENDING -> IN_PROGRESS -> COMPLETED / FAILED |
| `research_runs`  | API + Worker | 执行记录；含 `resume_from`、`parent_run_id`            |
| `jobs`           | API + Worker | 持久化任务队列，含租约 + 指数退避重试                  |
| `agent_steps`    | Worker       | 每节点 LangGraph 执行日志（实时写入）                  |
| `audit_events`   | API + Worker | 仅追加的不可变审计追踪                                 |
| `evidence_items` | Worker       | 每个采集的证据候选一行                                 |
| `report_drafts`  | Worker       | 带版本号的 Markdown 报告；DRAFT / APPROVED / REJECTED  |
| `review_records` | API          | 人工审核决策，含审核人、操作及备注                     |
| `llm_calls`      | Worker       | 每节点 LLM 治理记录                                    |

---

## 迁移策略

模式变更通过 **Alembic**（支持异步、带版本跟踪）管理。

### 文件布局

```
alembic.ini                              Alembic 配置
apps/api/migrations/
  env.py                                 异步 SQLAlchemy 环境
  script.py.mako                         迁移文件模板
  versions/
    0001_initial_schema.py               基线 — 全部 9 张表
    0002_add_model_name_to_runs.py       在 research_runs 添加 model_name
    0003_add_storage_was_enabled_to_llm_calls.py  在 llm_calls 添加 storage_was_enabled
scripts/db.py                            数据库管理 CLI 封装
```

### 生命周期

```
开发者修改 ORM 模型
    |
    v
python scripts/db.py new-migration "add_column_x"
    |   （需要运行中的数据库 + 已设置 DATABASE_URL）
    v
apps/api/migrations/versions/<rev>_add_column_x.py  -- 审查、编辑、提交
    |
    v
python scripts/db.py upgrade  （CI 部署前步骤）
    |   （或：alembic upgrade head）
    v
数据库已迁移；alembic_version 表已更新
```

### 环境规则

| 环境                | 模式初始化方式                    | `CREATE_DB_ON_STARTUP`                   |
| ------------------- | --------------------------------- | ---------------------------------------- |
| 生产                | `alembic upgrade head`            | `false`（**必须**，否则 Settings 报错）  |
| 预发布 / CI         | `alembic upgrade head`            | `false`（**必须**，否则 Settings 报错）  |
| 本地 Postgres       | `python scripts/db.py upgrade`    | `false`（**必须**，否则 Settings 报错）  |
| 本地 SQLite（开发） | `create_all_tables()`（启动时）   | `true`（默认；仅允许与 SQLite URL 组合） |
| Pytest              | `create_all_tables()`（conftest） | 不适用（已绕过）                         |

**硬配置错误警告**：`config.py` 中的 `model_validator` 在加载 `Settings` 时检测
`CREATE_DB_ON_STARTUP=true` + 非 SQLite URL 的组合并立即抛出 `ValueError`。
`main.py` 的 lifespan 包含一个内容相同的防御层检查。两层防护确保该路径对任何 Postgres URL 彻底封废。
| Pytest | `create_all_tables()`（conftest） | 不适用（已绕过） |

Pytest 为提高速度完全绕过 Alembic——每个测试通过 `tmp_path` + `create_all_tables()` 获取全新的 SQLite 文件。迁移正确性通过在全新 Postgres 实例上运行 `alembic upgrade head` 单独验证。

### 新增字段清单

1. 在 ORM 模型中添加字段（`apps/api/models/<table>.py`）。
2. `python scripts/db.py new-migration "your_description"` —— 审查生成的文件。
3. 执行 `python scripts/db.py upgrade` 在本地应用迁移。
4. 将模型变更和迁移文件一起提交。
5. 在 CI/CD 部署前：`python scripts/db.py upgrade`（或 `alembic upgrade head`）。

---

## 状态机

所有状态转换均由 `apps/api/state_machine.py` 统一管理。其他模块不得硬编码状态字符串或自行决定终态。

### 任务状态

```
PENDING --创建运行--> IN_PROGRESS
                            |
        +-------------------+--------------------+
        v                   v                    v
    COMPLETED             FAILED             CANCELLED
  (审核：批准)          (审核：拒绝)          (手动操作)
```

### 运行状态

```
QUEUED --Worker--> RUNNING --自动通过--> SUCCEEDED
                       |
           +-----------+-----------+
           v                       v
     HITL 启发式规则          未处理异常
           |                       |
           v                       v
     NEEDS_REVIEW               FAILED
           |
    +------+------+
    v             v             v
 approve       reject     request_rerun
    |             |             |
    v             v             v
SUCCEEDED      FAILED       CANCELLED
                          (创建新运行)
```

### 审核操作

| 操作            | 允许的初始状态       | run ->    | draft -> | task ->     |
| --------------- | -------------------- | --------- | -------- | ----------- |
| `approve`       | NEEDS_REVIEW         | SUCCEEDED | APPROVED | COMPLETED   |
| `reject`        | NEEDS_REVIEW         | FAILED    | REJECTED | FAILED      |
| `request_rerun` | NEEDS_REVIEW, FAILED | CANCELLED | 不变     | IN_PROGRESS |

操作不被允许时返回 409 Conflict + `"error": "INVALID_STATE"`。

---

## 任务队列

### 生命周期

```
QUEUED --Worker 认领--> RUNNING --成功--> SUCCEEDED
                                 --失败--> FAILED
                                           (retry_count < max_retries -> QUEUED)
```

### 租约字段

| 字段               | 用途                                                 |
| ------------------ | ---------------------------------------------------- |
| `lease_expires_at` | 认领时设为 `now + lease_seconds`；过期后可被重新认领 |
| `heartbeat_at`     | 执行过程中定期延长                                   |
| `retry_count`      | 失败时递增                                           |
| `max_retries`      | 默认 3 次                                            |

`JobRepository.claim_next()` 使用 `SELECT ... FOR UPDATE SKIP LOCKED` 原子性地认领最老的 QUEUED（或租约已过期的 RUNNING）任务。

---

## Worker 执行流程

```python
# 每次运行：
async for chunk in graph.astream(initial_state(...)):
    node_name, delta = next(iter(chunk.items()))
    await write_step_log(db, run_id, node_name, delta)   # 实时写入

# 图执行完成后：
await bulk_create_evidence(db, run_id, state["evidence_candidates"])
await create_report_draft(db, run_id, state["report_markdown"])
await write_llm_calls(db, run_id, state["llm_calls"])

if state["needs_review"]:
    run.status = NEEDS_REVIEW          # task 保持 IN_PROGRESS
else:
    run.status = SUCCEEDED             # task -> COMPLETED
```

每个 `AgentStep` 在节点完成时单独写入，而非在最后批量写入。Worker 崩溃时，部分步骤记录可用于事后调试。

---

## LLM 调用器（packages/shared/llm.py）

所有四个 LLM 节点均调用 `llm_call()`：

```
model_name == "mock"     -> 确定性 Mock 输出（默认；测试可离线通过）
其他 model_name          -> 调用真实 OpenAI 兼容端点
                            出错时 -> 回退到 Mock，并记录 error_type
```

`llm_call()` 写入的治理记录包含：
`node_name`、`model_name`、`prompt_version`、`temperature`、`max_tokens`、
`prompt_tokens`、`completion_tokens`、`duration_ms`、`error_type`。

---

## 连接器运行时（packages/connectors/）

### 生命周期方法

| 方法                    | 强制执行内容          |
| ----------------------- | --------------------- |
| `search()`              | 基础实现              |
| `search_with_timeout()` | 挂钟截止时间          |
| `search_with_retry()`   | 指数退避重试          |
| `search_safe()`         | 超时 + 基于配置的重试 |

节点调用 `search_safe()`。配置键：`CONNECTOR_TIMEOUT_SECONDS`（默认 10.0），`CONNECTOR_MAX_RETRIES`（默认 2）。

### 错误分类

| 类型              | 是否重试 | 触发条件                                          |
| ----------------- | -------- | ------------------------------------------------- |
| `timeout`         | 是       | `search_with_timeout` 中的 `asyncio.TimeoutError` |
| `transport_error` | 是       | 网络/HTTP 故障                                    |
| `rate_limited`    | 是       | HTTP 429 或提供商特定限速                         |
| `schema_error`    | 否       | 查询为空或响应格式错误                            |
| `empty_result`    | 否       | 搜索返回零结果                                    |

错误类型存储于 `state["tool_errors"][n]["kind"]`，并通过 `GET /v1/runs/{id}/trace` 暴露。

---

## 部分续跑

| Checkpoint            | 跳过节点                         | 重新执行节点                                  |
| --------------------- | -------------------------------- | --------------------------------------------- |
| `plan_research`       | `ingest_brief`                   | 从 planning 起所有节点                        |
| `route_tools`         | `ingest_brief`, `plan_research`  | 工具路由 → 证据 → 报告                        |
| `draft_report`        | 直至 `merge_evidence`（含）      | `synthesize_findings`, `draft_report`, review |
| `synthesize_findings` | 直至 `synthesize_findings`（含） | `draft_report`, `apply_human_review`          |

部分续跑通过 `POST /v1/runs/{id}/review` 触发，携带 `action=request_rerun` + 可选 `resume_from` + 可选 `operator_note`。**不存在单独的 `/resume` 端点**。

实现：`packages/agent/nodes.py` 中的 `_RESUME_SKIP_SETS` + 每个可跳过节点顶部的 `_should_skip()` 守卫函数。

---

## LLM 治理记录

所有 LLM 调用记录存储于 `llm_calls` 表，通过 `GET /v1/runs/{id}/llm-calls` 暴露。

### 版本字段 — 单一事实来源

| 字段                      | 设置位置                           | 来源                                         |
| ------------------------- | ---------------------------------- | -------------------------------------------- |
| `run.planner_version`     | `run_service.py`（运行创建时）     | `settings.default_prompt_version`            |
| `run.prompt_version`      | `run_service.py`（运行创建时）     | `settings.default_prompt_version`            |
| `llm_call.prompt_version` | 节点通过 `state["prompt_version"]` | 在 Worker 启动时从 `run.prompt_version` 复制 |

Worker 读取 `run.prompt_version` 并将其存入 LangGraph 初始状态的 `state["prompt_version"]` 字段。每个 LLM 节点从状态中读取该字段（从不硬编码版本字符串），因此整个运行——`research_runs` 行、所有 `llm_calls` 行及评估结果——始终携带相同的版本标签。

通过 `request_rerun` 创建的续跑会**继承**原始运行的 `planner_version` 和 `prompt_version`。版本升级（例如提示词变更后）仅适用于通过 `POST /v1/tasks/{id}/runs` 创建的全新运行。

版本升级方式：在 `.env` 中设置 `DEFAULT_PROMPT_VERSION=v2`（或更新 `config.py` 中的 `settings.default_prompt_version`）。后续所有全新运行将携带新版本，可与评估系统中的 `v1` 基线进行对比。

### 提示词文本存储

默认情况下**永远不存储**提示词和补全文本（`store_full_prompts=false`）。

当 `STORE_FULL_PROMPTS=true` 时：

1. `packages/shared/llm.py` 读取 `settings.store_full_prompts`。
2. 原始提示词和补全文本经 `packages/shared/telemetry.py` 中的 `scrub_text()` 脱敏处理，该函数对键名匹配 `settings.prompt_scrub_fields` 的字段值进行正则替换（默认：`api_key,password,token,secret,ssn,credit_card,authorization`）。
3. 脱敏后的文本存入 `llm_calls.prompt_text` / `llm_calls.completion_text`。

`scrub_text()` 处理两种语法形式：

```
# JSON 键值对
"api_key": "sk-secret"   →   "api_key": "[REDACTED]"
# 环境变量/查询字符串
api_key=sk-secret        →   api_key=[REDACTED]
```

---

## 安全边界

- API 密钥鉴权通过 `X-API-Key` 请求头实现；由 `apps/api/auth.py` 按路由强制执行
- 默认禁用鉴权（本地开发 + 测试）
- 错误堆栈跟踪永远不会返回给客户端（仅在服务端记录日志）
- 连接器实现不得执行任意用户提供的代码
- 提示词脱敏在任何文本进入数据库前运行

完整角色模型详见 `docs/security/security-and-permissions.md`。

---

## 文件结构

```
apps/api/
  config.py               配置（pydantic-settings，环境变量）
  auth.py                 API 密钥角色执行
  state_machine.py        所有状态转换规则
  models/
    task.py               ResearchTask ORM
    run.py                ResearchRun ORM（resume_from, parent_run_id）
    job.py                Job ORM（持久化队列）
    agent_step.py         AgentStep ORM
    audit_event.py        AuditEvent ORM
    evidence_item.py      EvidenceItem ORM
    report_draft.py       ReportDraft ORM
    review_record.py      ReviewRecord ORM
    llm_call.py           LlmCall ORM
  repositories/
    task_repo.py
    run_repo.py
    job_repo.py           claim_next(), heartbeat(), mark_succeeded()
    step_repo.py
    evidence_repo.py
    report_repo.py
    review_repo.py
    llm_call_repo.py
  routers/
    tasks.py
    runs.py               含 review, resume, trace, llm-calls
    audit.py
  services/
    task_service.py
    run_service.py        enqueue(), review(), resume()
    review_service.py

apps/worker/
  worker.py               轮询 + 认领 + 心跳 + 图执行

packages/agent/
  state.py                ResearchState TypedDict
  nodes.py                9 个节点函数
  workflow.py             build_graph(), initial_state()
  heuristics.py           check_needs_review()

packages/connectors/
  base.py                 BaseConnector, EvidenceCandidate, ConnectorError,
                          ConnectorErrorKind, search_with_retry()
  web_search.py           WebSearchConnector（Mock + search_safe()）
  file_search.py          FileSearchConnector（Mock + search_safe()）
  mock.py                 MockConnector（测试用）

packages/shared/
  llm.py                  llm_call(), PlanOutput, ToolPlanOutput,
                          FindingsOutput, ReportOutput, _call_real_llm()
  telemetry.py            make_llm_record(), LlmCallTimer
  scrub.py                基于正则的提示词脱敏

packages/eval/
  metrics.py              compute_all()，8 个指标函数（案例感知）
  runner.py               run_eval(), load_eval_cases()，续跑案例支持
  baseline.py             load_baseline(), save_baseline(), compare_to_baseline(),
                          compare_runs()，每指标阈值覆盖
```
