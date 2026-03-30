# Support Ops Agent — 检索策略 & Human-in-the-loop 设计

**版本：** 0.1.0  
**日期：** 2026-03-29  
**配套文档：** `workflow.md`（节点定义）、`state-contract.md`（状态契约）

---

## 一、知识库检索策略

### 1.1 知识域（Knowledge Domains）

KB 被划分为 **5 个域**，每个域对应一组 `knowledge_sources.name` 值：

| 域 ID       | 显示名     | 包含的数据源（`source` 字段）                        | 典型问题场景                           |
| ----------- | ---------- | ---------------------------------------------------- | -------------------------------------- |
| `billing`   | 账单与退款 | `billing-faq`, `refund-policy`, `subscription-guide` | 退款、账单问题、订阅更改               |
| `account`   | 账号与安全 | `account-faq`, `security-policy`, `data-handling`    | 登录问题、密码重置、账号锁定、数据删除 |
| `technical` | 技术支持   | `api-docs`, `integration-guide`, `troubleshooting`   | Bug、集成问题、性能问题                |
| `shipping`  | 物流与配送 | `shipping-policy`, `returns-guide`                   | 配送延迟、错误商品、丢包、退货         |
| `general`   | 通用文档   | `company-policy`, `service-terms`, `product-guide`   | 投诉、反馈、一般咨询                   |

**路由规则（`route_knowledge_domain` 节点）：**

```python
DOMAIN_MAP = {
    "billing": "billing",
    "account": "account",
    "technical": "technical",
    "shipping": "shipping",
    "general": "general",
}

def route_to_domain(category: str) -> str:
    return DOMAIN_MAP.get(category, "general")
```

### 1.2 ChromaDB 元数据过滤

每个知识域对应预定义的 `metadata_filter`：

```python
DOMAIN_METADATA_FILTERS = {
    "billing":   {"source": {"$in": ["billing-faq", "refund-policy", "subscription-guide"]}},
    "account":   {"source": {"$in": ["account-faq", "security-policy", "data-handling"]}},
    "technical": {"source": {"$in": ["api-docs", "integration-guide", "troubleshooting"]}},
    "shipping":  {"source": {"$in": ["shipping-policy", "returns-guide"]}},
    "general":   {"source": {"$in": ["company-policy", "service-terms", "product-guide"]}},
}
```

**过滤说明：**

- 过滤器作为 ChromaDB `where` 参数传入
- 如果知识域为 `None`（路由失败），使用 `None` filter（全库搜索，退化方案）
- Sub-category 精细化过滤：未来版本可以在元数据添加 `sub_category` 字段实现二级过滤，MVP 中不引入

---

### 1.3 检索 Query 构建

`retrieve_knowledge` 节点构建检索 query 的策略：

```python
def build_retrieval_query(state: TicketState) -> str:
    """
    优先使用 rewritten_query（rewrite_query_if_needed 已输出的情况下），
    其次使用 intent_summary（normalize_ticket 的输出），
    最后退化到 subject + body[:200] 的拼接。
    """
    if state.get("rewritten_query"):
        return state["rewritten_query"]
    if state.get("intent_summary"):
        return state["intent_summary"]
    raw = f"{state['subject']} {state['body'][:200]}"
    return raw.strip()
```

**设计原则：**

- 使用 `intent_summary` 而非原始 body：压缩后的 1-2 句诉求摘要比完整 body 检索效果更好
- 不使用 embedding 缓存（MVP 阶段），每次实时 embed
- Query 长度上限：512 tokens（DashScope text-embedding-v1 限制）

---

### 1.4 检索执行

