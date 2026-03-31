# API 契约

基础 URL：`http://localhost:8010`
所有请求/响应体均为 JSON（`Content-Type: application/json`）。

默认禁用鉴权（本地开发 + 测试模式）。启用后，请传递 `X-API-Key: <key>`。详见 `docs/security/security-and-permissions.md`。

---

## 状态机

所有实体状态转换均由 `apps/api/state_machine.py` 统一管理。

### 任务状态

```
PENDING --创建运行--> IN_PROGRESS
                            |
        +-------------------+--------------------+
        v                   v                    v
    COMPLETED             FAILED             CANCELLED
  (审核：批准)          (审核：拒绝)          (手动操作)
```

| 状态          | 含义                                     |
| ------------- | ---------------------------------------- |
| `PENDING`     | 任务已创建，尚未启动运行                  |
| `IN_PROGRESS` | 至少有一个运行处于活动状态或等待审核      |
| `COMPLETED`   | 最新运行已批准或自动成功                  |
| `FAILED`      | 最新运行被操作员拒绝                      |
| `CANCELLED`   | 已手动取消                               |

### 运行状态

```
QUEUED --Worker--> RUNNING --自动通过--> SUCCEEDED
                       |
           +-----------+-------------------+
           |                               |
    HITL 启发式规则触发             未处理异常
           |                               |
           v                               v
     NEEDS_REVIEW                       FAILED
           |
    +------+------+-----------+
    v             v           v
 approve       reject   request_rerun
    |             |           |
    v             v           v
SUCCEEDED      FAILED     CANCELLED
                        (创建新运行)
```

| 状态           | 含义                                     |
| -------------- | ---------------------------------------- |
| `QUEUED`       | 任务已创建，Worker 尚未启动               |
| `RUNNING`      | Worker 正在执行 LangGraph 工作流          |
| `NEEDS_REVIEW` | HITL 启发式规则已触发，等待操作员决策     |
| `SUCCEEDED`    | 运行已完成（可选：已批准）               |
| `FAILED`       | 运行失败或被操作员拒绝                   |
| `CANCELLED`    | 已被新的重跑替换                         |

### 草稿状态（ReportDraft）

```
DRAFT --批准--> APPROVED
DRAFT --拒绝--> REJECTED
```

### 审核操作 -> 状态转换

| 操作            | 允许的初始状态         | run ->    | draft ->  | task ->     |
| --------------- | ---------------------- | --------- | --------- | ----------- |
| `approve`       | NEEDS_REVIEW           | SUCCEEDED | APPROVED  | COMPLETED   |
| `reject`        | NEEDS_REVIEW           | FAILED    | REJECTED  | FAILED      |
| `request_rerun` | NEEDS_REVIEW, FAILED   | CANCELLED | 不变      | IN_PROGRESS |

当操作不允许在当前状态执行时，返回 409 Conflict + `"error": "INVALID_STATE"`。

---

## 端点

### GET /healthz

存活探针，无需鉴权。

**响应 200**

```json
{ "status": "ok", "service": "research-ops-agent" }
```

---

### POST /v1/tasks

创建研究任务。

**请求体**

| 字段           | 类型   | 必填 | 约束                                        |
| -------------- | ------ | ---- | ------------------------------------------- |
| `title`        | string | 是   | 1–500 字符                                  |
| `brief`        | string | 是   | 1–10 000 字符                               |
| `priority`     | string | 否   | LOW \| MEDIUM \| HIGH \| URGENT（默认 MEDIUM） |
| `requested_by` | string | 否   | 最多 256 字符                               |

额外字段将被拒绝，返回 422。

**响应 201** — TaskResponse

```json
{
  "id": "uuid",
  "title": "Cloud storage market",
  "brief": "Analyse the cloud storage market in 2024.",
  "status": "PENDING",
  "priority": "MEDIUM",
  "requested_by": null,
  "created_at": "2026-03-31T00:00:00Z",
  "updated_at": "2026-03-31T00:00:00Z"
}
```

---

### GET /v1/tasks

列出任务，按最新优先排序。

**查询参数**：`offset`（默认 0），`limit`（默认 25，最大 100）

**响应 200** — TaskListResponse

```json
{ "items": [...], "total": 42, "offset": 0, "limit": 25 }
```

同时返回 `X-Total-Count` 响应头。

---

### GET /v1/tasks/{task_id}

**响应 200** — TaskResponse
**错误 404** — `{ "error": "NOT_FOUND" }`

---

### GET /v1/tasks/{task_id}/runs

列出任务的所有运行记录。

**响应 200** — `list[RunResponse]`

---

### POST /v1/tasks/{task_id}/runs

将后台研究运行加入队列。立即返回 `QUEUED` 状态。Worker 异步驱动执行。轮询 `GET /v1/runs/{id}` 查看状态。

**响应 202** — RunResponse

```json
{
  "id": "uuid",
  "task_id": "uuid",
  "status": "QUEUED",
  "current_step": null,
  "planner_version": "v0",
  "prompt_version": "v0",
  "resume_from": null,
  "parent_run_id": null,
  "started_at": null,
  "finished_at": null,
  "last_error": null,
  "created_at": "2026-03-31T00:00:00Z"
}
```

**错误 404** — 任务未找到

---

### GET /v1/runs/{run_id}

**响应 200** — RunResponse（反映 Worker 实时进度）

---

### GET /v1/runs/{run_id}/steps

按节点的执行追踪记录。每条记录对应一个 LangGraph 节点。步骤由 Worker 在每个节点完成后实时写入。

**响应 200** — `list[StepResponse]`

