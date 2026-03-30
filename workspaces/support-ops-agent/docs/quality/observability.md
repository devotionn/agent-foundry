# Support Ops Agent — 可观测性设计

**版本：** 0.1.0  
**日期：** 2026-03-29  
**配套文档：** `eval-plan.md`、`../agent/workflow.md`、`../api/api-contract.md`

---

## 一、为什么可观测性是 Day 1 必备项

| 没有可观测性时…         | 实际后果                             |
| ----------------------- | ------------------------------------ |
| LLM 节点响应变慢        | 只有超时后才知道，无法定位是哪个节点 |
| 分类置信度悄悄下降      | 无法察觉，直到 HITL 率飙高           |
| ChromaDB 检索命中率下降 | KB 更新后，不知道是否有改善          |
| 某类工单始终 escalate   | 无法分析是规则问题还是 LLM 问题      |
| 生产 bug 复现           | 没有 trace，无法回放出错时的 state   |

**结论：** 可观测性是 pipeline 的"黑匣子"。每个节点发生了什么，系统整体在哪里消耗时间，必须实时可查。

---

## 二、可观测性三层架构

```
Layer 1: Structured Logging
    每个节点写结构化日志（JSON lines），可被 log aggregator 消费

Layer 2: Trace（调用链追踪）
    每条工单的 pipeline 执行生成一条 Trace，包含多个 Span

Layer 3: Metrics（时序指标）
    运营指标、延时分布、错误率，面向 dashboard
```

MVP 阶段：

- Layer 1（结构化日志）：直接写标准 stdout，格式 JSON
- Layer 2（Trace）：存储在 `agent_steps` + `agent_runs` 表，通过 API 暴露
- Layer 3（Metrics）：从 DB 聚合查询，通过 `GET /eval/summary` 暴露

未来升级路径：Layer 2 → OpenTelemetry + Jaeger；Layer 3 → Prometheus + Grafana

---

## 三、Trace 模型

### 3.1 Trace 层级

```
Trace（一条工单的完整 pipeline 执行）
    ticket_id: "t-uuid"
    run_id: "run-uuid"
    started_at, completed_at
    status: COMPLETED | FAILED

    └─ Spans（每个 pipeline 节点）
        node_name: "classify_ticket"
        sequence_order: 3
        started_at, duration_ms
        input_summary: {...}
        output_summary: {...}
        llm_model: "qwen-plus"
        prompt_tokens: 340
        completion_tokens: 28
        error: null
```

一条 Trace = 一个 `agent_runs` 记录 + N 个 `agent_steps` 记录

### 3.2 六类关键 Trace 视图

每个 Trace 视图聚合特定节点的输出，用于不同维度的问题排查。

---

#### Route Trace

**关注节点：** `normalize_ticket` + `classify_ticket` + `route_knowledge_domain`

```json
{
  "trace_type": "route",
  "ticket_id": "t-uuid",
  "run_id": "run-uuid",
  "input": {
    "subject": "...",
    "body_preview": "...(前100字)"
  },
  "normalize": {
    "normalized_subject": "...",
    "intent_summary": "...",
    "detected_language": "en",
    "skipped": false,
    "duration_ms": 520
  },
  "classify": {
    "category": "billing",
    "sub_category": "refund_request",
    "confidence": 0.91,
    "reasoning": "...",
    "failed": false,
    "duration_ms": 680
  },
  "route": {
    "knowledge_domain": "billing",
    "metadata_filter": {
      "source": { "$in": ["billing-faq", "refund-policy"] }
    },
    "duration_ms": 1
  }
}
```

**用途：** 排查分类偏差，理解为什么某个工单被错误分类

---

#### Retrieval Trace

**关注节点：** `retrieve_knowledge` + `grade_retrieval` + `rewrite_query_if_needed`（如触发）