```python
async def retrieve_knowledge(state: TicketState) -> dict:
    query = build_retrieval_query(state)
    filter_ = state.get("metadata_filter")

    results = await chroma_client.query(
        collection_name="kb_docs",
        query_texts=[query],
        n_results=6,          # 固定取 top-6
        where=filter_,        # 可为 None（全库）
        include=["documents", "metadatas", "distances"]
    )

    chunks: list[Chunk] = []
    for doc, meta, dist in zip(results["documents"][0],
                                results["metadatas"][0],
                                results["distances"][0]):
        chunks.append(Chunk(
            id=meta["chunk_id"],
            content=doc,
            source=meta["source"],
            doc_id=meta["doc_id"],
            chunk_index=meta["chunk_index"],
            similarity=1.0 - dist,   # ChromaDB 返回 cosine distance，转换为 similarity
        ))

    return {
        "retrieved_chunks": chunks,
        "retrieval_query": query,
    }
```

**参数说明：**

- `n_results=6`：取 6 个候选 chunk，交给 LLM grading 进一步筛选
- similarity 转换：`similarity = 1.0 - cosine_distance`（ChromaDB 默认返回 distance）
- 如果结果少于 6 个（KB 内容匮乏），不报错，直接返回实际数量

---

### 1.5 相关性 Grading（grade_retrieval 节点）

**为什么不直接使用 similarity 分数？**

Similarity（向量余弦相似度）衡量的是"语义接近"，而不是"回答这个问题的有用程度"。一段与问题语义相近但没有答案的 chunk 也会有高 similarity，需要 LLM 进行 relevance 评估。

```python
GRADE_PROMPT = """
你是一个检索质量评估助手。请评估以下 KB 段落是否能帮助回答用户问题。

用户问题：
{query}

KB 段落：
{chunk_content}

请返回 JSON：
- relevance_score: 0.0-1.0 （0=完全无关，1=完全有用）
- relevance_reason: 简短说明（最多 100 字）
"""
```

**质量判断规则（在节点内，不调用 LLM）：**

```python
def assess_retrieval_quality(graded_chunks: list[GradedChunk]) -> str:
    usable = [c for c in graded_chunks if c.relevance_score >= 0.4]
    if len(usable) == 0:
        return "empty"
    if len(usable) >= 2:
        return "good"
    return "poor"   # 只有 1 个可用 chunk
```

| 质量等级 | 条件                         | 后续行为                                       |
| -------- | ---------------------------- | ---------------------------------------------- |
| `good`   | ≥ 2 个 chunk relevance ≥ 0.4 | 正常进入 draft_response                        |
| `poor`   | 1 个 chunk relevance ≥ 0.4   | 进入 `rewrite_query_if_needed`（如果未重写过） |
| `empty`  | 0 个 chunk relevance ≥ 0.4   | 进入 `rewrite_query_if_needed`（如果未重写过） |

---

### 1.6 Query 重写策略（rewrite_query_if_needed 节点）

**触发条件：** `retrieval_quality in ["poor", "empty"]` AND `rewrite_count < 1`

**做什么：**

1. LLM 分析原始 query + 检索结果（或空结果），生成一个更精准的检索 query
2. 将重写次数 `rewrite_count += 1`
3. 返回 `rewritten_query`，pipeline 回到 `retrieve_knowledge` 重试

**`rewrite_query_if_needed` 节点输出：**

```python
{
    "rewritten_query": "How do I request a refund for a subscription within 7 days?",
    "rewrite_reasoning": "Original query too broad, narrowing to 7-day refund window",
    "rewrite_count": 1,  # 累加 reducer
}
```

**Loop 防止：** `rewrite_count` 上限为 **1 次**。重写后无论检索质量如何，都不再重写（避免无限循环）。

**重写后流程：**

```
rewrite_query_if_needed
    ↓ (rewrite_count < 1)
retrieve_knowledge   ← 使用 rewritten_query
    ↓
grade_retrieval
    ↓
draft_response       ← 即使 quality 仍 poor/empty，也继续
```

---

### 1.7 引用格式

**草稿中的引用标注方式：**

使用行内 `[N]` 格式，文末 `[[CITATIONS]]` 区块：

```
根据我们的退款政策[1]，购买后 7 天内可以申请全额退款。
如需发起退款，请提供订单号[2]。

[[CITATIONS]]
[1] refund-policy, 第 2 段
[2] billing-faq, 第 5 段
```

**`CitationRef` 结构：**

