# Research Ops Agent

> 以证据为核心的研究与分析工作台。
> 支持长时运行 · 工具调用 · 人工审核 · 全链路治理。

`research-ops-agent` 是一个面向生产环境的研究型智能体运行时，适用于市场调研、尽职调查及内部情报分析等场景。它接受自然语言研究简报，规划并执行多步骤研究工作流，通过可配置的连接器采集证据，最终生成带引用的 Markdown 报告——内置完整的人工审核循环和治理追踪。

---

## 核心功能

1. **接入** —— 操作员通过 REST API 或 UI 提交研究简报。
2. **规划** —— LLM 将简报分解为 3–5 个聚焦的研究问题。
3. **路由** —— LLM 按问题分配网络搜索和文件搜索查询。
4. **采集** —— 连接器执行带超时和重试机制的查询，对证据进行去重和评分。
5. **综合** —— LLM 从顶部证据中提取关键发现。
6. **报告** —— LLM 生成带行内 `[N]` 引用的 Markdown 报告草稿。
7. **审核** —— HITL 启发式规则决定自动批准或标记为需人工审核。
8. **治理** —— 所有 LLM 调用、运行步骤和审核操作均持久化存储且可查询。

---

## 能力矩阵

| 能力                                         |       状态       | 说明                                                                             |
| -------------------------------------------- | :--------------: | -------------------------------------------------------------------------------- |
| 9 节点 LangGraph 状态机                      |   **生产可用**   | 确定性图，带类型化状态契约                                                       |
| 人工在循环（HITL）审核流程                   |   **生产可用**   | NEEDS_REVIEW → 批准 / 拒绝 / 请求重跑，完整审计追踪                              |
| 部分续跑（4 个检查点）                       |   **生产可用**   | 继承父运行产物；跳过的节点在数据库中写入 SKIPPED 状态                            |
| 仅追加审计追踪                               |   **生产可用**   | 所有状态变更事件均记录；可通过 `/v1/audit` 查询                                  |
| LLM 治理记录                                 |   **生产可用**   | 每次调用的模型、令牌数、延迟、error_type、prompt_version                         |
| 连接器错误分类                               |   **生产可用**   | `timeout` / `transport_error` / `schema_error` / `empty_result` / `rate_limited` |
| 契约测试 REST API（14 个端点）               |   **生产可用**   | 集成测试覆盖所有端点和状态转换                                                   |
| 基于 Fixture 的评估系统（10 用例 / 13 指标） |   **生产可用**   | 每用例 + 标签聚合回归门控；硬失败 / 软警告 CI 双级机制                           |
| HITL 启发式规则（3 条）                      |  **MVP 启发式**  | 简单阈值规则，非机器学习                                                         |
| 鉴权执行（`X-API-Key`）                      |   **生产可用**   | 所有 13 个受保护端点均有角色守卫；本地开发默认禁用                               |
| 连接器（网络 + 文件搜索）                    |   **仅 Mock**    | 真实 HTTP 连接器未实现；可插拔的提供商接口已就位                                 |
| LLM 集成                                     | **真实路径就绪** | 已接入 OpenAI 兼容端点；设置 `DEFAULT_MODEL_NAME` + API 密钥即可启用             |
| 向量/语义搜索                                |    **计划中**    | 证据排序当前使用 Mock 评分                                                       |
| 多模型路由                                   |    **计划中**    | 每次运行单模型；未实现按节点路由                                                 |
| 流式 API                                     |    **计划中**    | 所有端点返回完整 JSON；不支持 SSE / 流式传输                                     |

---

## 架构概览

```
HTTP 客户端
    |
    v
FastAPI  (apps/api/)          <- REST API、状态机、HITL 审核
    |  将任务入队
    v
SQLite 任务队列
    |  轮询 + 认领
    v
Worker  (apps/worker/)        <- 流式执行 LangGraph 图，持久化产物
    |
    v
LangGraph 运行时  (packages/agent/)
    |
    +-- WebSearchConnector  (packages/connectors/web_search.py)
    +-- FileSearchConnector (packages/connectors/file_search.py)
    +-- LLM 调用器          (packages/shared/llm.py)
              |  Mock（默认）或真实 OpenAI 兼容端点
              v
    证据台账 + 报告草稿 + LLM 治理日志
```

