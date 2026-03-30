# Support Ops Agent — API 契约

**版本：** v1  
**Base URL：** `http://localhost:8000/api/v1`  
**日期：** 2026-03-29  
**认证：** `X-API-Key: <key>` header（所有接口必须，除 `/health`）  
**内容类型：** `application/json`（文件上传接口除外）

---

## 一、全局约定

### 1.1 认证与角色

| Header                      | 说明                                           |
| --------------------------- | ---------------------------------------------- |
| `X-API-Key: <operator-key>` | operator 角色，可读写 tickets、reviews、traces |
| `X-API-Key: <admin-key>`    | admin 角色，附加权限：knowledge 管理、settings |

未传 key → `403 Forbidden`  
key 无效 → `401 Unauthorized`  
权限不足 → `403 Forbidden`

### 1.2 通用错误格式

```json
{
  "error": "INVALID_TRANSITION",
  "message": "Ticket TK-042 cannot transition from RESOLVED to APPROVED",
  "trace_id": "3f7a1b2c-..."
}
```

| `error` 码                | HTTP 状态 | 触发场景                           |
| ------------------------- | --------- | ---------------------------------- |
| `NOT_FOUND`               | 404       | 资源不存在                         |
| `INVALID_TRANSITION`      | 400       | 状态机非法转换                     |
| `CONCURRENT_MODIFICATION` | 409       | 乐观锁冲突（version 不匹配）       |
| `CONFLICT`                | 409       | 幂等 key 重复 / pipeline 已在运行  |
| `FORBIDDEN`               | 403       | 权限不足                           |
| `UNAUTHORIZED`            | 401       | API key 无效                       |
| `VALIDATION_ERROR`        | 422       | 请求体字段校验失败（FastAPI 默认） |
| `PIPELINE_ERROR`          | 500       | Agent pipeline 执行异常            |
| `INTERNAL_ERROR`          | 500       | 未预期错误                         |

### 1.3 分页

所有列表接口支持：

| 参数     | 类型 | 默认 | 最大 | 说明     |
| -------- | ---- | ---- | ---- | -------- |
| `limit`  | int  | 25   | 200  | 每页条数 |
| `offset` | int  | 0    | —    | 偏移量   |

响应 Header：

```
X-Total-Count: 142
```

### 1.4 乐观锁

涉及状态变更的 POST 接口（reviews、assign、close）需要传 `version` 字段：

```json
{ "version": 3, ...other_fields }
```

若 version 与 DB 不匹配，返回 `409 CONCURRENT_MODIFICATION`：

```json
{
  "error": "CONCURRENT_MODIFICATION",
  "message": "Ticket was modified by another request. Current version: 4",
  "current_version": 4
}
```

### 1.5 Trace ID

每个响应都包含：

```
X-Trace-ID: 3f7a1b2c-4d5e-6f7a-8b9c-0d1e2f3a4b5c
```

客户端可在请求中传入自定义 trace id：

```
X-Trace-ID: your-custom-trace-id
```

---

## 二、Tickets

---

### `POST /tickets`

**描述：** 创建新工单。同步返回 ticket，异步触发 Agent pipeline（需额外调用 POST /tickets/{id}/agent/runs）。

**权限：** operator / admin

**请求体：**

```json
{
  "subject": "Cannot login to my account",
  "body": "I've been trying to login for 2 days. The reset email never arrives.",
  "customer_email": "user@example.com",
  "idempotency_key": "client-generated-uuid-optional"
}
```

| 字段              | 类型   | 必须 | 校验                                |
| ----------------- | ------ | ---- | ----------------------------------- |
| `subject`         | string | ✓    | 1-500 字符                          |
| `body`            | string | ✓    | 1-10000 字符                        |
| `customer_email`  | string | ✓    | 非空字符串即可（不强制 email 格式） |
| `idempotency_key` | string | —    | 传入时作为唯一 key，防止重复创建    |

**成功响应 `201 Created`：**

