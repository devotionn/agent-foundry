# Support Ops Agent — 数据模型设计

**版本：** 0.1.0  
**日期：** 2026-03-29  
**数据库：** SQLite（MVP）/ PostgreSQL（生产就绪路径）  
**ORM：** SQLAlchemy 2.0 Async Mapped

---

## 一、总览关系图

```
users
  │ 1:N
  ├──► ticket_assignments (assignee_id)
  └──► audit_events (actor 字段，非 FK，字符串标识)

tickets
  │ 1:N
  ├──► ticket_messages
  ├──► ticket_assignments
  ├──► ticket_reviews
  ├──► ticket_drafts
  ├──► agent_runs
  ├──► audit_events
  └──► eval_runs

agent_runs
  └── 1:N ──► agent_steps

knowledge_sources
  └── 1:N ──► knowledge_documents
                └── 1:N ──► knowledge_chunks

eval_runs
  └── 1:N ──► eval_results (optional, for future A/B)
```

---

## 二、表定义

---

### 2.1 `users`

内部支持团队成员账号。MVP 阶段通过 API Key 认证，users 表存储展示信息。

```sql
CREATE TABLE users (
    id          TEXT PRIMARY KEY,          -- UUID
    email       TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL,
    role        TEXT NOT NULL,             -- 'operator' | 'reviewer' | 'manager' | 'admin'
    api_key_hash TEXT,                     -- SHA-256(api_key)，不存明文
    is_active   BOOLEAN NOT NULL DEFAULT 1,
    created_at  DATETIME NOT NULL,
    updated_at  DATETIME NOT NULL
);
```

| 字段           | 理由                                           |
| -------------- | ---------------------------------------------- |
| `role`         | 驱动路由层权限校验；记录在 audit 中便于审查    |
| `api_key_hash` | 认证查找用；存 hash 而非明文，满足最小安全要求 |
| `is_active`    | 软删除，不物理删除（audit trail 引用需要保留） |

**MVP 简化：** API Key 直接写在 `.env`，不通过 users 表查找；users 表在 MVP 中主要用于 assignment 展示。

---

### 2.2 `tickets`

系统核心对象。拥有完整的状态机。

```sql
CREATE TABLE tickets (
    id                TEXT PRIMARY KEY,       -- UUID v4
    idempotency_key   TEXT UNIQUE,            -- 客户端传入，防重复创建
    subject           TEXT NOT NULL,          -- 工单标题，最大 500 字符
    body              TEXT NOT NULL,          -- 工单原始内容
    customer_email    TEXT NOT NULL,          -- 来源客户邮箱
    source_channel    TEXT NOT NULL DEFAULT 'api',  -- 'api' | 'email' | 'slack' (future)

    -- 状态机
    status            TEXT NOT NULL DEFAULT 'OPEN',
    -- OPEN | CLASSIFYING | PENDING_REVIEW | AUTO_DRAFT | APPROVED | RESOLVED | ESCALATED

    -- Agent 分类结果（Pipeline 完成后填充）
    category          TEXT,                   -- 'billing' | 'account' | 'technical' | 'shipping' | 'general'
    priority          TEXT,                   -- 'LOW' | 'MEDIUM' | 'HIGH' | 'URGENT'
    confidence        REAL,                   -- 0.0 ~ 1.0，分类置信度

    -- 乐观锁
    version           INTEGER NOT NULL DEFAULT 0,  -- 每次状态变更 +1

    -- 关联的当前 agent run
    current_run_id    TEXT,                  -- FK → agent_runs.id（便于快速定位最新 run）

    -- 升级信息（ESCALATED 状态填充）
    escalation_reason TEXT,
    escalated_to      TEXT,                  -- 被升级给的团队/人员名称

    -- 时间戳
    created_at        DATETIME NOT NULL,
    updated_at        DATETIME NOT NULL,
    resolved_at       DATETIME,              -- RESOLVED 时填充，用于 SLA 计算

    CHECK (status IN ('OPEN','CLASSIFYING','PENDING_REVIEW','AUTO_DRAFT',
                      'APPROVED','RESOLVED','ESCALATED')),
    CHECK (priority IS NULL OR priority IN ('LOW','MEDIUM','HIGH','URGENT'))
);

CREATE INDEX idx_tickets_status ON tickets(status);
CREATE INDEX idx_tickets_customer_email ON tickets(customer_email);
CREATE INDEX idx_tickets_created_at ON tickets(created_at DESC);
CREATE INDEX idx_tickets_category ON tickets(category);
```