API 只负责入队；Worker 只负责执行。两者共享一个 SQLite 数据库，但不共享内存。

---

## 目录结构

```
research-ops-agent/
|-- apps/
|   |-- api/          FastAPI 服务 —— 路由器、服务层、仓储层、ORM 模型
|   |-- web/          操作员控制台（静态 HTML + 原生 JS，无需构建步骤）
|   +-- worker/       后台 Worker —— 轮询任务队列，驱动 LangGraph
|-- packages/
|   |-- agent/        LangGraph 图、节点、状态契约、HITL 启发式规则
|   |-- connectors/   工具适配器 —— BaseConnector、WebSearch、FileSearch、Mock
|   |-- eval/         离线指标、基线对比、评估 Runner
|   +-- shared/       配置、遥测、LLM 调用器、提示词脱敏
|-- tests/
|   |-- unit/         287 个快速单元测试（无 I/O）
|   |-- integration/  183 个端到端集成测试（SQLite 进程内）
|   +-- fixtures/     eval_cases.json, eval_baseline.json
|-- scripts/
|   +-- run_eval.py   CLI 评估 Runner + 基线管理
|-- .env.example
|-- docker-compose.yml
+-- Makefile
```

---

## 快速开始

### 方案 A —— Postgres + Docker（推荐）

```bash
# 1. 安装依赖
pip install -r apps/api/requirements.txt

# 2. 复制环境模板，按需填写 LLM 密钥
cp .env.example .env

# 3. 启动 Postgres、执行迁移，然后启动 API + Worker
docker compose up -d

# 4. 打开操作员控制台
#    在浏览器中打开 apps/web/index.html（API 地址：http://localhost:8010）
```

`docker compose up -d` 按顺序启动四个服务：

1. `postgres` —— Postgres 16，宿主机端口 5434
2. `migrate` —— 一次性容器，运行 `alembic upgrade head` 后退出
3. `api` —— FastAPI，宿主机端口 8010
4. `worker` —— 后台任务轮询器

### 方案 B —— 本地 SQLite（快速开发循环）

```bash
# 1. 安装依赖
pip install -r apps/api/requirements.txt

# 2. 复制环境模板（默认 DATABASE_URL 指向 SQLite，CREATE_DB_ON_STARTUP=true）
cp .env.example .env

# 3. 启动 API（首次运行时 create_all_tables() 自动创建 app.db；无需迁移步骤）
cd apps/api && uvicorn main:app --reload --port 8010

# 4. 在另一个终端中启动后台 Worker
cd apps/worker && python worker.py

# 6. 打开操作员控制台
# 提交简报
curl -X POST http://localhost:8010/v1/tasks \
  -H "Content-Type: application/json" \
  -d '{"title":"Cloud storage market","brief":"Analyse the cloud storage market in 2024.","priority":"MEDIUM"}'
# -> {"id":"<task_id>","status":"PENDING",...}

# 触发运行
curl -X POST http://localhost:8010/v1/tasks/<task_id>/runs
# -> 202 Accepted, status=QUEUED（Worker 驱动至 SUCCEEDED 或 NEEDS_REVIEW）

# 轮询结果
curl http://localhost:8010/v1/runs/<run_id>
curl http://localhost:8010/v1/runs/<run_id>/steps
curl http://localhost:8010/v1/runs/<run_id>/evidence
curl http://localhost:8010/v1/runs/<run_id>/report
curl http://localhost:8010/v1/runs/<run_id>/trace
curl http://localhost:8010/v1/runs/<run_id>/llm-calls

# 提交审核决策
curl -X POST http://localhost:8010/v1/runs/<run_id>/review \
  -H "Content-Type: application/json" \
  -d '{"action":"approve","reviewer":"alice","notes":"Looks good"}'

# 部分续跑 —— 通过审核端点从检查点触发重跑
curl -X POST http://localhost:8010/v1/runs/<run_id>/review \
  -H "Content-Type: application/json" \
  -d '{"action":"request_rerun","reviewer":"operator","resume_from":"draft_report","operator_note":"Re-draft with new data"}'
# -> 200，new_run_id 已设置；新运行继承父运行的证据和计划
```