```python
{
    "citation_label": "[1]",   # 行内使用的标签
    "source": "refund-policy", # knowledge_sources.name
    "chunk_id": "abc-123",     # knowledge_chunks.id（用于溯源）
    "display": "refund-policy, 第 2 段"  # 展示文本
}
```

**引用最大数量：** 3 个（超出 3 个引用会使草稿信息密度过高）

---

### 1.8 低覆盖度 fallback

当草稿生成时没有有效 KB 支撑（`retrieval_quality = "empty"` 且重写后仍无结果）：

1. `draft_response` 节点在 prompt 中标注：_"KB 无相关内容，请根据通用支持原则生成安抚性回复"_
2. 草稿 `draft_type = "template"`（非 LLM 知识驱动）
3. `has_kb_support = False`
4. `decide_next_step` 节点检测到 `retrieval_quality == "empty"` AND `has_kb_support == False`，触发 HITL，reason = `"low_kb_coverage"`

---

## 二、Human-in-the-loop 设计

### 2.1 HITL 触发条件

HITL 触发由 `decide_next_step` 节点（**纯规则节点，不调用 LLM**）判断。

**触发矩阵：**

| 条件                      | 检查字段                                                     | reason 值         | 示例                  |
| ------------------------- | ------------------------------------------------------------ | ----------------- | --------------------- |
| 存在 blocking policy flag | `len(blocking_flags) > 0`                                    | `policy_block`    | 草稿含 PII 或法律承认 |
| 高风险工单                | `risk_level in ["HIGH"]`                                     | `high_risk`       | 欺诈风险、舆情风险    |
| 紧急工单                  | `priority == "URGENT"`                                       | `urgent`          | 客户标记紧急          |
| 分类置信度低              | `classification_confidence < HITL_CONFIDENCE_THRESHOLD`      | `low_confidence`  | 分类模糊、跨类型问题  |
| KB 覆盖度低               | `retrieval_quality == "empty"` AND `has_kb_support == False` | `low_kb_coverage` | KB 无相关内容         |

`HITL_CONFIDENCE_THRESHOLD` 默认值：**0.75**，通过 `PATCH /admin/settings` 可调整。

**多条件判断顺序（优先级从高到低）：**

```python
def decide(state: TicketState, config: AgentConfig) -> dict:
    secondary_reasons = []

    # 按优先级检查所有 HITL 条件
    primary_reason = None

    if state["blocking_flags"]:
        primary_reason = "policy_block"
    elif state["risk_level"] == "HIGH":
        primary_reason = "high_risk"
    elif state["priority"] == "URGENT":
        primary_reason = "urgent"
    elif (state["classification_confidence"] or 1.0) < config.hitl_threshold:
        primary_reason = "low_confidence"
    elif state["retrieval_quality"] == "empty" and not state.get("has_kb_support", True):
        primary_reason = "low_kb_coverage"

    # 收集次要原因（其余满足条件的触发项）
    all_conditions = {
        "policy_block": bool(state["blocking_flags"]),
        "high_risk": state["risk_level"] == "HIGH",
        "urgent": state["priority"] == "URGENT",
        "low_confidence": (state["classification_confidence"] or 1.0) < config.hitl_threshold,
        "low_kb_coverage": state["retrieval_quality"] == "empty",
    }
    secondary_reasons = [
        r for r, triggered in all_conditions.items()
        if triggered and r != primary_reason
    ]

    if primary_reason:
        return {
            "next_step": "HITL",
            "hitl_reason": primary_reason,
            "secondary_hitl_reasons": secondary_reasons,
        }

    return {
        "next_step": "AUTO_DRAFT",
        "hitl_reason": None,
        "secondary_hitl_reasons": [],
    }
```

---

### 2.2 HITL 暂停机制

**`pause_for_human_review` 是 pipeline 的终止节点（非真正的 LangGraph interrupt）。**

MVP 不使用 LangGraph 的 `interrupt()` 原语（需要持久化 checkpoint），而是：