```json
{
  "id": "a1b2c3d4-...",
  "subject": "Cannot login to my account",
  "body": "I've been trying to login for 2 days...",
  "customer_email": "user@example.com",
  "status": "OPEN",
  "priority": null,
  "category": null,
  "confidence": null,
  "version": 0,
  "current_run_id": null,
  "escalation_reason": null,
  "escalated_to": null,
  "created_at": "2026-03-29T14:23:00Z",
  "updated_at": "2026-03-29T14:23:00Z",
  "resolved_at": null
}
```

**错误：**

- `409 CONFLICT`：`idempotency_key` 重复，返回已存在的 ticket（body 中附 `existing`）：
  ```json
  { "error": "CONFLICT", "message": "Ticket already exists", "existing": { ...ticket } }
  ```

---

### `GET /tickets`

**描述：** 工单队列列表。

**权限：** operator / admin

**Query 参数：**

| 参数          | 类型   | 说明                                                                             |
| ------------- | ------ | -------------------------------------------------------------------------------- |
| `status`      | string | 过滤单个状态                                                                     |
| `priority`    | string | 过滤优先级                                                                       |
| `category`    | string | 过滤分类                                                                         |
| `q`           | string | 全文搜索 subject + customer_email（LIKE）                                        |
| `assigned_to` | string | 过滤指派人（user id）                                                            |
| `sort`        | string | `created_at_desc`（默认）/ `created_at_asc` / `priority_desc` / `confidence_asc` |
| `limit`       | int    | 默认 25，最大 200                                                                |
| `offset`      | int    | 默认 0                                                                           |

**成功响应 `200 OK`：**

```json
[
  {
    "id": "a1b2c3d4-...",
    "subject": "Cannot login to my account",
    "customer_email": "user@example.com",
    "status": "PENDING_REVIEW",
    "priority": "HIGH",
    "category": "account",
    "confidence": 0.54,
    "version": 2,
    "assigned_to": null,
    "created_at": "2026-03-29T14:23:00Z",
    "updated_at": "2026-03-29T14:25:10Z"
  }
]
```

Response Header: `X-Total-Count: 47`

---

### `GET /tickets/{ticket_id}`

**描述：** 获取单张工单完整信息，包含当前草稿。

**权限：** operator / admin

**成功响应 `200 OK`：**

```json
{
  "id": "a1b2c3d4-...",
  "subject": "Cannot login to my account",
  "body": "I've been trying to login for 2 days...",
  "customer_email": "user@example.com",
  "status": "PENDING_REVIEW",
  "priority": "HIGH",
  "category": "account",
  "confidence": 0.54,
  "version": 2,
  "current_run_id": "run-uuid-...",
  "current_draft": {
    "id": "draft-uuid-...",
    "content": "Thank you for reaching out...",
    "kb_sources": [
      { "source": "account-reset", "chunk_index": 0, "similarity": 0.87 },
      { "source": "billing-faq", "chunk_index": 2, "similarity": 0.71 }
    ],
    "created_at": "2026-03-29T14:25:05Z"
  },
  "assigned_to": {
    "user_id": "user-uuid-...",
    "display_name": "Alex Chen"
  },
  "escalation_reason": null,
  "escalated_to": null,
  "created_at": "2026-03-29T14:23:00Z",
  "updated_at": "2026-03-29T14:25:10Z",
  "resolved_at": null
}
```

**错误：**

- `404 NOT_FOUND`：ticket 不存在

---

### `POST /tickets/{ticket_id}/messages`

**描述：** 为工单添加一条消息（客服手动回复，非草稿审批流程）。

**权限：** operator / admin

**请求体：**

```json
{
  "body": "We have escalated your case to our billing team.",
  "direction": "outbound"
}
```

| 字段        | 类型   | 必须 | 说明                   |
| ----------- | ------ | ---- | ---------------------- |
| `body`      | string | ✓    | 消息正文               |
| `direction` | string | ✓    | `inbound` / `outbound` |

**成功响应 `201 Created`：**

```json
{
  "id": "msg-uuid-...",
  "ticket_id": "a1b2c3d4-...",
  "direction": "outbound",
  "body": "We have escalated your case...",
  "sender": "operator:a3b4xxxx",
  "source": "api",
  "sent_at": "2026-03-29T14:30:00Z"
}
```