| 字段                   | 理由                                                    |
| ---------------------- | ------------------------------------------------------- |
| `idempotency_key`      | 客户端网络重试时不创建重复工单；UNIQUE 约束由 DB 保证   |
| `version`              | 乐观锁；审批时 `WHERE id=? AND version=?`，失败返回 409 |
| `current_run_id`       | 快速关联最新 Agent 执行结果，避免每次 JOIN agent_runs   |
| `source_channel`       | 未来接入邮件/Slack 时，可按渠道统计 HITL 率差异         |
| `resolved_at`          | 独立于 `updated_at`，专门用于 SLA（从创建到解决的时间） |
| `customer_email` 非 FK | 外部客户不在 users 表，不设 FK                          |

---

### 2.3 `ticket_messages`

工单的消息历史，包含客户原始消息和客服发出的回复。

```sql
CREATE TABLE ticket_messages (
    id          TEXT PRIMARY KEY,
    ticket_id   TEXT NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    direction   TEXT NOT NULL,    -- 'inbound' (客户发来) | 'outbound' (客服发出)
    body        TEXT NOT NULL,
    sender      TEXT NOT NULL,    -- 客户 email 或 operator actor label
    sent_at     DATETIME NOT NULL,
    source      TEXT NOT NULL DEFAULT 'api',  -- 'api' | 'email' | 'approved_draft'
    draft_id    TEXT REFERENCES ticket_drafts(id)  -- 若来自草稿审批，关联 draft
);

CREATE INDEX idx_ticket_messages_ticket_id ON ticket_messages(ticket_id);
```

| 字段        | 理由                                                         |
| ----------- | ------------------------------------------------------------ |
| `direction` | 区分客户消息和客服回复，用于归档和审计                       |
| `source`    | `approved_draft` 表明由 Agent 起草、操作员审批后发出；可溯源 |
| `draft_id`  | 追踪哪些回复来自 Agent 草稿，支持 edit rate 计算             |

---

### 2.4 `ticket_assignments`

工单分配历史。每次重新分配产生新记录，不覆盖旧记录。

```sql
CREATE TABLE ticket_assignments (
    id           TEXT PRIMARY KEY,
    ticket_id    TEXT NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    assignee_id  TEXT REFERENCES users(id),   -- NULL = 取消分配
    assignee_label TEXT,                      -- 冗余存储展示名，防止 user 被删除后丢失
    assigned_by  TEXT NOT NULL,               -- actor label
    assigned_at  DATETIME NOT NULL,
    unassigned_at DATETIME,                   -- 下次分配时填充上一条记录的此字段
    is_current   BOOLEAN NOT NULL DEFAULT 1   -- 仅一条为 current=1
);

CREATE INDEX idx_ticket_assignments_ticket_id ON ticket_assignments(ticket_id);
CREATE INDEX idx_ticket_assignments_assignee_id ON ticket_assignments(assignee_id);
```

| 字段             | 理由                                                   |
| ---------------- | ------------------------------------------------------ |
| `is_current`     | 快速查"当前负责人"，不用扫描所有历史记录               |
| `assignee_label` | 数据冗余但必要：即使 user 被禁用，audit 仍需显示分配人 |
| 保留历史记录     | 审计需要完整的分配流转链，不能只存当前值               |

