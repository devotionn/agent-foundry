# 安全与权限

## API 密钥角色模型

默认情况下鉴权处于**禁用状态**——所有密钥均为空，不执行任何请求头检查。这是出于本地开发和离线测试的故意设计。所有单元测试和集成测试无需任何 API 密钥即可通过。

通过在 `.env` 中设置密钥列表来启用鉴权：

```bash
ADMIN_API_KEYS=key-a,key-b
REVIEWER_API_KEYS=key-c
ANALYST_API_KEYS=key-d
```

在每个请求中传递密钥：

```
X-API-Key: key-a
```

请求头名称可通过 `API_KEY_HEADER` 配置（默认为 `X-API-Key`）。

### 角色权限

| 角色       | 允许的操作                                                                                                         |
| ---------- | ------------------------------------------------------------------------------------------------------------------ |
| `analyst`  | 创建任务；读取任务、运行、步骤、证据、报告、追踪记录、LLM 调用记录                                                 |
| `reviewer` | 所有 analyst 操作 + 提交审核（approve/reject/request_rerun，含通过 `resume_from` 的部分重跑）                      |
| `admin`    | 所有 reviewer 操作 + 审计日志查询                                                                                  |

角色解析规则：同一密钥可出现在多个列表中，取权限最高的角色。未知密钥返回 401；密钥权限不足返回 403。

实现文件：`apps/api/auth.py` + `get_current_role` 依赖项。

---

## 敏感数据处理

### 提示词存储

`STORE_FULL_PROMPTS=false`（默认）—— `llm_calls` 表中的 `prompt_text` 和 `completion_text` 字段以 `NULL` 存储。治理元数据（模型、令牌数、延迟、错误类型）始终存储。

当 `STORE_FULL_PROMPTS=true` 时，文本在插入前会由 `packages/shared/telemetry.py` 中的 `scrub_text()` 进行脱敏处理。脱敏器对键名匹配 `PROMPT_SCRUB_FIELDS`（逗号分隔的环境变量；默认涵盖 `api_key`、`password`、`token`、`secret`、`ssn`、`credit_card`、`authorization`）的字段值执行正则替换。

### 错误堆栈跟踪

错误堆栈跟踪**永远不会**返回给 API 客户端，仅在服务端记录日志。客户端收到通用的 `"error": "INTERNAL_ERROR"` 消息。

### 简报内容

研究简报存储于 `research_tasks.brief`，默认不进行脱敏处理。若简报可能包含 PII（个人身份信息），需设置脱敏策略，并在 `task_service.py` 的接入边界处调用 `scrub_text()`。

---

## 连接器安全边界

- `search_safe()` 对每个查询强制执行硬性挂钟超时（`CONNECTOR_TIMEOUT_SECONDS`，默认 10 秒）。
- `ConnectorError` 按查询捕获；错误附加至 `state["tool_errors"]`（含类型化 `kind` 字段），执行继续。
- 连接器实现不得执行任意用户提供的内容（查询注入防御：查询原样传递给受控模拟调用或经审查的外部 API 调用）。
- 连接器代码不得执行 shell 命令或写入文件。

---

## 端点角色要求（完整 RBAC）

每个 API 路由均受保护。下表列出所有端点及其所需的最低角色。
角色层级：`admin` ⊇ `reviewer` ⊇ `analyst`。admin 密钥通过所有校验；reviewer 密钥通过 reviewer 和 analyst 校验。

| 端点                      | 方法   | 最低角色         | 备注                      |
| ------------------------- | ------ | ---------------- | ------------------------- |
| `/healthz`                | GET    | 无（公开）       | 健康探针，无需密钥        |
| `/v1/tasks`               | POST   | `analyst`        | 创建研究任务              |
| `/v1/tasks`               | GET    | `analyst`        | 列出任务                  |
| `/v1/tasks/{id}`          | GET    | `analyst`        | 获取任务详情              |
| `/v1/tasks/{id}/runs`     | GET    | `analyst`        | 列出任务的运行列表        |
| `/v1/tasks/{id}/runs`     | POST   | `analyst`        | 将新运行加入队列          |
| `/v1/runs/{id}`           | GET    | `analyst`        | 获取运行详情              |
| `/v1/runs/{id}/steps`     | GET    | `analyst`        | 获取规划步骤              |
| `/v1/runs/{id}/evidence`  | GET    | `analyst`        | 获取已采集证据            |
| `/v1/runs/{id}/report`    | GET    | `analyst`        | 获取生成报告              |
| `/v1/runs/{id}/llm-calls` | GET    | `analyst`        | 获取 LLM 调用遥测数据     |
| `/v1/runs/{id}/trace`     | GET    | `analyst`        | 获取执行追踪记录          |
| `/v1/runs/{id}/review`    | POST   | `reviewer`       | 提交批准/拒绝/重跑        |
| `/v1/audit`               | GET    | `admin`          | 查询审计日志              |

---

## 审计追踪

所有状态变更事件均写入 `AuditEvent` 行：

- 任务创建/状态变更
- 运行创建/状态变更
- 审核操作提交
- 触发续跑

查询方式：

```
GET /v1/audit?task_id=...&run_id=...&event_type=...&limit=100
```

需要 `admin` 角色。审计日志仅追加，行记录不会被更新或删除。

---

## 环境变量参考

| 变量                        | 默认值        | 用途                                   |
| --------------------------- | ------------- | -------------------------------------- |
| `ADMIN_API_KEYS`            | （空）        | 逗号分隔的 admin 密钥列表              |
| `REVIEWER_API_KEYS`         | （空）        | 逗号分隔的 reviewer 密钥列表           |
| `ANALYST_API_KEYS`          | （空）        | 逗号分隔的 analyst 密钥列表            |
| `API_KEY_HEADER`            | X-API-Key     | API 密钥鉴权的请求头名称               |
| `STORE_FULL_PROMPTS`        | false         | 持久化提示词/补全文本（经脱敏处理）    |
| `PROMPT_SCRUB_FIELDS`       | api_key,...   | 逗号分隔的待脱敏字段名                 |
| `CONNECTOR_TIMEOUT_SECONDS` | 10.0          | 每次查询的挂钟超时时间                 |
| `CONNECTOR_MAX_RETRIES`     | 2             | 瞬态错误的最大重试次数                 |
| `DATABASE_URL`              | sqlite+...    | SQLite 路径（默认：./data/app.db）     |