---

### `GET /tickets/{ticket_id}/messages`

**描述：** 获取工单的消息历史。

**权限：** operator / admin

**成功响应 `200 OK`：**

```json
[
  {
    "id": "msg-uuid-...",
    "direction": "inbound",
    "body": "I've been trying to login for 2 days...",
    "sender": "user@example.com",
    "source": "api",
    "sent_at": "2026-03-29T14:23:00Z"
  }
]
```

---

## 三、Agent Runs

---

### `POST /tickets/{ticket_id}/agent/runs`

**描述：** 触发 Agent pipeline。同步创建 run 记录（status=QUEUED），异步执行，立即返回 run_id。前端通过轮询 `GET /tickets/{id}` 的 status 字段判断完成。

**权限：** operator / admin

**请求体（可选）：**

```json
{
  "trigger_reason": "retry"
}
```

| 字段             | 类型   | 默认        | 说明                           |
| ---------------- | ------ | ----------- | ------------------------------ |
| `trigger_reason` | string | `"initial"` | `initial` / `retry` / `manual` |

**成功响应 `202 Accepted`：**

```json
{
  "run_id": "run-uuid-...",
  "ticket_id": "a1b2c3d4-...",
  "status": "QUEUED",
  "created_at": "2026-03-29T14:24:00Z"
}
```

**错误：**

- `409 CONFLICT`：ticket 已有进行中的 run（status = QUEUED 或 RUNNING）：
  ```json
  {
    "error": "CONFLICT",
    "message": "A pipeline run is already in progress",
    "existing_run_id": "run-uuid-..."
  }
  ```
- `400 INVALID_TRANSITION`：ticket 状态不允许触发 run（如 RESOLVED）

---

### `GET /tickets/{ticket_id}/agent/runs`

**描述：** 获取工单的所有 pipeline run 历史。

**权限：** operator / admin

**成功响应 `200 OK`：**

```json
[
  {
    "id": "run-uuid-...",
    "status": "COMPLETED",
    "trigger_reason": "initial",
    "triggered_by": "operator:a3b4xxxx",
    "started_at": "2026-03-29T14:24:01Z",
    "completed_at": "2026-03-29T14:24:04Z",
    "duration_ms": 3210,
    "llm_model": "qwen-plus",
    "total_prompt_tokens": 1204,
    "total_completion_tokens": 184,
    "error_message": null,
    "created_at": "2026-03-29T14:24:00Z"
  }
]
```

---

### `GET /traces/{ticket_id}`

**描述：** 获取工单最新 run 的完整逐节点 trace，用于 Trace Viewer 页面。

**权限：** operator / admin

**成功响应 `200 OK`：**

```json
{
  "ticket_id": "a1b2c3d4-...",
  "run_id": "run-uuid-...",
  "status": "COMPLETED",
  "duration_ms": 3210,
  "steps": [
    {
      "id": "step-uuid-...",
      "node_name": "classify",
      "sequence_order": 0,
      "started_at": "2026-03-29T14:24:01Z",
      "duration_ms": 1424,
      "input_data": {
        "subject": "Cannot login to my account",
        "body_preview": "I've been trying to login..."
      },
      "output_data": {
        "category": "account",
        "priority": "HIGH",
        "confidence": 0.54
      },
      "llm_model": "qwen-plus",
      "prompt_tokens": 312,
      "completion_tokens": 28,
      "error_message": null
    },
    {
      "node_name": "retrieve",
      "sequence_order": 1,
      "duration_ms": 312,
      "output_data": {
        "chunks_retrieved": 3,
        "sources": ["account-reset", "billing-faq"]
      }
    },
    {
      "node_name": "draft",
      "sequence_order": 2,
      "duration_ms": 1289,
      "output_data": {
        "draft_preview": "Thank you for reaching out...",
        "char_count": 312
      },
      "llm_model": "qwen-plus",
      "prompt_tokens": 892,
      "completion_tokens": 156
    },
    {
      "node_name": "hitl_gate",
      "sequence_order": 3,
      "duration_ms": 0,
      "output_data": {
        "confidence": 0.54,
        "threshold": 0.75,
        "decision": "PENDING_REVIEW",
        "hitl_triggered": true
      }
    }
  ]
}
```