---

### 2.5 `ticket_reviews`

操作员对 Agent 草稿的审阅决策记录。每次操作员动作产生一条。

```sql
CREATE TABLE ticket_reviews (
    id             TEXT PRIMARY KEY,
    ticket_id      TEXT NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    draft_id       TEXT NOT NULL REFERENCES ticket_drafts(id),
    reviewer_actor TEXT NOT NULL,   -- actor label
    action         TEXT NOT NULL,   -- 'approve' | 'escalate' | 'reject'
    final_reply    TEXT,            -- approve 时的最终回复文本（可能与 draft 不同）
    escalate_to    TEXT,            -- escalate 时填写目标
    escalate_reason TEXT,           -- escalate 时填写原因
    reject_reason  TEXT,            -- reject 时填写原因
    was_edited     BOOLEAN NOT NULL DEFAULT 0,  -- final_reply ≠ draft.content
    reviewed_at    DATETIME NOT NULL
);

CREATE INDEX idx_ticket_reviews_ticket_id ON ticket_reviews(ticket_id);
```

| 字段                  | 理由                                                           |
| --------------------- | -------------------------------------------------------------- |
| `was_edited`          | eval 的核心指标之一（edit rate）；在写入时计算，不在查询时计算 |
| `final_reply`         | 即使草稿被修改，也记录最终版本，完整 audit 需要                |
| `action` 记录所有类型 | approve/escalate/reject 都是"human review"的结果，统一在同一表 |

---

### 2.6 `ticket_drafts`

Agent 生成的回复草稿。每次 pipeline 运行可能生成新草稿。

```sql
CREATE TABLE ticket_drafts (
    id             TEXT PRIMARY KEY,
    ticket_id      TEXT NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    run_id         TEXT NOT NULL REFERENCES agent_runs(id),
    content        TEXT NOT NULL,       -- Agent 草拟的完整回复文本
    kb_sources     TEXT,                -- JSON array: [{"source": "billing-faq", "chunk_index": 2, ...}]
    is_current     BOOLEAN NOT NULL DEFAULT 1,  -- 最新草稿为 1
    is_final       BOOLEAN NOT NULL DEFAULT 0,  -- approved 后变为 1（不可再编辑）
    created_at     DATETIME NOT NULL
);

CREATE INDEX idx_ticket_drafts_ticket_id ON ticket_drafts(ticket_id);
CREATE INDEX idx_ticket_drafts_run_id ON ticket_drafts(run_id);
```

| 字段         | 理由                                                                                        |
| ------------ | ------------------------------------------------------------------------------------------- |
| `kb_sources` | JSON：记录检索到的具体 chunk，Trace viewer 展示证据用；不用外键因为 chunk ID 在 ChromaDB 中 |
| `is_current` | 前端展示时只取 current=1 的草稿，不需要历史草稿干扰                                         |
| `is_final`   | approved 后锁定，防止再次编辑；同时作为 ticket_messages 生成的触发条件                      |

---

### 2.7 `agent_runs`

每次 Agent pipeline 执行的记录。

```sql
CREATE TABLE agent_runs (
    id              TEXT PRIMARY KEY,   -- 即 run_id
    ticket_id       TEXT NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    status          TEXT NOT NULL,      -- 'QUEUED' | 'RUNNING' | 'COMPLETED' | 'FAILED'
    triggered_by    TEXT NOT NULL,      -- actor label（谁触发了此次 run）
    trigger_reason  TEXT,               -- 'initial' | 'retry' | 'manual'
    started_at      DATETIME,
    completed_at    DATETIME,
    duration_ms     INTEGER,
    llm_model       TEXT,               -- 执行时使用的模型名
    total_prompt_tokens    INTEGER,
    total_completion_tokens INTEGER,
    error_message   TEXT,               -- FAILED 时填写
    created_at      DATETIME NOT NULL
);

CREATE INDEX idx_agent_runs_ticket_id ON agent_runs(ticket_id);
CREATE INDEX idx_agent_runs_status ON agent_runs(status);
```