1. `pause_for_human_review` 节点将 pipeline 标记完成，并在 DB 中记录 `agent_runs.status = COMPLETED`
2. Ticket 状态更新为 `PENDING_REVIEW`
3. 人工审批完成后，通过 `POST /tickets/{id}/reviews` API 触发新的、独立的 `apply_human_review` 动作

**这不是同一条 pipeline 的"恢复"，而是 pipeline 完成后，由 API 触发新的动作。**

```
Pipeline run (COMPLETED at pause_for_human_review)
    ↓
ticket.status = PENDING_REVIEW
    ↓
Operator 查看草稿，执行操作
    ↓
POST /tickets/{id}/reviews → agent_worker.apply_human_review()
```

---

### 2.3 审批动作

操作员可执行的 3 种动作：

#### 2.3.1 APPROVE（批准）

```
POST /tickets/{ticket_id}/reviews
{
  "action": "approve",
  "version": 3,                  // 乐观锁
  "edit_content": "修改后的草稿",  // 可选，不填则使用原草稿
  "comment": "Looks good"        // 可选备注
}
```

**流程：**

1. 比较 `edit_content` 与 `draft_content`，计算 `was_edited` 和 `edit_distance`（Levenshtein）
2. 更新 `ticket_drafts.approved = true`
3. 写 `ticket_reviews`（action=approve, actor, comment, edit_distance）
4. 更新 `eval_runs.operator_action = "approve"`
5. 更新 `tickets.status = APPROVED`
6. 写 `audit_events`（actor, action="REVIEW_APPROVED"）

#### 2.3.2 ESCALATE（升级）

```
POST /tickets/{ticket_id}/reviews
{
  "action": "escalate",
  "version": 3,
  "escalation_reason": "Legal team needs to review this",
  "assignee_id": "user-uuid-xxxx"  // 可选，指定接手人
}
```

**流程：**

1. 更新 `tickets.status = ESCALATED`
2. 更新 `tickets.assignee_id`（如果提供）
3. 写 `ticket_reviews`（action=escalate, escalation_reason）
4. 更新 `eval_runs.operator_action = "escalate"`
5. 写 `audit_events`（action="REVIEW_ESCALATED", detail 含 reason）

#### 2.3.3 REJECT（退回，要求人工处理）

```
POST /tickets/{ticket_id}/reviews
{
  "action": "reject",
  "version": 3,
  "reject_reason": "Agent misclassified this ticket"
}
```

**流程：**

1. 更新 `tickets.status = OPEN`（退回初始状态，允许重新提交 agent run）
2. 写 `ticket_reviews`（action=reject, reject_reason）
3. 更新 `eval_runs.operator_action = "reject"`
4. 写 `audit_events`（action="REVIEW_REJECTED", detail 含 reason）
5. 操作员可选择手动编辑草稿并 RESOLVE，或触发新的 agent run

---

### 2.4 审批数据记录

每次 HITL 动作完整记录在 3 个地方：

#### `ticket_reviews` 表

```sql
INSERT INTO ticket_reviews (
    id, ticket_id, reviewer_id, action,
    edit_content, was_edited, edit_distance,
    escalation_reason, comment, created_at
) VALUES (...)
```

| 字段            | 说明                                                                           |
| --------------- | ------------------------------------------------------------------------------ |
| `action`        | `approve\|escalate\|reject`                                                    |
| `was_edited`    | `edit_content IS NOT NULL AND edit_distance > 0`                               |
| `edit_distance` | Levenshtein distance（Python `Levenshtein` 包），`edit_content` 为 None 时为 0 |

#### `eval_runs` 表

```sql
UPDATE eval_runs
SET operator_action = ?,
    hitl_triggered = TRUE,
    hitl_reason = ?,
    was_edited = ?,
    edit_distance = ?
WHERE run_id = ?
```

**`eval_runs` 用于后续 eval 分析：**

- 哪种触发原因下人工修改比例最高？
- 置信度分布与 approve/reject 率的相关性？
- 哪类 ticket 的草稿质量最差？

#### `audit_events` 表