---

## 四、Reviews（HITL 操作）

---

### `POST /tickets/{ticket_id}/reviews`

**描述：** 操作员提交审阅决策（approve / escalate / reject）。

**权限：** operator / admin

**请求体 — Approve：**

```json
{
  "action": "approve",
  "final_reply": "Thank you for contacting us. To reset your password, please...",
  "version": 2
}
```

**请求体 — Escalate：**

```json
{
  "action": "escalate",
  "escalate_to": "legal-team",
  "escalate_reason": "Contract dispute requiring legal review",
  "version": 2
}
```

**请求体 — Reject：**

```json
{
  "action": "reject",
  "reject_reason": "Draft is completely wrong, needs manual handling",
  "version": 2
}
```

| 字段              | 类型   | 必须            | 说明                              |
| ----------------- | ------ | --------------- | --------------------------------- |
| `action`          | string | ✓               | `approve` / `escalate` / `reject` |
| `final_reply`     | string | approve 时必须  | 最终发送的回复文本                |
| `escalate_to`     | string | —               | 升级目标（团队或人员名称）        |
| `escalate_reason` | string | escalate 时必须 | 升级原因                          |
| `reject_reason`   | string | reject 时必须   | 拒绝原因                          |
| `version`         | int    | ✓               | 乐观锁版本号                      |

**前提条件：** ticket.status 必须为 `PENDING_REVIEW` 或 `AUTO_DRAFT`，否则返回 `400 INVALID_TRANSITION`

**成功响应 `201 Created`：**

```json
{
  "id": "review-uuid-...",
  "ticket_id": "a1b2c3d4-...",
  "action": "approve",
  "reviewer_actor": "operator:a3b4xxxx",
  "was_edited": true,
  "reviewed_at": "2026-03-29T14:32:00Z",
  "ticket": {
    "id": "a1b2c3d4-...",
    "status": "APPROVED",
    "version": 3
  }
}
```

**错误：**

- `400 INVALID_TRANSITION`：状态不可 review
- `409 CONCURRENT_MODIFICATION`：version 不匹配

---

### `POST /tickets/{ticket_id}/resolve`

**描述：** 将已审批的工单标记为已解决。

**权限：** operator / admin

**请求体：**

```json
{
  "version": 3
}
```

**前提条件：** ticket.status 必须为 `APPROVED`

**成功响应 `200 OK`：**

```json
{
  "id": "a1b2c3d4-...",
  "status": "RESOLVED",
  "version": 4,
  "resolved_at": "2026-03-29T14:35:00Z"
}
```

---

### `GET /tickets/{ticket_id}/reviews`

**描述：** 获取工单的审阅历史。

**权限：** operator / admin

**成功响应 `200 OK`：**

```json
[
  {
    "id": "review-uuid-...",
    "action": "approve",
    "reviewer_actor": "operator:a3b4xxxx",
    "final_reply": "Thank you for contacting us...",
    "was_edited": true,
    "reviewed_at": "2026-03-29T14:32:00Z"
  }
]
```

---

## 五、Assignments

---

### `POST /tickets/{ticket_id}/assignments`

**描述：** 将工单分配给操作员（或取消分配）。

**权限：** operator / admin

**请求体：**

```json
{
  "assignee_id": "user-uuid-...",
  "version": 2
}
```

传 `assignee_id: null` = 取消分配。

**成功响应 `201 Created`：**

```json
{
  "id": "assignment-uuid-...",
  "ticket_id": "a1b2c3d4-...",
  "assignee_id": "user-uuid-...",
  "assignee_label": "Alex Chen",
  "assigned_by": "operator:a3b4xxxx",
  "assigned_at": "2026-03-29T14:28:00Z"
}
```

---

### `GET /tickets/{ticket_id}/assignments`

**描述：** 获取工单的分配历史。