| 字段             | 理由                                                    |
| ---------------- | ------------------------------------------------------- |
| `status: QUEUED` | background task 创建时先标记 QUEUED，防止重复触发       |
| `trigger_reason` | 区分"首次自动触发"和"操作员手动重试"，eval 时可分组分析 |
| `total_*_tokens` | LLM 成本追踪；可计算每张工单的 token 消耗成本           |
| `duration_ms`    | Pipeline 性能监控，识别 P99 慢请求                      |

---

### 2.8 `agent_steps`

单次 agent_run 中每个节点的执行细节。

```sql
CREATE TABLE agent_steps (
    id               TEXT PRIMARY KEY,
    run_id           TEXT NOT NULL REFERENCES agent_runs(id) ON DELETE CASCADE,
    ticket_id        TEXT NOT NULL,   -- 冗余，便于按 ticket 查询步骤
    node_name        TEXT NOT NULL,   -- 'classify' | 'retrieve' | 'draft' | 'hitl_gate'
    sequence_order   INTEGER NOT NULL, -- 节点在本次 run 中的执行顺序（0-based）
    started_at       DATETIME NOT NULL,
    duration_ms      INTEGER NOT NULL,
    input_data       TEXT,            -- JSON，节点输入摘要（不存完整 prompt）
    output_data      TEXT,            -- JSON，节点输出摘要
    llm_model        TEXT,            -- 有 LLM 调用的节点填写
    prompt_tokens    INTEGER,
    completion_tokens INTEGER,
    full_prompt      TEXT,            -- 完整 prompt 文本（可选，仅调试用）
    full_completion  TEXT,            -- 完整 LLM 输出（可选，仅调试用）
    error_message    TEXT             -- 节点失败时填写
);

CREATE INDEX idx_agent_steps_run_id ON agent_steps(run_id);
CREATE INDEX idx_agent_steps_ticket_id ON agent_steps(ticket_id);
```

| 字段                         | 理由                                                             |
| ---------------------------- | ---------------------------------------------------------------- |
| `sequence_order`             | 确保步骤展示顺序正确，不依赖 `started_at`（纳秒级并发可能乱序）  |
| `input_data` / `output_data` | JSON 摘要（不是完整数据），Trace viewer 展示用；不存全量避免膨胀 |
| `full_prompt`                | 可选字段，调试和回放用；生产建议按策略清理（30天后清空）         |
| `ticket_id` 冗余             | 避免 JOIN agent_runs 查 ticket_id，trace 查询高频                |

---

### 2.9 `audit_events`

系统全量操作日志。只追加，不修改，不删除。

```sql
CREATE TABLE audit_events (
    id           TEXT PRIMARY KEY,
    ticket_id    TEXT NOT NULL REFERENCES tickets(id),  -- 所有事件都关联 ticket
    trace_id     TEXT,              -- 来自 HTTP 请求的 X-Trace-ID
    actor        TEXT NOT NULL,     -- "agent" | "operator:a3b4xxxx" | "admin:b5c6xxxx"
    action       TEXT NOT NULL,     -- 见 backend.md Action 枚举
    from_status  TEXT,              -- 状态变更前
    to_status    TEXT,              -- 状态变更后
    detail       TEXT,              -- JSON，附加信息（不设 schema，灵活扩展）
    created_at   DATETIME NOT NULL
    -- 无 updated_at：审计日志不可变
);

CREATE INDEX idx_audit_events_ticket_id ON audit_events(ticket_id, created_at);
CREATE INDEX idx_audit_events_actor ON audit_events(actor);
CREATE INDEX idx_audit_events_action ON audit_events(action);
```