```sql
INSERT INTO audit_events (
    id, ticket_id, actor, action, detail, created_at
) VALUES (
    gen_uuid(),
    ticket_id,
    'operator:a3b4xxxx',   -- actor 是字符串，不是 FK
    'REVIEW_APPROVED',
    '{"edit_distance": 23, "comment": "Looks good"}',
    now()
)
```

`audit_events` 是 **append-only**，任何时候不允许 UPDATE/DELETE。

---

### 2.5 `edit_distance` 计算

```python
from Levenshtein import distance as levenshtein_distance

def compute_edit_distance(original: str | None, edited: str | None) -> int:
    if not original or not edited:
        return 0
    if original == edited:
        return 0
    # 对于长文本，使用前 500 字符计算（防止超大草稿导致 O(n²) 计算）
    a = original[:500]
    b = edited[:500]
    return levenshtein_distance(a, b)

def compute_was_edited(original: str | None, edited: str | None) -> bool:
    if not edited:
        return False
    return (original or "") != edited
```

---

### 2.6 并发审批保护（乐观锁）

```
Operator A 看到 ticket.version = 3
Operator B 看到 ticket.version = 3

Operator A 先提交 approve, version=3    → 成功，version 变为 4
Operator B 提交 escalate, version=3    → 后端检测 version 不符，返回 409

{
  "error": "CONCURRENT_MODIFICATION",
  "message": "Ticket was modified by another user. Please refresh and retry.",
  "trace_id": "..."
}
```

前端收到 409 后，自动刷新 ticket 详情，显示最新状态。

---

### 2.7 HITL 相关 UI 交互规范（来自 ui-spec.md 摘要）

- **不使用 Modal 弹窗**：操作在 Ticket Detail 右侧面板（Operator Actions Panel）内联展开
- **Evidence Panel 是一等公民**：与草稿并排展示，不是折叠面板
- **HITL Reason Badge**：显示在工单状态旁，解释为什么需要人工验证
- 审批表单包含：
  - 可编辑的草稿文本区
  - approve / escalate / reject 按钮（互斥）
  - 备注/原因文本框（escalate/reject 时必填）
- 操作提交后，使用乐观 UI 更新状态，同时后端验证（5s polling 刷新）

---

### 2.8 HITL 触发率统计（Eval Dashboard 数据来源）

通过 `eval_runs` 聚合提供以下指标：

```sql
-- HITL 触发率
SELECT
    COUNT(*) FILTER (WHERE hitl_triggered = TRUE) * 100.0 / COUNT(*) AS hitl_rate,
    hitl_reason,
    COUNT(*) AS count
FROM eval_runs
GROUP BY hitl_reason
ORDER BY count DESC;

-- 草稿修改率（approve 路径中）
SELECT
    COUNT(*) FILTER (WHERE was_edited = TRUE) * 100.0 /
    COUNT(*) FILTER (WHERE operator_action = 'approve') AS edit_rate
FROM eval_runs
WHERE operator_action = 'approve';

-- 分类置信度分布
SELECT
    ROUND(classification_confidence, 1) AS confidence_bucket,
    COUNT(*) AS tickets,
    AVG(edit_distance) AS avg_edit_distance
FROM eval_runs
GROUP BY confidence_bucket
ORDER BY confidence_bucket;
```

---

## 三、检索 + HITL 联动完整流程

```
retrieve_knowledge       → n=6 chunks, similarity scores
    ↓
grade_retrieval          → LLM 评分，retrieval_quality=good/poor/empty
    ↓ poor/empty, rewrite_count<1
rewrite_query_if_needed  → rewritten_query
    ↓ rewrite_count>=1 OR quality=good
draft_response           → has_kb_support, draft_content, citations
    ↓
policy_check             → blocking_flags, warning_flags
    ↓
decide_next_step (规则)
    ↓ blocking_flags | high_risk | urgent | low_conf | low_kb_coverage
pause_for_human_review
    ↓ (pipeline COMPLETED, ticket=PENDING_REVIEW)
    ┆
    ┆ [Operator 查看 Evidence Panel + Draft]
    ┆
POST /tickets/{id}/reviews
    ↓ action=approve
apply_human_review        → ticket=APPROVED, eval_runs updated
    ↓
finalize_ticket           → audit_event written, pipeline status COMPLETED
    ↓ action=escalate
apply_human_review        → ticket=ESCALATED, assignee_id set
    ↓ action=reject
apply_human_review        → ticket=OPEN, ops manually handles
```