```json
[
  {
    "id": "uuid",
    "run_id": "uuid",
    "step_name": "plan_research",
    "status": "SUCCEEDED",
    "started_at": "...",
    "finished_at": "...",
    "input_summary": "brief_len=151",
    "output_summary": "Generated 5 research questions",
    "error": null
  }
]
```

步骤名称：`ingest_brief`、`plan_research`、`route_tools`、`gather_web_evidence`、`gather_file_evidence`、`merge_evidence`、`synthesize_findings`、`draft_report`、`apply_human_review`

---

### GET /v1/runs/{run_id}/evidence

运行期间采集的证据条目。

**响应 200** — `list[EvidenceItemResponse]`

```json
[
  {
    "id": "uuid",
    "run_id": "uuid",
    "source_type": "web_search",
    "source_uri": "https://...",
    "title": "Cloud Storage Market Overview 2024",
    "excerpt": "Analysis reveals significant growth trends...",
    "score": 0.92,
    "domain": "research-insights.example.com",
    "metadata": {}
  }
]
```

---

### GET /v1/runs/{run_id}/report

运行的最新报告草稿。

**响应 200** — ReportDraftResponse

```json
{
  "id": "uuid",
  "run_id": "uuid",
  "content": "# Research Report\n\n...",
  "status": "DRAFT",
  "version": 1,
  "created_at": "..."
}
```

---

### POST /v1/runs/{run_id}/review

提交审核决策。需要 `reviewer` 角色。

**请求体**

| 字段       | 类型   | 必填 | 取值                                    |
| ---------- | ------ | ---- | --------------------------------------- |
| `action`   | string | 是   | `approve` \| `reject` \| `request_rerun` |
| `reviewer` | string | 是   | 用于审计追踪的标识符                    |
| `notes`    | string | 否   | 操作员备注                              |

**响应 200**

```json
{
  "run_id": "uuid",
  "action": "approve",
  "reviewer": "alice",
  "new_run_id": null
}
```

`action` 为 `request_rerun` 时设置 `new_run_id`。

**错误**：

- 404 — 运行未找到
- 409 — 运行不在 NEEDS_REVIEW 状态（`request_rerun` 还允许 FAILED）

---

### GET /v1/runs/{run_id}/trace

按时间顺序的执行时间线，综合步骤、证据、审核决策及 LLM 调用治理信息。单次调用即可获取完整运行可观测性数据。

**响应 200**

```json
{
  "run_id": "uuid",
  "status": "SUCCEEDED",
  "resume_from": null,
  "parent_run_id": null,
  "operator_note": null,
  "review_reasons": [],
  "tool_errors": [
    {"connector": "web_search", "error": "...", "query": "...", "kind": "timeout", "retry_count": 2}
  ],
  "reused_checkpoints": [],
  "llm_calls": [
    {
      "node_name": "plan_research",
      "model_name": "mock",
      "prompt_version": "v1",
      "temperature": 0.0,
      "max_tokens": 512,
      "prompt_tokens": 22,
      "completion_tokens": 45,
      "duration_ms": 0.4,
      "error_type": null,
      "ts": "2026-03-31T00:00:00Z"
    }
  ],
  "timeline": [
    {"type": "step", "ts": "...", "step_name": "plan_research", "status": "SUCCEEDED", "detail": "Generated 5 questions", "connector_error_type": null, "connector_retry_count": 0},
    {"type": "evidence", "ts": "...", "title": "...", "source_uri": "...", "score": 0.92},
    {"type": "review", "ts": "...", "action": "approve", "reviewer": "alice", "notes": null},
    {"type": "llm_call", "ts": "...", "node_name": "plan_research", ...}
  ]
}
```

所有顶层字段始终存在（不适用时为空列表/null）。

---

### GET /v1/runs/{run_id}/llm-calls

运行中所有节点的 LLM 治理记录。

**响应 200** — `LlmCallsResponse`

```json
{
  "prompt_storage_enabled": false,
  "records": [
    {
      "id": "uuid",
      "run_id": "uuid",
      "node_name": "plan_research",
      "model_name": "mock",
      "prompt_version": "v1",
      "temperature": 0.0,
      "max_tokens": 512,
      "prompt_tokens": 22,
      "completion_tokens": 45,
      "duration_ms": 0.4,
      "error_type": null,
      "prompt_text": null,
      "completion_text": null,
      "created_at": "2026-03-31T00:00:00Z"
    }
  ]
}
```

`STORE_FULL_PROMPTS=false`（默认）时，`prompt_text` 和 `completion_text` 为 `null`。

---

### GET /v1/audit

过滤后的审计事件日志。需要 `admin` 角色。

**查询参数**：`task_id`、`run_id`、`event_type`（对应 `action` 字段）、`limit`（默认 100，最大 500）

**响应 200** — `list[AuditEventResponse]`

```json
[
  {
    "id": "uuid",
    "task_id": "uuid",
    "run_id": "uuid",
    "actor": "worker",
    "action": "run_status_change",
    "payload_json": "{\"from\": \"RUNNING\", \"to\": \"SUCCEEDED\"}",
    "created_at": "2026-03-31T00:00:00Z"
  }
]
```

结果按最新优先排序。无分页包装器——使用 `limit` 控制返回数量。

---

## 错误规则

| 状态码 | 条件                           |
| ------ | ------------------------------ |
| 201    | 资源已同步创建                 |
| 202    | 任务已入队；执行异步进行       |
| 400    | 请求格式错误（JSON 解析失败）  |
| 401    | 缺少或未知 API 密钥            |
| 403    | 密钥权限不足                   |
| 404    | 资源未找到                     |
| 409    | 无效状态转换                   |
| 422    | Pydantic 校验失败              |

运行失败通过 `run.status = FAILED` + `run.last_error` 表示，而非 HTTP 传输错误。堆栈跟踪永远不会返回给客户端。