**权限：** operator / admin

**成功响应 `200 OK`：**

```json
[
  {
    "id": "assignment-uuid-...",
    "assignee_id": "user-uuid-...",
    "assignee_label": "Alex Chen",
    "assigned_by": "operator:a3b4xxxx",
    "assigned_at": "2026-03-29T14:28:00Z",
    "unassigned_at": null,
    "is_current": true
  }
]
```

---

## 六、Audit

---

### `GET /audit/{ticket_id}`

**描述：** 获取工单的完整审计事件流（时间线）。

**权限：** operator / admin

**成功响应 `200 OK`：**

```json
[
  {
    "id": "event-uuid-...",
    "ticket_id": "a1b2c3d4-...",
    "trace_id": "3f7a1b2c-...",
    "actor": "operator:a3b4xxxx",
    "action": "review.approved",
    "from_status": "PENDING_REVIEW",
    "to_status": "APPROVED",
    "detail": {
      "edited": true,
      "draft_id": "draft-uuid-..."
    },
    "created_at": "2026-03-29T14:32:00Z"
  },
  {
    "actor": "agent",
    "action": "agent.pipeline_complete",
    "from_status": "CLASSIFYING",
    "to_status": "PENDING_REVIEW",
    "detail": {
      "run_id": "run-uuid-...",
      "confidence": 0.54,
      "category": "account",
      "duration_ms": 3210
    },
    "created_at": "2026-03-29T14:25:10Z"
  },
  {
    "actor": "operator:a3b4xxxx",
    "action": "ticket.created",
    "from_status": null,
    "to_status": "OPEN",
    "detail": null,
    "created_at": "2026-03-29T14:23:00Z"
  }
]
```

**注：** 按 `created_at DESC` 返回（最新在前，与 UI 时间线一致）

---

## 七、Knowledge

---

### `GET /knowledge/sources`

**描述：** 获取所有 KB 文档来源列表。

**权限：** operator / admin

**成功响应 `200 OK`：**

```json
[
  {
    "id": "source-uuid-...",
    "name": "billing-faq",
    "source_type": "file",
    "description": "Billing and payment frequently asked questions",
    "chunk_count": 12,
    "is_active": true,
    "last_indexed_at": "2026-03-27T10:00:00Z",
    "created_at": "2026-03-27T10:00:00Z"
  }
]
```

---

### `POST /knowledge/sources`

**描述：** 上传新 KB 文档并异步触发 ingest。

**权限：** admin

**请求类型：** `multipart/form-data`

| 字段          | 类型   | 必须 | 说明                               |
| ------------- | ------ | ---- | ---------------------------------- |
| `file`        | File   | ✓    | `.md` 或 `.txt` 文件，最大 1MB     |
| `name`        | string | ✓    | source 唯一名称（字母数字和 `-_`） |
| `description` | string | —    | 可选描述                           |

**成功响应 `202 Accepted`：**

```json
{
  "id": "source-uuid-...",
  "name": "technical-troubleshooting",
  "status": "INDEXING",
  "message": "Document received. Indexing in background, check last_indexed_at to confirm completion."
}
```

---

### `DELETE /knowledge/sources/{source_id}`

**描述：** 删除 KB 文档来源，同步从 ChromaDB 删除所有相关 chunks。

**权限：** admin

**成功响应 `204 No Content`**

**注：** 删除前检查是否有 ticket 的 draft 引用此 source（只 warn，不 block）

---

### `POST /knowledge/reindex`

**描述：** 全量重建 ChromaDB 索引（清空并重新导入所有 active sources）。

**权限：** admin

**成功响应 `202 Accepted`：**

```json
{
  "job_id": "reindex-uuid-...",
  "status": "RUNNING",
  "started_at": "2026-03-29T15:00:00Z",
  "message": "Reindex started. All sources will be re-ingested."
}
```

**错误：**

- `409 CONFLICT`：已有 reindex 在进行中

---

### `GET /knowledge/sources/{source_id}/chunks`

**描述：** 获取指定文档的所有 chunks（用于 Console Preview）。