---

## 四、配置参数汇总

| 参数名                       | 默认值 | 可调整方式              | 说明                      |
| ---------------------------- | ------ | ----------------------- | ------------------------- |
| `HITL_CONFIDENCE_THRESHOLD`  | `0.75` | `PATCH /admin/settings` | 低于此值触发 HITL         |
| `KB_RETRIEVAL_N_RESULTS`     | `6`    | 代码                    | 向量搜索返回 top-k 数     |
| `KB_GRADE_MIN_RELEVANCE`     | `0.4`  | 代码                    | grade < this → 视为不可用 |
| `KB_GOOD_QUALITY_MIN_CHUNKS` | `2`    | 代码                    | ≥ 2 可用 chunk = good     |
| `KB_MAX_CITATIONS`           | `3`    | 代码                    | 草稿最多引用 3 个 chunk   |
| `QUERY_REWRITE_MAX_ATTEMPTS` | `1`    | 代码                    | 最多重写 1 次             |
| `DRAFT_MAX_CHARS`            | `1000` | 代码                    | 草稿最大字符数            |

---

## PHASE 3 ACTUAL IMPLEMENTATION

**版本: 0.3.0**

### Retrieval (packages/retrieval/)

**client.py** - ChromaDB PersistentClient singleton
- Test mode: TESTING=1 or DATABASE_URL contains :memory: -> ephemeral in-memory client
- ingest_chunks(chunks, collection_name) -> upsert to ChromaDB
- delete_document_chunks(doc_id, collection_name) -> delete by metadata filter
- reset_client() -> for test isolation

**search.py** - search_kb(query, n_results=5, metadata_filter=None)
1. Embed query via DashScope text-embedding-v1 (/embeddings API)
2. collection.query(query_embeddings=[vec], n_results=n, where=filter)
3. Fallback: if embedding fails -> collection.query(query_texts=[query])
4. Never raises - returns [] on any error
5. similarity = 1.0 - distance (cosine space)

### Knowledge Service (apps/api/services/knowledge_service.py)

- create_source(name, domain, description) -> KnowledgeSource
- ingest_document(source_id, title, content, bg_tasks) -> KnowledgeDocument (idempotent by SHA-256)
  - Idempotency: get_document_by_hash() -> if exists return it unchanged
  - Background: _background_ingest() -> chunk -> embed -> ingest_chunks() -> status=INDEXED
- _chunk_text(text, chunk_size=800, overlap=120) -> list[str]
  - Splits on double-newline (paragraphs), falls back to sentence split
  - Each chunk: overlap= last 120 chars of previous chunk prepended
- _get_embeddings(texts) -> batched DashScope (25 per batch)

### HITL Triggers (decide_next_step)

Priority (top to bottom):
1. blocking_flags non-empty -> HITL
2. risk_flags contain LEGAL_THREAT or PII_DETECTED -> HITL
3. priority == URGENT -> HITL
4. confidence < hitl_confidence_threshold (default 0.75) -> HITL
5. retrieval_quality == poor or empty -> HITL
Otherwise -> AUTO_DRAFT

### Review Service (apps/api/services/review_service.py)

- escalate action requires escalate_reason (422 if missing)
- approve action: creates TicketMessage(direction=outbound) in thread
- All actions: append-only AuditEvent with richer detail field (json)
- Validates ticket version for optimistic concurrency

### Traces API (apps/api/routers/traces.py)

- GET /traces/{ticket_id} -> unified timeline sorted by created_at
  - Combines: audit events + agent steps + drafts list + reviews list
  - TimelineEvent.type: audit | agent_step
- GET /traces/{ticket_id}/review -> compact view
  - latest_draft: most recent TicketDraft
  - reviews: all TicketReview records