```json
{
  "trace_type": "retrieval",
  "retrieval_query": "refund within 7 days",
  "rewrite_triggered": false,
  "chunks_retrieved": 6,
  "chunks_graded": [
    {
      "chunk_id": "...",
      "source": "refund-policy",
      "similarity": 0.87,
      "relevance_score": 0.9
    },
    {
      "chunk_id": "...",
      "source": "billing-faq",
      "similarity": 0.72,
      "relevance_score": 0.65
    },
    {
      "chunk_id": "...",
      "source": "billing-faq",
      "similarity": 0.61,
      "relevance_score": 0.3
    }
  ],
  "chunks_usable": 2,
  "retrieval_quality": "good",
  "total_duration_ms": 340
}
```

**用途：** 排查 KB 命中率，分析 similarity 与 relevance 的差异，发现 KB 覆盖盲区

---

#### Draft Trace

**关注节点：** `draft_response` + `suggest_actions`

```json
{
  "trace_type": "draft",
  "draft_type": "llm",
  "draft_char_count": 245,
  "has_kb_support": true,
  "citations_count": 2,
  "citations": [
    { "label": "[1]", "source": "refund-policy", "chunk_id": "..." },
    { "label": "[2]", "source": "billing-faq", "chunk_id": "..." }
  ],
  "primary_action": "SEND_REPLY",
  "secondary_actions": [],
  "prompt_tokens": 820,
  "completion_tokens": 140,
  "duration_ms": 1250
}
```

**用途：** 分析草稿质量，审计引用来源，发现 LLM 幻觉

---

#### Policy Trace

**关注节点：** `policy_check`

```json
{
  "trace_type": "policy",
  "flags_detected": ["contains_refund_commitment"],
  "blocking_flags": [],
  "warning_flags": ["contains_refund_commitment"],
  "policy_passed": true,
  "check_details": [
    {
      "check": "pii_scan",
      "pattern": "email_pattern",
      "matched": false
    },
    {
      "check": "legal_admission_scan",
      "pattern": "liability_keywords",
      "matched": false
    },
    {
      "check": "refund_commitment_scan",
      "matched": true,
      "matched_text": "We will process your refund"
    }
  ],
  "duration_ms": 12
}
```

**用途：** 审计安全检查结果，分析误报/漏报，调整 policy 规则

---

#### Review Trace

**来源：** `ticket_reviews` + `eval_runs`（不是 agent_steps，因为 review 是 API 触发）

```json
{
  "trace_type": "review",
  "ticket_id": "t-uuid",
  "run_id": "run-uuid",
  "hitl_triggered": true,
  "hitl_reason": "low_confidence",
  "secondary_hitl_reasons": [],
  "review_action": "approve",
  "reviewer_id": "user-uuid",
  "was_edited": true,
  "edit_distance": 23,
  "draft_before": "...(前100字)",
  "draft_after": "...(前100字)",
  "comment": "Added more specific detail",
  "review_timestamp": "2026-03-29T14:35:22Z",
  "time_to_review_ms": 182000
}
```

**用途：** 分析人工审批行为，理解哪类工单编辑率高，优化 HITL 触发策略

---

#### Final Outcome Trace

**来源：** 聚合所有节点 + ticket 最终状态

```json
{
  "trace_type": "outcome",
  "ticket_id": "t-uuid",
  "run_id": "run-uuid",
  "final_status": "APPROVED",
  "path": "AUTO_DRAFT → APPROVED",
  "total_pipeline_ms": 3840,
  "total_prompt_tokens": 1204,
  "total_completion_tokens": 184,
  "llm_nodes_called": 4,
  "hitl_triggered": false,
  "draft_accepted_without_edit": true,
  "pipeline_error": null,
  "node_sequence": [
    "ingest_ticket",
    "normalize_ticket",
    "classify_ticket",
    "score_priority",
    "score_risk",
    "merge_scores",
    "route_knowledge_domain",
    "retrieve_knowledge",
    "grade_retrieval",
    "draft_response",
    "suggest_actions",
    "policy_check",
    "decide_next_step",
    "finalize_ticket",
    "record_audit_event",
    "record_eval_signal"
  ]
}
```

**用途：** 全局分析，定位 pipeline 整体性能，做容量规划

---

### 3.3 Trace API

```
GET /traces/{ticket_id}
```

返回该工单最近一次 agent run 的完整 trace（若有多次 run，返回最新的）：