**权限：** operator / admin

**Query 参数：** `limit=20, offset=0`

**成功响应 `200 OK`：**

```json
[
  {
    "id": "chunk-uuid-...",
    "chunk_index": 0,
    "content": "Refunds are processed within 5-7 business days...",
    "metadata": { "source": "billing-faq", "page": 1 }
  }
]
```

---

## 八、Eval（Phase 4）

---

### `GET /eval/summary`

**描述：** 返回聚合的 pipeline 质量指标（基于 `eval_results` 表）。

**权限：** manager / admin

**Query 参数：**

| 参数        | 类型                    | 说明     |
| ----------- | ----------------------- | -------- |
| `from_date` | ISO datetime (optional) | 起始时间 |
| `to_date`   | ISO datetime (optional) | 截止时间 |

**成功响应 `200 OK`：**

```json
{
  "total": 430,
  "hitl_rate": 0.34,
  "avg_confidence": 0.78,
  "avg_chunks": 3.2,
  "by_category": {
    "billing": 180,
    "technical": 95,
    "account": 88,
    "general": 67
  },
  "by_retrieval_quality": {
    "good": 280,
    "acceptable": 110,
    "poor": 30,
    "empty": 10
  },
  "by_draft_type": {
    "llm": 360,
    "template": 50,
    "stub": 20
  },
  "by_hitl_reason": {
    "low_confidence": 95,
    "risk_flag": 42,
    "policy_flag": 15
  },
  "by_operator_action": {
    "approve": 98,
    "escalate": 28,
    "reject": 26
  }
}
```

**错误：**

- `401 UNAUTHORIZED`：缺少或无效 API Key
- `403 FORBIDDEN`：operator / reviewer 角色无权访问

---

## 九、Admin（Phase 4）

---

### `GET /admin/settings`

**描述：** 返回当前运行时配置。**不持久化**（重启后恢复默认值）。

**权限：** admin

**成功响应 `200 OK`：**

```json
{
  "hitl_confidence_threshold": 0.75,
  "query_rewrite_max_attempts": 2,
  "kb_retrieval_n_results": 5,
  "llm_model": "qwen-plus",
  "debug": false
}
```

---

### `PATCH /admin/settings`

**描述：** 热更新运行时配置，立即生效。重启后恢复默认值（MVP 行为，生产环境应持久化到 DB）。

**权限：** admin

**请求体（所有字段可选，只更新提供的字段）：**

```json
{
  "hitl_confidence_threshold": 0.8,
  "query_rewrite_max_attempts": 3,
  "kb_retrieval_n_results": 8,
  "debug": true
}
```

| 字段                         | 类型  | 约束      |
| ---------------------------- | ----- | --------- |
| `hitl_confidence_threshold`  | float | 0.0 – 1.0 |
| `query_rewrite_max_attempts` | int   | 1 – 10    |
| `kb_retrieval_n_results`     | int   | 1 – 20    |
| `debug`                      | bool  | —         |

**成功响应 `200 OK`：**

```json
{
  "updated": {
    "hitl_confidence_threshold": 0.8
  },
  "current": {
    "hitl_confidence_threshold": 0.8,
    "query_rewrite_max_attempts": 2,
    "kb_retrieval_n_results": 5,
    "llm_model": "qwen-plus",
    "debug": false
  }
}
```

**错误：**

- `422 UNPROCESSABLE_ENTITY`：字段值超出约束范围
- `403 FORBIDDEN`：非 admin 角色

---

## 十、Audit Query（Phase 4）

---

### `GET /audit`

**描述：** 带过滤器的全局审计日志查询（跨所有工单）。与 `GET /audit/{ticket_id}` 区别：此为全局查询，支持多维过滤和分页。

**权限：** manager / admin

**Query 参数：**