| 字段                 | 理由                                                               |
| -------------------- | ------------------------------------------------------------------ |
| `trace_id`           | 将 HTTP 请求链路与 audit event 关联，跨服务 debug 用               |
| `detail TEXT (JSON)` | 故意不设固定 schema：不同 action 附加信息差异大，SQL JSON 列更灵活 |
| **只追加**           | audit 日志的核心价值在于不可篡改；任何"修正"应写新事件而不是覆盖   |
| 无 user FK           | actor 是字符串标签不是 FK，即使 user 被删除事件仍可读              |

---

### 2.10 `knowledge_sources`

KB 内容来源的元数据（一个 source = 一个文档文件或接入渠道）。

```sql
CREATE TABLE knowledge_sources (
    id           TEXT PRIMARY KEY,
    name         TEXT NOT NULL UNIQUE,   -- 唯一名称，也是 ChromaDB metadata.source 的值
    source_type  TEXT NOT NULL DEFAULT 'file',  -- 'file' | 'url' (future)
    description  TEXT,
    file_path    TEXT,                    -- 原始文件路径（file 类型）
    chunk_count  INTEGER NOT NULL DEFAULT 0,
    is_active    BOOLEAN NOT NULL DEFAULT 1,
    last_indexed_at DATETIME,
    created_at   DATETIME NOT NULL,
    updated_at   DATETIME NOT NULL
);
```

| 字段              | 理由                                                            |
| ----------------- | --------------------------------------------------------------- |
| `name` UNIQUE     | 与 ChromaDB 中 `metadata.source` 字段一一对应，是跨存储的连接键 |
| `chunk_count`     | 快速展示 KB 状态，不需要 COUNT(knowledge_chunks)                |
| `last_indexed_at` | Console 展示"最后更新时间"，让 admin 知道 KB 是否过期           |

---

### 2.11 `knowledge_documents`

单个文档的原始文本，在 source 内部按文件/章节组织。

```sql
CREATE TABLE knowledge_documents (
    id          TEXT PRIMARY KEY,
    source_id   TEXT NOT NULL REFERENCES knowledge_sources(id) ON DELETE CASCADE,
    title       TEXT NOT NULL,
    content     TEXT NOT NULL,      -- 文档全文（用于重建 chunks）
    content_hash TEXT NOT NULL,     -- SHA-256(content)，用于增量更新检测
    char_count  INTEGER NOT NULL,
    created_at  DATETIME NOT NULL,
    updated_at  DATETIME NOT NULL
);

CREATE INDEX idx_knowledge_documents_source_id ON knowledge_documents(source_id);
CREATE INDEX idx_knowledge_documents_content_hash ON knowledge_documents(content_hash);
```

| 字段             | 理由                                             |
| ---------------- | ------------------------------------------------ |
| `content_hash`   | 检测文件是否变化，避免重复 import 同一内容的文档 |
| `content` 存全文 | 重建 ChromaDB 时不需要重读原始文件，DB 即是源    |

---

### 2.12 `knowledge_chunks`

文档切块后在 SQLite 中的镜像记录（ChromaDB 存向量，SQLite 存元数据）。

```sql
CREATE TABLE knowledge_chunks (
    id           TEXT PRIMARY KEY,   -- 与 ChromaDB document ID 相同
    doc_id       TEXT NOT NULL REFERENCES knowledge_documents(id) ON DELETE CASCADE,
    source_id    TEXT NOT NULL,      -- 冗余，便于按 source 检索
    chunk_index  INTEGER NOT NULL,   -- 在文档内的顺序
    content      TEXT NOT NULL,      -- chunk 文本（与 ChromaDB 中相同）
    char_count   INTEGER NOT NULL,
    created_at   DATETIME NOT NULL,

    UNIQUE(doc_id, chunk_index)
);

CREATE INDEX idx_knowledge_chunks_source_id ON knowledge_chunks(source_id);
```