```json
{
  "run_id": "run-uuid",
  "ticket_id": "t-uuid",
  "started_at": "...",
  "completed_at": "...",
  "status": "COMPLETED",
  "duration_ms": 3840,
  "traces": {
    "route": {
      /* Route Trace */
    },
    "retrieval": {
      /* Retrieval Trace */
    },
    "draft": {
      /* Draft Trace */
    },
    "policy": {
      /* Policy Trace */
    },
    "outcome": {
      /* Final Outcome Trace */
    }
  },
  "raw_steps": [
    /* agent_steps 原始记录，按 sequence_order 排序 */
  ]
}
```

Review Trace 独立返回（因为 review 是 pipeline 结束后发生的）：

```
GET /traces/{ticket_id}/review
```

---

## 四、Metrics 设计

### 4.1 时序指标（运营仪表盘）

以下指标通过 SQL 从 DB 聚合，面向 Eval Dashboard。

#### 吞吐与延时

| 指标名                | SQL 来源                      | 聚合粒度 |
| --------------------- | ----------------------------- | -------- |
| `tickets_created`     | COUNT tickets                 | 日/小时  |
| `pipeline_runs`       | COUNT agent_runs              | 日/小时  |
| `p50_pipeline_ms`     | PERCENTILE(duration_ms, 0.5)  | 日/小时  |
| `p95_pipeline_ms`     | PERCENTILE(duration_ms, 0.95) | 日/小时  |
| `pipeline_error_rate` | COUNT(failed) / COUNT(\*)     | 日       |

#### 质量指标

| 指标名                  | 计算方式                                 |
| ----------------------- | ---------------------------------------- |
| `hitl_rate`             | PENDING_REVIEW / total tickets（日统计） |
| `auto_draft_rate`       | AUTO_DRAFT / total（HITL 率的补集）      |
| `draft_acceptance_rate` | approved / AUTO_DRAFT                    |
| `edit_rate`             | was_edited=true / approved               |
| `escalation_rate`       | ESCALATED / total                        |
| `fallback_rate`         | draft_type=template / total              |
| `avg_edit_distance`     | AVG(edit_distance) WHERE was_edited=true |

#### 检索指标

| 指标名                        | 计算方式                             |
| ----------------------------- | ------------------------------------ |
| `retrieval_quality_good_rate` | quality=good / total                 |
| `rewrite_trigger_rate`        | rewrite_count > 0 / total            |
| `low_kb_coverage_rate`        | quality=empty / total（KB 盲区信号） |

#### Token 消耗

| 指标名                    | 计算方式                          |
| ------------------------- | --------------------------------- |
| `daily_prompt_tokens`     | SUM(total_prompt_tokens) 按日     |
| `daily_completion_tokens` | SUM(total_completion_tokens) 按日 |
| `avg_tokens_per_ticket`   | 日均 token / 日均工单数           |

---

### 4.2 First Response Time

定义：从工单创建到 `draft_content` 可用的时间。

- **AUTO_DRAFT 路径：** `agent_runs.completed_at - tickets.created_at`
- **HITL 路径（人工介入前）：** `pause_for_human_review` 节点完成时 - `tickets.created_at`
- **真实 Resolution Time：** `tickets.resolved_at - tickets.created_at`

```sql
SELECT
    AVG(JULIANDAY(ar.completed_at) - JULIANDAY(t.created_at)) * 86400 AS avg_first_response_sec,
    COUNT(*) AS count
FROM tickets t
JOIN agent_runs ar ON ar.ticket_id = t.id
WHERE ar.status = 'COMPLETED'
AND t.status IN ('AUTO_DRAFT', 'APPROVED', 'RESOLVED')
AND t.created_at >= DATE('now', '-7 days')
```

---

### 4.3 Resolution Time

定义：从工单创建到 `RESOLVED` 状态的时间（包含人工处理时间）。