| 参数        | 类型                      | 说明                                  |
| ----------- | ------------------------- | ------------------------------------- |
| `ticket_id` | string (optional)         | 按指定工单过滤                        |
| `actor`     | string (optional)         | 按操作员过滤（如 `operator:a3b4`）    |
| `action`    | string (optional)         | 按事件类型过滤（如 `TICKET_CREATED`） |
| `from_date` | ISO datetime (optional)   | 起始时间                              |
| `to_date`   | ISO datetime (optional)   | 截止时间                              |
| `offset`    | int (default 0)           | 分页偏移                              |
| `limit`     | int (default 50, max 500) | 每页数量                              |

**成功响应 `200 OK`：**

```json
{
  "items": [
    {
      "id": "evt-uuid-...",
      "ticket_id": "t-uuid-...",
      "actor": "operator:a3b4",
      "action": "REVIEW_APPROVED",
      "detail": {
        "review_id": "rev-uuid-...",
        "was_edited": true,
        "edit_distance": 23
      },
      "created_at": "2026-03-29T14:35:22Z"
    }
  ],
  "total": 1840,
  "offset": 0,
  "limit": 50
}
```

**注：** 按 `created_at DESC` 排序，最新事件在前。`detail` 字段已自动从 JSON 字符串解析为对象。

**错误：**

- `401 UNAUTHORIZED`：缺少或无效 API Key
- `403 FORBIDDEN`：operator / reviewer 角色无权访问
  "content": "Refund requests must be submitted within 14 days of purchase...",
  "char_count": 312
  }
  ]

````

---

## 八、Evaluation

---

### `GET /eval/summary`

**描述：** 获取系统级 eval 汇总指标。

**权限：** operator / admin（manager 及以上可见，MVP 不做分级，全员可见）

**Query 参数：**

| 参数   | 类型 | 默认 | 说明               |
| ------ | ---- | ---- | ------------------ |
| `days` | int  | 7    | 统计时间窗口（天） |

**成功响应 `200 OK`：**

```json
{
  "period_days": 7,
  "total_processed": 142,
  "hitl_rate": 0.38,
  "hitl_reason_breakdown": {
    "low_confidence": 0.31,
    "error": 0.07
  },
  "avg_confidence": 0.812,
  "confidence_distribution": {
    "0.0_0.5": 0.08,
    "0.5_0.75": 0.3,
    "0.75_1.0": 0.62
  },
  "edit_rate": 0.22,
  "avg_edit_distance": 47,
  "escalation_rate": 0.08,
  "hitl_by_category": {
    "billing": 0.28,
    "account": 0.45,
    "technical": 0.61,
    "shipping": 0.22,
    "general": 0.55
  },
  "avg_pipeline_duration_ms": 3210,
  "avg_review_response_time_minutes": 18.5
}
````

---

### `GET /eval/runs`

**描述：** 获取 eval_runs 明细列表（用于 Console 表格）。

**权限：** operator / admin

**Query 参数：** `limit=100, offset=0, days=7, category=<str>`

**成功响应 `200 OK`：**

```json
[
  {
    "id": "eval-uuid-...",
    "ticket_id": "a1b2c3d4-...",
    "run_id": "run-uuid-...",
    "predicted_category": "account",
    "predicted_priority": "HIGH",
    "confidence": 0.54,
    "hitl_triggered": true,
    "hitl_reason": "low_confidence",
    "kb_chunks_retrieved": 3,
    "operator_action": "approve",
    "operator_edited": true,
    "edit_distance": 89,
    "reviewed_at": "2026-03-29T14:32:00Z",
    "created_at": "2026-03-29T14:25:10Z"
  }
]
```

---

## 九、Admin & Settings

---

### `GET /health`

**描述：** 系统健康检查，不需要认证。

**成功响应 `200 OK`：**

```json
{
  "status": "ok",
  "version": "0.1.0",
  "database": "ok",
  "chromadb": "ok",
  "timestamp": "2026-03-29T15:00:00Z"
}
```

若任一依赖不可用：`503 Service Unavailable`，对应字段值改为 `"error"`。

---

### `GET /admin/settings`

**描述：** 获取当前系统配置。

**权限：** admin

**成功响应 `200 OK`：**

```json
{
  "hitl_confidence_threshold": 0.75,
  "default_model": "qwen-plus",
  "embedding_model": "text-embedding-v1",
  "kb_chunk_size": 400,
  "kb_chunk_overlap": 50
}
```

---

### `PATCH /admin/settings`

**描述：** 修改系统配置（仅允许修改运行时可调参数）。

**权限：** admin

**请求体（所有字段可选，只传要修改的）：**

```json
{
  "hitl_confidence_threshold": 0.7
}
```

**成功响应 `200 OK`：** 返回更新后的完整 settings 对象

**注：** 修改 threshold 会写一条 `knowledge.settings_changed` audit event（ticket_id 为 `"system"`）

---

### `GET /admin/users`

**描述：** 获取用户列表（用于 assignment 下拉）。

**权限：** operator / admin（只读，不需要 admin）

**成功响应 `200 OK`：**

```json
[
  {
    "id": "user-uuid-...",
    "display_name": "Alex Chen",
    "email": "alex@company.com",
    "role": "operator",
    "is_active": true
  }
]
```

---

## 十、API 端点总览

```
认证
──────────────────────────────────────────────────────────
  所有接口           X-API-Key header（除 GET /health）