交互式文档：http://localhost:8010/docs
健康检查：http://localhost:8010/healthz

### 方案 C —— 本地 Postgres（不用 Docker 全量）

适合已有本地 Postgres 或希望在开发阶段验证迁移的场景。

```bash
# 1. 仅启动 Postgres 容器
docker compose up -d postgres            # 宿主机端口 5434

# 2. 复制环境模板，然后切换到 Postgres URL 并关闭 create_all
cp .env.example .env
# 在 .env 中取消注释 Postgres 行，并注释掉 SQLite 行：
#   DATABASE_URL=postgresql+asyncpg://research_ops:research_ops@localhost:5434/research_ops
#   CREATE_DB_ON_STARTUP=false

# 3. 运行所有迁移（创建 9 张表并跟踪版本）
python scripts/db.py upgrade

# 4. 启动 API 和 Worker
cd apps/api    && uvicorn main:app --reload --port 8010
cd apps/worker && python worker.py       # 另一个终端
```

> **重要**：`CREATE_DB_ON_STARTUP=true` 与非 SQLite URL 组合是**硬配置错误**——
> 加载 `Settings` 时立即抛出 `ValueError`，API 无法启动。
> 对 Postgres（或任何受管数据库）请始终保持 `CREATE_DB_ON_STARTUP=false`。

---

## 数据库迁移