```sql
SELECT
    AVG(JULIANDAY(resolved_at) - JULIANDAY(created_at)) * 86400 AS avg_resolution_sec,
    PERCENTILE(JULIANDAY(resolved_at) - JULIANDAY(created_at), 0.5) * 86400 AS p50_sec,
    PERCENTILE(JULIANDAY(resolved_at) - JULIANDAY(created_at), 0.95) * 86400 AS p95_sec
FROM tickets
WHERE status = 'RESOLVED'
AND resolved_at IS NOT NULL
AND created_at >= DATE('now', '-30 days')
```

---

### 4.4 Metrics API

```
GET /eval/summary?from=2026-03-01&to=2026-03-29

Response:
{
  "period": {"from": "2026-03-01", "to": "2026-03-29"},
  "tickets": {
    "total": 1250,
    "by_status": {"RESOLVED": 980, "APPROVED": 120, "PENDING_REVIEW": 80, ...}
  },
  "pipeline": {
    "success_rate": 0.97,
    "p50_duration_ms": 3800,
    "p95_duration_ms": 12400,
    "error_rate": 0.03
  },
  "quality": {
    "hitl_rate": 0.35,
    "draft_acceptance_rate": 0.73,
    "edit_rate": 0.28,
    "escalation_rate": 0.08,
    "fallback_rate": 0.06
  },
  "retrieval": {
    "quality_good_rate": 0.80,
    "rewrite_trigger_rate": 0.12,
    "low_kb_coverage_rate": 0.08
  },
  "tokens": {
    "total_prompt": 1520400,
    "total_completion": 230800,
    "avg_per_ticket": 1401
  }
}
```

---

## 五、Phase 4 可观测性实际实现状态

> 版本：0.2.0（Phase 4 完成时更新）

### Layer 1 — 结构化日志 ✅ 已实现

- 日志格式：Python `logging` 模块 + JSON 格式化，写 stdout
- 覆盖：所有 pipeline 节点通过 `logging.getLogger(__name__)` 记录关键事件
- 级别配置：`LOG_LEVEL` 环境变量（默认 `INFO`，调试时改 `DEBUG`）
- **注意：** 日志中不记录 `customer_email` 等 PII 字段（见 security 文档）

### Layer 2 — DB Trace ✅ 已实现

- `agent_runs` 表：每次 pipeline 执行一条记录（run_id, ticket_id, status, started_at, completed_at, error）
- `agent_steps` 表：每个节点一条 span（node_name, sequence_order, duration_ms, input_summary, output_summary, llm_model, prompt_tokens, completion_tokens, error）
- `eval_results` 表（Phase 4 新增）：每次 pipeline 后自动写入 eval 指标快照
- 查询：`GET /eval/summary` 从 `eval_results` 聚合，`GET /audit` 从 `audit_events` 聚合

### Layer 3 — Metrics ⏳ 部分实现

| 指标类别                        | 实现状态                            | 说明                              |
| ------------------------------- | ----------------------------------- | --------------------------------- |
| 运营指标（HITL 率、草稿接受率） | ✅ `GET /eval/summary` 聚合         | 按日期范围过滤                    |
| Pipeline 延时分布（p50/p95）    | ✅ `agent_runs` 表可查              | 暂无 API 暴露延时百分位数         |
| 错误率                          | ✅ `agent_runs.status=FAILED` 可查  | 暂无 API 聚合                     |
| 检索质量分布                    | ✅ `eval_results.retrieval_quality` | 通过 `/eval/summary` 暴露         |
| Prometheus 指标导出             | ❌ 未实现                           | 计划 Phase 5 添加 `/metrics` 端点 |
| Grafana Dashboard               | ❌ 未实现                           | 依赖 Prometheus                   |
| OpenTelemetry Trace             | ❌ 未实现                           | 目前用 DB trace 替代              |

### 当前监控路径（MVP）

```
生产告警路径（当前）：
  DB 查询 eval_results → 发现 HITL 率飙高 → 人工排查 agent_steps

计划升级路径：
  Prometheus scrape /metrics
      → Grafana 实时 dashboard
      → AlertManager → Slack/PagerDuty
```

}

````

---

## 五、结构化日志规范

### 5.1 日志格式

所有日志输出为 JSON Lines（每行一个 JSON 对象），写 stdout：