| 字段                     | 理由                                                                                   |
| ------------------------ | -------------------------------------------------------------------------------------- |
| `id` 与 ChromaDB ID 相同 | 双存储的关键连接：从 ChromaDB 搜索结果中拿到 chunk_id，可直接查 SQLite 获取文档元数据  |
| SQLite 镜像              | ChromaDB 无法可靠地做关系查询（如"按文档删除所有 chunk"）；SQLite 镜像提供关系操作能力 |

---

### 2.13 `eval_cases`

预设的评测用例，用于定期 benchmark（不是实时 pipeline 数据）。

```sql
CREATE TABLE eval_cases (
    id               TEXT PRIMARY KEY,
    name             TEXT NOT NULL,
    input_subject    TEXT NOT NULL,
    input_body       TEXT NOT NULL,
    expected_category TEXT NOT NULL,
    expected_priority TEXT NOT NULL,
    description      TEXT,
    created_at       DATETIME NOT NULL,
    created_by       TEXT NOT NULL   -- actor label
);
```

| 字段         | 理由                                                                       |
| ------------ | -------------------------------------------------------------------------- |
| `eval_cases` | 独立于实际 ticket：eval 用例是手工标注的"golden set"，不受真实 ticket 污染 |
| `expected_*` | 评测分类准确率时需要 ground truth                                          |

---

### 2.14 `eval_runs`

每张 ticket pipeline 完成后自动生成的评测记录（实时数据）。

```sql
CREATE TABLE eval_runs (
    id                    TEXT PRIMARY KEY,
    ticket_id             TEXT NOT NULL REFERENCES tickets(id),
    run_id                TEXT NOT NULL REFERENCES agent_runs(id),
    predicted_category    TEXT,
    predicted_priority    TEXT,
    confidence            REAL,
    hitl_triggered        BOOLEAN NOT NULL DEFAULT 0,
    hitl_reason           TEXT,      -- 'low_confidence' | 'error' | NULL
    kb_chunks_retrieved   INTEGER NOT NULL DEFAULT 0,
    draft_char_count      INTEGER,
    operator_action       TEXT,      -- 'approve' | 'escalate' | 'reject' | NULL (pending)
    operator_edited       BOOLEAN,   -- NULL = 尚未操作
    edit_distance         INTEGER,   -- 近似编辑量（draft vs final_reply 的 diff 长度）
    reviewed_at           DATETIME,  -- 操作员完成 review 的时间
    created_at            DATETIME NOT NULL
);

CREATE INDEX idx_eval_runs_ticket_id ON eval_runs(ticket_id);
CREATE INDEX idx_eval_runs_created_at ON eval_runs(created_at DESC);
CREATE INDEX idx_eval_runs_predicted_category ON eval_runs(predicted_category);
```

| 字段                        | 理由                                                                        |
| --------------------------- | --------------------------------------------------------------------------- |
| `hitl_reason`               | 不只知道是否触发 HITL，还知道原因（低置信度还是 pipeline 报错）             |
| `edit_distance`             | 比 `operator_edited` (bool) 更精确：修改了 1 个字还是重写了全文，是不同信号 |
| `operator_action` 可为 NULL | 表示"un-reviewed"，用于过滤"待统计"的工单                                   |
| `reviewed_at`               | 结合 `tickets.created_at` 计算"平均操作员响应时间"                          |

---

### 2.15 `eval_results`

批量 eval（基于 eval_cases）的单条得分记录，面向 benchmark 场景。

```sql
CREATE TABLE eval_results (
    id                   TEXT PRIMARY KEY,
    eval_case_id         TEXT NOT NULL REFERENCES eval_cases(id),
    run_id               TEXT REFERENCES agent_runs(id),  -- 可为 NULL（离线 eval）
    category_correct     BOOLEAN NOT NULL,
    priority_correct     BOOLEAN NOT NULL,
    confidence           REAL,
    hitl_triggered       BOOLEAN NOT NULL,
    draft_generated      BOOLEAN NOT NULL,
    latency_ms           INTEGER,
    evaluated_at         DATETIME NOT NULL,
    evaluator            TEXT NOT NULL   -- 'auto' | actor label
);

CREATE INDEX idx_eval_results_eval_case_id ON eval_results(eval_case_id);
```