Tickets
──────────────────────────────────────────────────────────
  POST   /tickets                           创建工单
  GET    /tickets                           工单队列
  GET    /tickets/{id}                      工单详情（含当前草稿）
  POST   /tickets/{id}/messages             添加消息
  GET    /tickets/{id}/messages             消息历史
  POST   /tickets/{id}/agent/runs           触发 Agent pipeline
  GET    /tickets/{id}/agent/runs           pipeline 历史
  POST   /tickets/{id}/reviews              提交审阅（approve/escalate/reject）
  GET    /tickets/{id}/reviews              审阅历史
  POST   /tickets/{id}/resolve              标记为已解决
  POST   /tickets/{id}/assignments          分配工单
  GET    /tickets/{id}/assignments          分配历史

Traces
──────────────────────────────────────────────────────────
  GET    /traces/{ticket_id}                完整节点 trace（最新 run）
  GET    /traces/{ticket_id}/runs/{run_id}  指定 run 的 trace

Audit
──────────────────────────────────────────────────────────
  GET    /audit/{ticket_id}                 工单审计事件流

Knowledge
──────────────────────────────────────────────────────────
  GET    /knowledge/sources                 KB 来源列表
  POST   /knowledge/sources                 上传文档（admin）
  DELETE /knowledge/sources/{id}           删除来源（admin）
  GET    /knowledge/sources/{id}/chunks    预览 chunks
  POST   /knowledge/reindex                全量重建（admin）

Evaluation
──────────────────────────────────────────────────────────
  GET    /eval/summary                      汇总指标
  GET    /eval/runs                         明细列表

Admin & System
──────────────────────────────────────────────────────────
  GET    /health                            健康检查（无需认证）
  GET    /admin/settings                    系统配置（admin）
  PATCH  /admin/settings                   修改配置（admin）
  GET    /admin/users                       用户列表
```

---

## 十一、幂等性说明

| 接口                             | 幂等策略                                             |
| -------------------------------- | ---------------------------------------------------- |
| `POST /tickets`                  | `idempotency_key` 唯一索引；重复返回 409 + 已有资源  |
| `POST /tickets/{id}/agent/runs`  | 检查是否有 QUEUED/RUNNING run；重复返回 409          |
| `POST /tickets/{id}/reviews`     | 乐观锁 `version`；并发返回 409                       |
| `POST /tickets/{id}/resolve`     | 乐观锁 `version`；RESOLVED 状态不可再 resolve（400） |
| `POST /knowledge/reindex`        | 全局运行锁；重复返回 409                             |
| `DELETE /knowledge/sources/{id}` | 已删除的 source 返回 404（幂等安全）                 |

---

## 十二、向后兼容原则

- 所有接口 URL 包含 `/api/v1/` 前缀，未来版本升级为 `/api/v2/`
- 响应体新增字段不视为 breaking change（客户端应忽略未知字段）
- 删除或重命名字段需要版本升级
- `status` / `action` / `role` 等枚举值新增不视为 breaking change；删除需要版本升级