```json
{
  "timestamp": "2026-03-29T14:30:01.234Z",
  "level": "INFO",
  "service": "support-ops-agent",
  "component": "pipeline.classify_ticket",
  "trace_id": "run-uuid",
  "ticket_id": "t-uuid",
  "event": "node_completed",
  "duration_ms": 680,
  "data": {
    "category": "billing",
    "confidence": 0.91
  }
}
````

### 5.2 必须出现在日志中的事件

| event 值             | 触发时机                   | 必含字段                                             |
| -------------------- | -------------------------- | ---------------------------------------------------- |
| `pipeline_started`   | agent_worker 启动 pipeline | ticket_id, run_id                                    |
| `node_started`       | 每个节点开始前             | node_name, sequence_order                            |
| `node_completed`     | 每个节点结束后             | node_name, duration_ms, output_summary               |
| `node_failed`        | 节点抛出未捕获异常         | node_name, error, stack_trace                        |
| `llm_call`           | 每次 LLM API 调用          | model, prompt_tokens, completion_tokens, duration_ms |
| `retrieval_call`     | ChromaDB 查询              | query_preview, n_results, filter                     |
| `hitl_triggered`     | decide_next_step 决定 HITL | hitl_reason, secondary_reasons                       |
| `pipeline_completed` | pipeline 成功结束          | final_status, total_ms, total_tokens                 |
| `pipeline_failed`    | pipeline 失败退出          | error, last_node                                     |

### 5.3 禁止出现在日志中的内容

安全日志规范（详见 `security-and-permissions.md`）：

- 不记录 ticket body 完整内容（仅记录前100字的 preview）
- 不记录客户 email（记录其 SHA-256 hash 用于关联）
- 不记录 LLM 完整 prompt（仅记录 prompt_tokens 数量）
- 不记录 API Key

---

## 六、Trace Viewer（前端页面）

Trace Viewer 是 Eval Dashboard 中的一个页面，操作员和管理员均可访问。

### 6.1 页面布局

```
┌─────────────────────────────────────────────────────────┐
│ Ticket #a1b2  "Request for refund"  [APPROVED]          │
├──────────────┬──────────────────────────────────────────┤
│ Steps (左栏) │ Step Detail (右栏)                        │
│              │                                           │
│ ① ingest     │ classify_ticket                          │
│ ② normalize  │ ─────────────────                        │
│ ③ classify ← │ Input                                    │
│ ④ priority   │   normalized_body: "I want a refund..."  │
│ ⑤ risk       │                                           │
│ ⑥ route      │ Output                                   │
│ ⑦ retrieve   │   category: billing                      │
│ ⑧ grade      │   sub_category: refund_request           │
│ ⑨ draft      │   confidence: 0.91                       │
│ ⑩ policy     │   reasoning: "Subject clearly..."        │
│ ⑪ decide     │                                           │
│ ⑫ finalize   │ Performance                              │
│              │   duration: 680ms                         │
│              │   LLM: qwen-plus                          │
│              │   tokens: 340 prompt / 28 completion      │
└──────────────┴──────────────────────────────────────────┘
```

### 6.2 颜色编码

- 🔵 蓝色：规则节点（无 LLM 调用）
- 🟡 黄色：LLM 节点
- 🔴 红色：副作用节点（DB 写入）
- 🔴 红色边框：失败节点

---

## 七、告警规则

MVP 阶段通过日志扫描实现，不依赖外部告警系统：

| 告警条件                                | 级别     | 响应动作           |
| --------------------------------------- | -------- | ------------------ |
| `pipeline_error_rate > 0.05`（5min 内） | CRITICAL | 通知 admin         |
| `p95_pipeline_ms > 30000`               | WARNING  | 调查 LLM 延时      |
| `hitl_rate > 0.60`（1h 内）             | WARNING  | 检查分类质量       |
| `low_kb_coverage_rate > 0.20`           | WARNING  | KB 内容分析        |
| `policy_flag_recall_regression`         | CRITICAL | 阻断部署           |
| `llm_call` 无响应 > 10s                 | WARNING  | 检查 DashScope API |