模式变更通过 [Alembic](https://alembic.sqlalchemy.org/) 管理。所有命令在工作区根目录执行。

```bash
# 应用所有待处理的迁移（生产 / Postgres）
DATABASE_URL=postgresql+asyncpg://research_ops:research_ops@localhost:5434/research_ops \
  python scripts/db.py upgrade

# 或在已设置 .env 的情况下：
python scripts/db.py upgrade

# 从当前模型状态生成新的增量迁移（需要与 DATABASE_URL 匹配的运行中数据库）
python scripts/db.py new-migration "add_index_to_evidence_items"

# 回滚一步
python scripts/db.py downgrade

# 显示当前已应用的修订版本
python scripts/db.py current

# 显示完整迁移历史
python scripts/db.py history

# 仅开发环境 —— 不使用 Alembic 版本控制初始化全新 SQLite 数据库
# （这是 CREATE_DB_ON_STARTUP=true 自动执行的操作）
python scripts/db.py bootstrap
```

> **生产规则**：始终在启动 API 或 Worker 之前运行 `python scripts/db.py upgrade`（或 `alembic upgrade head`）。
> `CREATE_DB_ON_STARTUP=true` 加非 SQLite URL 是**硬配置错误**——`Settings` 加载时立即抛出 `ValueError`。
> 这可防止意外绕过 Alembic 对受管数据库的版本跟踪。

### 按环境的数据库初始化策略

| 环境              | 数据库                        | `CREATE_DB_ON_STARTUP`            | 模式初始化方式                                      |
| ----------------- | ----------------------------- | --------------------------------- | --------------------------------------------------- |
| **生产**          | Postgres 16（docker-compose） | `false`（**必须**，否则启动报错） | `migrate` 服务执行 `alembic upgrade head`           |
| **预发布 / CI**   | Postgres（全新容器）          | `false`（**必须**，否则启动报错） | API 启动前 `python scripts/db.py upgrade`           |
| **本地 Postgres** | Postgres（本地 / docker）     | `false`（**必须**，否则启动报错） | `python scripts/db.py upgrade`（方案 C）            |
| **本地 SQLite**   | SQLite（默认）                | `true`（默认）                    | 启动时 `create_all_tables()`（无 Alembic 版本跟踪） |
| **Pytest**        | 每个测试用 SQLite 临时文件    | 已绕过（conftest 直接调用）       | `create_all_tables()`（conftest fixture）           |

**规则一句话**：有 Postgres URL → `CREATE_DB_ON_STARTUP=false` + `alembic upgrade head`。有 SQLite URL → 随意；`create_all_tables()` 已经足够。

### 当前迁移文件链

| 修订版本 | 文件                                           | 内容                                      |
| -------- | ---------------------------------------------- | ----------------------------------------- |
| `0001`   | `0001_initial_schema.py`                       | 基线：全部 9 张表                         |
| `0002`   | `0002_add_model_name_to_runs.py`               | 在 `research_runs` 添加 `model_name`      |
| `0003`   | `0003_add_storage_was_enabled_to_llm_calls.py` | 在 `llm_calls` 添加 `storage_was_enabled` |

所有迁移文件均为显式 DDL——生产环境不依赖 autogenerate 魔法或隐式 `create_all`。

---

## 运行测试

```bash
# 所有测试——使用内存 SQLite，无需 Postgres（约 80 秒）
python -m pytest tests/ -q

# 仅单元测试（约 2 秒）
python -m pytest tests/unit/ -q

# 集成测试
python -m pytest tests/integration/ -q

# 离线评估（显示每用例表格）
python scripts/run_eval.py

# 与存储基线对比（硬失败指标回归时退出码为 1）
python scripts/run_eval.py --compare --hard-fail-only

# 更新基线
python scripts/run_eval.py --update-baseline
```

---

## LLM 配置

默认情况下，每次运行使用 **Mock** 路径——确定性，无需 API 密钥，速度快。所有测试无需任何外部服务即可通过。

```bash
DEFAULT_MODEL_NAME=qwen3-coder-next       # 或任何兼容 OpenAI 的模型
DASHSCOPE_API_KEY=sk-...                  # 或 OPENAI_API_KEY
DASHSCOPE_BASE_URL=https://...            # OpenAI 默认端点时可省略
```

LLM 调用器（`packages/shared/llm.py`）在任何 API 错误时自动回退到 Mock 实现。治理记录捕获 `error_type` 用于诊断，因此运行永远不会因 API 不可用而硬失败。

---

## 运行模式与能力边界

本节**精确说明**运行时中哪些部分为 Mock，哪些为真实实现。每个组件都有由配置控制的单一权威模式。

### LLM

| 设置                 | 值             | 行为                                                 |
| -------------------- | -------------- | ---------------------------------------------------- |
| `DEFAULT_MODEL_NAME` | `mock`（默认） | 基于关键词的确定性输出；不调用 API；零成本           |
| `DEFAULT_MODEL_NAME` | 任意其他字符串 | 调用真实 OpenAI 兼容端点；任何 API 错误时回退到 Mock |
| `DASHSCOPE_API_KEY`  | 空（默认）     | LLM 真实路径静默回退到 Mock（无密钥 = 不调用）       |
| `DASHSCOPE_API_KEY`  | 已设置         | `DEFAULT_MODEL_NAME != "mock"` 时使用真实端点        |

LLM 真实路径仅从 `settings`（config.py）读取凭据，`llm.py` 内部不调用 `os.getenv()`。

### 网络搜索连接器

| 设置                  | 值             | 行为                                              |
| --------------------- | -------------- | ------------------------------------------------- |
| `WEB_SEARCH_PROVIDER` | `mock`（默认） | `MockWebSearchProvider` —— 确定性，基于模板的结果 |
| `WEB_SEARCH_PROVIDER` | 任意其他字符串 | **启动时抛出 `ValueError`** —— 提供商尚未实现     |

**当前状态：仅 Mock。** 提供商接口（`BaseWebSearchProvider`）已就位；真实提供商（`serper`、`brave`）计划中但未实现。设置为非 `mock` 值时会立即明确报错，防止配置错误被静默接受。

### 文件搜索连接器

| 设置                   | 值             | 行为                                                        |
| ---------------------- | -------------- | ----------------------------------------------------------- |
| `FILE_SEARCH_PROVIDER` | `mock`（默认） | `MockFileSearchProvider` —— 每次查询确定性返回 2 条内部文档 |
| `FILE_SEARCH_PROVIDER` | 任意其他字符串 | **启动时抛出 `ValueError`** —— 提供商尚未实现               |

**当前状态：仅 Mock。** 提供商接口（`BaseFileSearchProvider`）已就位；真实提供商（`qdrant`、`local`）计划中但未实现。

### 添加真实提供商

每个连接器遵循相同的扩展模式：

1. 继承 `BaseWebSearchProvider`（或 `BaseFileSearchProvider`）。
2. 实现 `async search(query, max_results) -> list[EvidenceCandidate]`。
   - 超时时抛出 `ConnectorError(kind=timeout)`。
   - HTTP/网络故障时抛出 `ConnectorError(kind=transport_error)`。
   - 429 响应时抛出 `ConnectorError(kind=rate_limited)`。
   - 响应格式错误时抛出 `ConnectorError(kind=schema_error)`。
3. 在 `_make_web_provider()` / `_make_file_provider()` 中注册该类。
4. 在 `apps/api/config.py` 中添加所需配置键（例如 `web_search_api_key`）。
5. 在 `.env` 中设置提供商名称（例如 `WEB_SEARCH_PROVIDER=serper`）。

重试/超时生命周期由 `WebSearchConnector.search_safe()` 处理，不由提供商处理。提供商代码每次调用只需尝试一次。

---

## 数据库（9 张表）

| 表名             | 用途                                                       |
| ---------------- | ---------------------------------------------------------- |
| `research_tasks` | 简报接入队列；PENDING -> IN_PROGRESS -> COMPLETED / FAILED |
| `research_runs`  | 执行记录，含 `resume_from` 和 `parent_run_id`              |
| `jobs`           | 持久化任务队列，含租约 + 指数退避重试                      |
| `agent_steps`    | 每节点 LangGraph 执行日志（实时写入）                      |
| `audit_events`   | 所有状态变更事件的仅追加不可变审计追踪                     |
| `evidence_items` | 每个采集的证据候选一行，含评分和来源 URI                   |
| `report_drafts`  | 带版本号的 Markdown 报告；状态 DRAFT / APPROVED / REJECTED |
| `review_records` | 所有人工审核决策的完整审计追踪                             |
| `llm_calls`      | 每节点 LLM 治理：模型、令牌数、延迟、error_type、版本      |

---

## API（14 个端点）

| 方法 | 路径                      | 最低角色   | 描述                                     |
| ---- | ------------------------- | ---------- | ---------------------------------------- |
| GET  | `/healthz`                | 无（公开） | 存活探针                                 |
| POST | `/v1/tasks`               | analyst    | 创建研究任务                             |
| GET  | `/v1/tasks`               | analyst    | 列出任务（分页）                         |
| GET  | `/v1/tasks/{id}`          | analyst    | 获取任务详情                             |
| GET  | `/v1/tasks/{id}/runs`     | analyst    | 列出任务的所有运行记录                   |
| POST | `/v1/tasks/{id}/runs`     | analyst    | 将新运行加入队列                         |
| GET  | `/v1/runs/{id}`           | analyst    | 获取运行状态和元数据                     |
| GET  | `/v1/runs/{id}/steps`     | analyst    | 每节点执行追踪                           |
| GET  | `/v1/runs/{id}/evidence`  | analyst    | 含评分和摘录的证据条目                   |
| GET  | `/v1/runs/{id}/report`    | analyst    | 最新报告草稿和审核状态                   |
| POST | `/v1/runs/{id}/review`    | reviewer   | 提交批准 / 拒绝 / 请求重跑（含部分续跑） |
| GET  | `/v1/runs/{id}/trace`     | analyst    | 时间线 + 续跑血缘 + reused_checkpoints   |
| GET  | `/v1/runs/{id}/llm-calls` | analyst    | 运行的 LLM 治理记录                      |
| GET  | `/v1/audit`               | admin      | 分页审计事件日志（可过滤）               |

默认**禁用**鉴权——未设置任何 API 密钥变量时所有端点均开放（本地开发 + 完整测试套件）。通过在 `.env` 中设置 `ANALYST_API_KEYS`、`REVIEWER_API_KEYS`、`ADMIN_API_KEYS` 启用。角色层级：`admin` ⊃ `reviewer` ⊃ `analyst`。

> **部分续跑**不是独立端点。使用 `POST /v1/runs/{id}/review`，携带 `action=request_rerun` + 可选的 `resume_from` + `operator_note`。

详见 [docs/security/security-and-permissions.md](docs/security/security-and-permissions.md)。

---

## LangGraph 工作流 —— 9 个节点

```
ingest_brief -> plan_research -> route_tools ->
gather_web_evidence -> gather_file_evidence -> merge_evidence ->
synthesize_findings -> draft_report -> apply_human_review -> END
```

| 节点                   | LLM / IO        | 输出模式         |
| ---------------------- | --------------- | ---------------- |
| `ingest_brief`         | 仅校验          | --               |
| `plan_research`        | `llm_call()`    | `PlanOutput`     |
| `route_tools`          | `llm_call()`    | `ToolPlanOutput` |
| `gather_web_evidence`  | `search_safe()` | --               |
| `gather_file_evidence` | `search_safe()` | --               |
| `merge_evidence`       | 确定性          | --               |
| `synthesize_findings`  | `llm_call()`    | `FindingsOutput` |
| `draft_report`         | `llm_call()`    | `ReportOutput`   |
| `apply_human_review`   | 仅启发式规则    | --               |

所有连接器调用均使用 `search_safe()`，强制执行 `CONNECTOR_TIMEOUT_SECONDS`（默认 10 秒）和 `CONNECTOR_MAX_RETRIES`（默认 2 次）重试。

### 连接器错误分类

| 类型              | 是否重试 | 来源                                              |
| ----------------- | -------- | ------------------------------------------------- |
| `timeout`         | 是       | `search_with_timeout` 中的 `asyncio.TimeoutError` |
| `transport_error` | 是       | 网络/HTTP 故障                                    |
| `schema_error`    | 否       | 响应格式错误或查询为空                            |
| `empty_result`    | 否       | 搜索成功但返回零条结果                            |

错误类型存储于 `state["tool_errors"][n]["kind"]`，并通过 `GET /v1/runs/{id}/trace` 响应暴露。

---

## 状态机

### 任务状态

```
PENDING --创建运行--> IN_PROGRESS
                            |
             +--------------+----------------+
             v              v                v
         COMPLETED        FAILED         CANCELLED
       (批准)            (拒绝)          (手动操作)
```

### 运行状态

```
QUEUED --Worker--> RUNNING --自动通过--> SUCCEEDED
                       |
                       +--HITL 触发--> NEEDS_REVIEW --批准--> SUCCEEDED
                       |                            --拒绝---> FAILED
                       |                            --request_rerun--> CANCELLED
                       +--出错-------> FAILED
```

---

## 部分续跑

可从检查点续跑，无需重新执行之前的阶段。每个检查点从父运行中继承其跳过节点应产生的产物。

| 检查点                | 跳过节点                         | 重新执行节点                                  | 继承的父运行数据                            |
| --------------------- | -------------------------------- | --------------------------------------------- | ------------------------------------------- |
| `plan_research`       | `ingest_brief`                   | 从 `plan_research` 起所有节点                 | 无                                          |
| `route_tools`         | `ingest_brief`, `plan_research`  | `route_tools` → 证据 → 综合 → 草稿            | `plan`                                      |
| `draft_report`        | 直至 `merge_evidence`（含）      | `synthesize_findings`, `draft_report`, review | `plan`, `tool_plan`, `evidence`             |
| `synthesize_findings` | 直至 `synthesize_findings`（含） | `draft_report`, `apply_human_review`          | `plan`, `tool_plan`, `evidence`, `findings` |

> **数据库中的步骤状态**：跳过的节点写入 `status=SKIPPED`（非 SUCCEEDED），便于查看每次运行中实际执行的阶段。`GET /v1/runs/{id}/trace` 端点暴露 `reused_checkpoints`——运行中被绕过的所有节点名称列表。

```bash
# 部分续跑通过审核端点触发，action=request_rerun
curl -X POST http://localhost:8010/v1/runs/<run_id>/review \
  -H "Content-Type: application/json" \
  -d '{"action":"request_rerun","reviewer":"operator","resume_from":"draft_report","operator_note":"Updated evidence available"}'
# -> 200，响应包含 new_run_id；新运行继承父运行的计划 + 证据
```

不存在单独的 `/resume` 端点。部分续跑始终通过 `POST /v1/runs/{id}/review` 提交，携带 `action=request_rerun` 和可选的 `resume_from` 检查点。前端审核标签页以下拉菜单形式与批准/拒绝按钮并排展示此功能。

---

## HITL 启发式规则

| 检查项     | 默认阈值           | 配置常量              |
| ---------- | ------------------ | --------------------- |
| 证据条目数 | >= 3 条            | `MIN_EVIDENCE_COUNT`  |
| 工具错误率 | < 50%              | `MAX_TOOL_ERROR_RATE` |
| 引用数量   | >= 2 个 `[N]` 标记 | `MIN_CITATION_COUNT`  |

任一检查触发时：`needs_review=True -> run.status=NEEDS_REVIEW`。操作员通过 `POST /v1/runs/{id}/review` 处理。

---

## LLM 治理

每次 LLM 节点调用记录以下信息：

| 字段                | 描述                                            |
| ------------------- | ----------------------------------------------- |
| `node_name`         | 发起调用的 LangGraph 节点                       |
| `model_name`        | 模型标识符或 "mock"                             |
| `prompt_version`    | 提示词工程追踪的版本标签                        |
| `temperature`       | 生成温度                                        |
| `max_tokens`        | 令牌预算                                        |
| `prompt_tokens`     | 估算的输入令牌数                                |
| `completion_tokens` | 输出令牌数                                      |
| `duration_ms`       | 挂钟延迟                                        |
| `error_type`        | None / timeout / schema_error / transport_error |

通过 `GET /v1/runs/{id}/llm-calls` 查询。

---

## 评估系统

13 个指标对 `tests/fixtures/eval_cases.json`（10 个用例）进行离线评分。5 个指标为硬失败级别，8 个为软警告级别。

详见 [docs/quality/eval-plan.md](docs/quality/eval-plan.md)。

---

## CI 流水线

```
推送至 main / PR
        |
        v
  test-offline（pytest tests/unit -q）
        |
   +----+----+
   v         v
test-         eval-
integration   regression
(pytest       (scripts/run_eval.py
  tests/ -q)    --compare)
```

| 任务               | 触发条件            | 命令                                                                                                                                                       |
| ------------------ | ------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `test-offline`     | 每次推送            | `pytest tests/unit -q --tb=short`                                                                                                                          |
| `test-integration` | test-offline 完成后 | `pytest tests/ -q --tb=short`                                                                                                                              |
| `eval-regression`  | test-offline 完成后 | 硬失败：`run_eval.py --compare --hard-fail-only --ci-annotate`（退出码 1）；软警告：`run_eval.py --compare --soft-warn-only --ci-annotate`（永远退出码 0） |

---

## 鉴权

默认禁用（本地开发 + 测试）。通过在 `.env` 中设置 API 密钥启用：

```bash
ADMIN_API_KEYS=key-a,key-b
REVIEWER_API_KEYS=key-c
ANALYST_API_KEYS=key-d
```

所有请求携带 `X-API-Key: <key>`。按角色强制执行鉴权：

- `analyst` —— 创建任务，读取所有数据
- `reviewer` —— analyst 所有操作 + 提交审核 + 部分续跑
- `admin` —— 以上所有操作 + 审计日志