---

## 三、索引策略

### 3.1 高频查询模式

| 查询                                  | 所需索引                           |
| ------------------------------------- | ---------------------------------- |
| 按状态过滤 ticket 列表                | `idx_tickets_status`               |
| 按创建时间排序 ticket                 | `idx_tickets_created_at`           |
| 获取 ticket 的所有 audit events       | `idx_audit_events_ticket_id`       |
| 获取 ticket 的所有 agent steps        | `idx_agent_steps_ticket_id`        |
| eval dashboard 按 category 聚合       | `idx_eval_runs_predicted_category` |
| knowledge console 按 source 查 chunks | `idx_knowledge_chunks_source_id`   |

### 3.2 故意不加索引的字段

- `tickets.body`：全文检索走上层全局搜索或 LIKE（MVP 不做全文索引）
- `audit_events.detail`：JSON 字段，不做索引（JSONB 是 Postgres 特性）
- `agent_steps.full_prompt`：调试字段，不参与查询

---

## 四、数据保留策略

| 表                        | 策略                              | 理由                  |
| ------------------------- | --------------------------------- | --------------------- |
| `tickets` + 核心表        | 永久保留                          | 业务记录，不可删      |
| `audit_events`            | 永久保留                          | 合规要求              |
| `agent_steps.full_prompt` | 30天后清空（字段保留，值置 NULL） | 存储成本控制          |
| `eval_runs`               | 永久保留                          | 指标基准需要历史数据  |
| `eval_cases`              | 手动管理                          | 由 admin 决定是否废弃 |

清理策略在 `apps/eval/cleanup.py` 中实现，定期调用（未来版本）。

---

## 五、状态机约束（数据库级别）

### 合法状态转换

```
OPEN          → CLASSIFYING      (agent_worker 开始时)
CLASSIFYING   → PENDING_REVIEW   (confidence < threshold 或 error)
CLASSIFYING   → AUTO_DRAFT       (confidence ≥ threshold)
PENDING_REVIEW → APPROVED        (操作员 approve)
PENDING_REVIEW → ESCALATED       (操作员 escalate)
AUTO_DRAFT    → APPROVED         (操作员 approve)
AUTO_DRAFT    → ESCALATED        (操作员 escalate)
APPROVED      → RESOLVED         (操作员 resolve)
```

### 非法转换（service 层抛 InvalidTransitionError）

```
OPEN → APPROVED        (跳过 pipeline)
RESOLVED → 任何状态    (已关闭不可再操作)
ESCALATED → RESOLVED   (需要 reviewer 先 re-assign)
```

这些规则在 `ticket_service.py` 的 `_assert_valid_transition()` 中实现，不在 DB 层（SQLite 的 CHECK constraint 表达力不足以覆盖状态机）。

---

## 六、SQLAlchemy Mapped 模型注意事项

```python
# 所有模型继承同一 Base
class Base(DeclarativeBase):
    pass

# 时间字段统一用 UTC
from datetime import datetime, timezone

def utcnow():
    return datetime.now(timezone.utc)

# 版本字段（乐观锁）
version: Mapped[int] = mapped_column(Integer, default=0)

# JSON 字段在 SQLite 用 Text 存储
kb_sources: Mapped[str | None] = mapped_column(Text, nullable=True)
# 在 service 层序列化/反序列化：json.dumps / json.loads

# CASCADE 删除配置
ticket_id: Mapped[str] = mapped_column(
    String(36),
    ForeignKey("tickets.id", ondelete="CASCADE"),
    index=True
)
```
