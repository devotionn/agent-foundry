# Support Ops Agent — Agent 工作流设计

**版本：** 0.3.0 (Phase 3)  
**日期：** 2026-03-29 (updated Phase 3)  
**配套文档：** `state-contract.md`、`retrieval-and-hitl.md`

---

## 一、为什么这不是 RAG，而是 Case Workflow Agent

### 1.1 根本区别

| 维度         | 简单 RAG                        | Case Workflow Agent                                    |
| ------------ | ------------------------------- | ------------------------------------------------------ |
| **处理对象** | 用户输入的 query                | 一个有生命周期的 ticket（工单）                        |
| **执行模式** | 单轮：输入 → 检索 → 生成 → 输出 | 多阶段：ticket 状态驱动，跨越多次 API 调用             |
| **状态**     | 无状态                          | 有状态：ticket_id、run_id、每步输出都持久化            |
| **决策**     | 生成文本                        | 做出结构化决策（分类、优先级、风险评分、路由到哪个人） |
| **人工介入** | 不涉及                          | 核心流程节点，不是 fallback                            |
| **失败处理** | 返回错误                        | retry → fallback → escalate → manual takeover          |
| **副作用**   | 无                              | 写 DB、写 audit_events、写 eval_signals                |
| **可观测性** | 无                              | 每个节点输出持久化到 agent_steps 表                    |

### 1.2 工作流的本质

这个 Agent 解决的不是"从文档里找答案"，而是：

> **给定一张客户工单，通过一系列有序的判断和操作，产出一个可供操作员快速决策的方案包（classified + prioritized + evidence-backed draft），并在必要时暂停等待人工介入。**

整个工作流是一个**条件状态机**，每个节点的输出决定下一个节点是什么。

---

## 二、节点全景图

```
                         ┌──────────────────────────────────────────┐
                         │        AGENT PIPELINE                    │
                         └──────────────────────────────────────────┘

 [TICKET INPUT]
      │
      ▼
 ┌────────────┐
 │  ingest    │  规则节点：验证和结构化输入，写初始 agent_step
 │  _ticket   │
 └─────┬──────┘
       │
       ▼
 ┌────────────┐
 │ normalize  │  LLM 节点：语言归一化、去 PII 脱敏（可选）、提取关键意图
 │  _ticket   │
 └─────┬──────┘
       │
       ▼
 ┌────────────┐
 │ classify   │  LLM 节点（结构化输出）：category + sub_category + confidence
 │  _ticket   │
 └─────┬──────┘
       │
       ▼
 ┌────────────┐    ┌────────────┐
 │   score    │    │   score    │  并行执行（LangGraph: send to parallel branches）
 │  _priority │    │   _risk    │
 └─────┬──────┘    └─────┬──────┘
       └─────────┬────────┘
                 │ merge
                 ▼
 ┌──────────────────────────┐
 │  route_knowledge_domain  │  规则节点：根据 category 选择 KB collection filter
 └──────────┬───────────────┘
            │
            ▼
 ┌──────────────┐
 │   retrieve   │  副作用节点：调用 ChromaDB，返回 chunks + similarities
 │  _knowledge  │
 └──────┬───────┘
        │
        ▼
 ┌──────────────┐
 │    grade     │  LLM 节点（结构化输出）：对每个 chunk 打 relevance 分
 │  _retrieval  │
 └──────┬───────┘
        │
   ┌────┴────────────────────┐
   │ all chunks grade < 0.5? │
   └────┬──────────────┬─────┘
        │ Yes           │ No
        ▼               ▼
 ┌────────────┐   继续流程
 │  rewrite   │  LLM 节点：重写检索 query，扩展或拆分
 │  _query    │
 └──────┬─────┘
        │ retry retrieve once
        ▼ (join back)
 ┌──────────────┐
 │    draft     │  LLM 节点（结构化输出）：生成带引用的回复草稿
 │  _response   │
 └──────┬───────┘
        │
        ▼
 ┌──────────────┐
 │   suggest    │  LLM 节点（结构化输出）：建议后续操作动作
 │  _actions    │
 └──────┬───────┘
        │
        ▼
 ┌──────────────┐
 │   policy     │  规则节点：检查草稿是否满足合规/安全策略
 │   _check     │
 └──────┬───────┘
        │
        ▼
 ┌──────────────────┐
 │  decide_next     │  规则节点（核心路由）：决定进入 HITL 还是 AUTO_DRAFT
 │  _step           │
 └──────┬───────────┘
        │
   ┌────┴──────────────────────────────┐
   │                                   │
   ▼                                   ▼
 [HITL Required]                  [AUTO_DRAFT]
   │                                   │
   ▼                                   ▼
 ┌──────────────┐             ┌──────────────────┐
 │  pause_for   │             │  finalize_ticket │
 │  human_review│             │  (auto path)     │
 └──────┬───────┘             └────────┬─────────┘
        │                              │
        │ [operator submits review]    │
        ▼                              │
 ┌──────────────┐                      │
 │ apply_human  │                      │
 │  _review     │                      │
 └──────┬───────┘                      │
        │                              │
   ┌────┴──────────────┐               │
   │                   │               │
   ▼                   ▼               │
 [approve]         [escalate]          │
   │                   │               │
   ▼                   ▼               │
 ┌──────────────┐  ┌──────────────┐   │
 │  finalize    │  │  escalate    │   │
 │  _ticket     │  │  _case       │   │
 └──────┬───────┘  └──────┬───────┘   │
        │                  │           │
        └─────────┬─────────┘           │
                  │ merge               │
                  ▼                     │
 ┌───────────────────────────────────┐ │
 │         record_audit_event        │◄┘
 └──────────────┬────────────────────┘
                │
                ▼
 ┌───────────────────────────────────┐
 │         record_eval_signal        │
 └──────────────────────────────────-┘
                │
                ▼
           [PIPELINE END]
```

---

## 三、节点详细规范

### 类型标签说明

- 🔵 **规则节点**：确定性逻辑，不调用 LLM，无随机性
- 🟡 **LLM 节点**：调用语言模型，有结构化输出 schema 约束
- 🔴 **副作用节点**：写 DB / 写 audit / 调用外部服务

---

### 3.1 `ingest_ticket` 🔵 规则

**输入：** `ticket_id`, `subject`, `body`, `customer_email`, `source_channel`  
**输出：** `raw_ticket` (validated struct), `ingest_status`

**职责：**

- 验证必填字段非空
- 截断超长内容（body > 10000 字符时截断并标记 `body_truncated=True`）
- 检测语言（简单启发式：ASCII 比例）
- 写第一条 `agent_step`：`node=ingest_ticket, input=ticket_fields, output=ingest_status`

**失败策略：** 验证失败 → 立即终止 pipeline，将 run 标记为 `FAILED`，写 audit event

---

### 3.2 `normalize_ticket` 🟡 LLM

**输入：** `raw_ticket`  
**输出：** `normalized_subject`, `normalized_body`, `detected_language`, `intent_summary`

**职责：**

- 将工单内容归一化为标准书面语（保持意思不变）
- 提取 `intent_summary`：1-2 句话总结客户的核心诉求（用于后续检索 query 构造）
- 检测语言（`zh` / `en` / `other`）

**提示策略：**

- few-shot：提供 2 个例子，一个口语化客户投诉 → 规范化版本
- 结构化输出（JSON）：`{ normalized_subject, normalized_body, intent_summary, detected_language }`
- temperature: 0.0（确定性输出）

**失败策略：** LLM 调用失败 → 使用 `raw_ticket` 原文继续（不中断 pipeline，标记 `normalize_skipped=True`）

---

### 3.3 `classify_ticket` 🟡 LLM（结构化输出）

**输入：** `normalized_subject`, `normalized_body`, `intent_summary`  
**输出：** `ClassifyOutput`（见 state-contract.md）

**职责：**

- 分类到预定义 category + sub_category
- 给出 `confidence`（0.0-1.0）
- 给出分类的 `reasoning`（1-2 句说明，用于 audit）

**Category 体系（固定，不用 LLM 自由发挥）：**

```
billing
  ├── payment_failed
  ├── refund_request
  ├── invoice_question
  └── subscription_change

account
  ├── login_issue
  ├── password_reset
  ├── account_locked
  └── data_deletion_request

technical
  ├── bug_report
  ├── feature_request
  ├── integration_issue
  └── performance_issue

shipping
  ├── delivery_delay
  ├── wrong_item
  ├── lost_package
  └── return_request

general
  ├── feedback
  ├── complaint
  └── inquiry
```

**提示策略：**

- system prompt 中列出完整 category 树（不让 LLM 自由发明）
- few-shot：每个 category 1-2 个例子
- 要求返回 `category`, `sub_category`, `confidence`, `reasoning`
- temperature: 0.0

**失败策略：** 解析失败或 confidence 无法计算 → `category="general"`, `sub_category="inquiry"`, `confidence=0.0`, 标记 `classify_failed=True`

---

### 3.4 `score_priority` 🟡 LLM（并行执行）

**输入：** `normalized_body`, `category`, `sub_category`, `customer_email`  
**输出：** `PriorityOutput`

**职责：**

- 评估工单紧迫程度：`LOW / MEDIUM / HIGH / URGENT`
- `URGENT` 触发条件（规则优先，LLM 辅助）：
  - 关键词匹配：`service down`, `data breach`, `payment fraud`, `account hacked`
  - sub_category 属于：`bug_report` + 关键词 `production` / `all users`
- `HIGH` 及以上：给出 `urgency_reason`

**混合策略：**

1. 先用规则检测强信号词汇 → 若命中 `URGENT` 规则，直接输出，不调 LLM
2. 无强信号 → 调 LLM 推断优先级

**失败策略：** 失败 → 默认 `MEDIUM`

---

### 3.5 `score_risk` 🔵 规则 + 🟡 LLM（并行执行）

**输入：** `normalized_body`, `category`, `sub_category`  
**输出：** `RiskOutput`

**风险维度：**

| 维度                | 说明                         | 检测方式                                        |
| ------------------- | ---------------------------- | ----------------------------------------------- |
| `legal_risk`        | 涉及合同纠纷、诉讼威胁       | 规则：关键词（"lawyer", "lawsuit", "sue"）      |
| `reputational_risk` | 客户威胁公开投诉/社交媒体    | 规则：关键词（"Twitter", "公众号", "媒体曝光"） |
| `fraud_risk`        | 涉嫌欺诈或账号盗用           | LLM 判断（规则难以覆盖）                        |
| `data_risk`         | 涉及个人数据泄露或删除要求   | 规则：GDPR 关键词（"delete my data", "GDPR"）   |
| `vip_risk`          | 重要客户（企业级、大额消费） | 规则：email 域名白名单（未来）                  |

**输出：**

```json
{
  "risk_flags": ["legal_risk", "reputational_risk"],
  "risk_level": "HIGH", // NONE | LOW | MEDIUM | HIGH
  "requires_human": true, // 任一 HIGH 风险维度 → true
  "risk_summary": "..."
}
```

**失败策略：** 失败 → `risk_level="NONE"`, `requires_human=false`（保守策略，让后续 confidence 判断兜底）

---

### 3.6 `route_knowledge_domain` 🔵 规则

**输入：** `category`, `sub_category`  
**输出：** `knowledge_domain`, `metadata_filter`

**职责：**

- 根据分类结果决定检索哪个 KB 子域
- 输出 ChromaDB metadata filter 参数

**路由表（固定映射，不用 LLM）：**

```
billing.*         → domain="billing"    filter={"source": ["billing-faq", "refund-policy"]}
account.*         → domain="account"    filter={"source": ["account-reset"]}
technical.*       → domain="technical"  filter={"source": ["technical-troubleshooting"]}
shipping.*        → domain="shipping"   filter={"source": ["shipping-policy"]}
general.*         → domain="general"    filter=None  (全库检索)
```

**这一步存在的理由：** 不做全库检索，减少噪声 chunk，提升 retrieval precision。

---

### 3.7 `retrieve_knowledge` 🔴 副作用

**输入：** `intent_summary`, `normalized_subject`, `knowledge_domain`, `metadata_filter`  
**输出：** `retrieved_chunks: list[Chunk]`

**检索策略：**

- Query 构造：`f"{intent_summary}\n\n{normalized_subject}"`
- `n_results=6`（后续 grading 会过滤，先多取）
- 应用 `metadata_filter`（domain routing 输出）
- 记录每个 chunk 的 `similarity_score`

**输出 Chunk 结构：**

```python
@dataclass
class Chunk:
    id: str               # ChromaDB ID = knowledge_chunks.id
    content: str
    source: str           # knowledge_sources.name
    doc_id: str
    chunk_index: int
    similarity: float     # 0.0-1.0（从 distance 转换）
```

---

### 3.8 `grade_retrieval` 🟡 LLM

**输入：** `intent_summary`, `retrieved_chunks`  
**输出：** `graded_chunks: list[GradedChunk]`, `retrieval_quality: "good" | "poor" | "empty"`

**职责：**

- 对每个 chunk 打 `relevance_score`（0.0-1.0），独立于 similarity
- `relevance_score` 的语义：这个 chunk 是否真正有助于回答这个工单？
- similarity = 语义相似度；relevance = 是否能回答问题（两者不完全相同）

**判定逻辑：**

```
empty:   retrieved_chunks 为空
poor:    max(relevance_score) < 0.5
good:    至少 1 个 chunk relevance_score ≥ 0.5
```

**提示策略：**

- 每次批量评分所有 chunks（1次 LLM 调用，不逐条）
- 结构化输出：`list[{chunk_id, relevance_score, reason}]`
- temperature: 0.0

---

### 3.9 `rewrite_query_if_needed` 🟡 LLM（条件触发）

**触发条件：** `retrieval_quality == "poor" or "empty"` 且未超过重写次数上限（`max_rewrites=1`）

**输入：** `intent_summary`, `normalized_body`, `retrieval_quality`  
**输出：** `rewritten_query: str`, `rewrite_reasoning: str`

**职责：**

- 分析为什么检索质量差
- 重写 query：
  - 如果太具体 → 泛化（"billing coupon code" → "discount or promotional pricing"）
  - 如果太模糊 → 聚焦（"problem with account" → "account login failure or locked"）
  - 可以拆成最多 2 个独立 query（取结果并集）

**重写后：** 返回 `retrieve_knowledge` 节点，重试一次（状态中记录 `rewrite_count += 1`）

**最终 fallback：** 若重写后仍 poor/empty → 继续用原始 chunks（即使质量差），在 `draft_response` 中明确告知草稿缺乏知识库支撑

---

### 3.10 `draft_response` 🟡 LLM（结构化输出）

**输入：** `graded_chunks`（过滤后取 relevance ≥ 0.4 的 top-4）, `normalized_body`, `intent_summary`, `category`, `detected_language`

**输出：** `DraftOutput`（见 state-contract.md）

**职责：**

- 生成专业的客服回复草稿
- 回复语言与 `detected_language` 一致
- 引用具体 KB chunk（citation 格式：`[来源: billing-faq 第2节]`）
- 若 chunks 质量差（`retrieval_quality == "poor"`）：诚实说明"我们的知识库暂时没有直接关于此问题的内容，建议联系…"，不捏造

**提示约束（system prompt）：**

```
- 回复长度：100-300 字（过长截断，过短补充）
- 语气：专业、简洁、有同理心
- 禁止：捏造数据、编造政策、使用"当然！很乐意帮忙"开头
- 必须：在回复末尾 [[CITATIONS]] 标记中列出使用的 chunk 来源
- 若无有效知识库内容：明确说明建议路径，不要生成空洞的安抚话语
```

**temperature:** 0.3（稍微保留表达弹性，但不需要创意）

---

### 3.11 `suggest_actions` 🟡 LLM（结构化输出）

**输入：** `category`, `sub_category`, `risk_flags`, `priority`, `draft_content`  
**输出：** `SuggestedActions`

**动作候选项（枚举，LLM 从中选择，不自由发明）：**

```
SEND_REPLY          → 发送草稿回复
REQUEST_MORE_INFO   → 向客户索取更多信息
ISSUE_REFUND        → 退款（billing 类别）
RESET_ACCOUNT       → 重置账号（account 类别）
ESCALATE_TO_LEGAL   → 升级法务（legal_risk）
ESCALATE_TO_SECURITY → 升级安全团队（fraud_risk / data_risk）
ESCALATE_TO_MANAGER → 升级主管（reputation_risk / URGENT）
FLAG_FOR_REVIEW     → 标记人工复核
CLOSE_NO_ACTION     → 关闭工单（无需操作）
```

**输出格式：**

```json
{
  "primary_action": "SEND_REPLY",
  "secondary_actions": ["REQUEST_MORE_INFO"],
  "action_reasoning": "Draft covers the issue. KB sources are high quality."
}
```

---

### 3.12 `policy_check` 🔵 规则

**输入：** `draft_content`, `risk_flags`, `suggested_actions`  
**输出：** `PolicyFlags`

**检查项（规则，不用 LLM）：**

| 检查项                       | 触发条件                                           | 影响                     |
| ---------------------------- | -------------------------------------------------- | ------------------------ |
| `contains_pii`               | draft 包含手机号/邮箱/身份证格式                   | 阻断发送，强制人工审核   |
| `contains_refund_commitment` | draft 包含"我们将退款"、"refund will be processed" | 标记，建议人工确认       |
| `contains_legal_admission`   | draft 包含"我们的错误"、"fault"                    | 阻断，强制升级法务       |
| `exceeds_length`             | draft > 500 字符                                   | 标记，不阻断             |
| `missing_citations`          | CITATIONS 标记缺失                                 | 标记，不阻断             |
| `low_kb_coverage`            | 所有 graded_chunk.relevance < 0.5                  | 标记，提升 HITL 触发概率 |

**输出：**

```json
{
  "flags": ["contains_refund_commitment"],
  "blocking_flags": [], // 有 blocking_flag → 强制 HITL
  "warning_flags": ["contains_refund_commitment"],
  "policy_passed": true // blocking_flags 为空 → true
}
```

---

### 3.13 `decide_next_step` 🔵 规则（核心路由节点）

**输入：** `confidence`, `risk_level`, `requires_human`（来自 risk_score）, `policy_passed`, `blocking_flags`, `priority`

**输出：** `next_step: "HITL" | "AUTO_DRAFT"`

**决策矩阵（优先级从上到下，命中即停止）：**

```
IF blocking_flags 非空             → HITL  (policy 阻断)
IF requires_human == true          → HITL  (高风险)
IF priority == "URGENT"            → HITL  (紧急工单始终人工确认)
IF confidence < THRESHOLD (0.75)   → HITL  (低置信度)
IF low_kb_coverage flag 存在       → HITL  (知识库支撑不足)
OTHERWISE                          → AUTO_DRAFT
```

**`HITL_REASON` 字段（记录进入 HITL 的原因，用于 eval）：**

```
"policy_block" | "high_risk" | "urgent" | "low_confidence" | "low_kb_coverage" | "multiple"
```

当多个条件同时满足时：取优先级最高的一个写入 reason，其余写入 `secondary_reasons`。

---

### 3.14 `pause_for_human_review` 🔴 副作用

**触发：** `decide_next_step` 输出 `HITL`

**职责：**

- 将 ticket.status 更新为 `PENDING_REVIEW`
- 写 audit event：`agent.pipeline_complete` + `status: PENDING_REVIEW` + `hitl_reason`
- 写 eval_run：预填 `hitl_triggered=true, hitl_reason=...`
- **pipeline 在此暂停**（不是真正的 interrupt，而是 pipeline 结束，将控制权交还给 HTTP API）

**这不是 LangGraph interrupt，而是 pipeline 的终止态之一。** 恢复执行靠 `apply_human_review` 节点，由 HTTP `POST /tickets/{id}/reviews` 接口触发独立 run 完成。

---

### 3.15 `apply_human_review` 🔴 副作用

**触发：** 操作员通过 `POST /tickets/{id}/reviews` 提交 action

**输入（来自 HTTP 请求）：** `action: "approve" | "escalate" | "reject"`, `final_reply?`, `escalate_to?`, `escalate_reason?`

**职责：**

- 验证 ticket 处于可 review 状态
- 根据 action 执行对应路径
- 将结果持久化
- 触发下游节点（`finalize_ticket` 或 `escalate_case`）

**note：** 这个节点不在 LangGraph graph 内，它是 `review_service.py` 的职责，完成后调用 `finalize_ticket` / `escalate_case`。

---

### 3.16 `escalate_case` 🔴 副作用

**输入：** `escalate_to`, `escalate_reason`, `ticket_id`, `priority`, `risk_flags`

**职责：**

- 更新 ticket.status = `ESCALATED`
- 更新 ticket.escalation_reason, ticket.escalated_to
- 创建 ticket_assignment（指向目标团队/人员）
- 写 audit event：`review.escalated`
- 写 eval_run：`operator_action=escalate, operator_escalated=true`

---

### 3.17 `finalize_ticket` 🔴 副作用

**触发路径：**

- AUTO_DRAFT 路径：pipeline 自动完成
- HITL → approve 路径：操作员审批后

**职责：**

- 更新 ticket.status 为 `APPROVED`（等待操作员最终 resolve）
- 创建 ticket_draft（is_current=True, content=final_reply, is_final=True）
- 创建 ticket_message（direction=outbound, source=approved_draft）
- 写 audit event：`review.approved` 或 `agent.auto_approved`

---

### 3.18 `record_audit_event` 🔴 副作用（终端节点）

**所有路径最终都经过此节点。**

**职责：**

- 更新 agent_run.status = `COMPLETED`
- 更新 agent_run.completed_at, duration_ms, total_tokens
- 写一条汇总 audit event：`agent.pipeline_complete` with full summary detail

---

### 3.19 `record_eval_signal` 🔴 副作用（终端节点，紧接 record_audit_event）

**职责：**

- 创建或更新 eval_run 记录（pipeline 阶段写部分字段，review 阶段更新剩余字段）
- Pipeline 阶段写入：`predicted_category, confidence, hitl_triggered, hitl_reason, kb_chunks_retrieved, draft_char_count`
- Review 阶段写入（操作员操作后触发更新）：`operator_action, operator_edited, edit_distance, reviewed_at`

---

## 四、失败策略

### 4.1 节点级 Retry（瞬时故障）

```
适用节点：classify_ticket, draft_response, grade_retrieval（LLM 调用节点）

策略：
  - 最多重试 2 次（total 3 次调用）
  - 重试间隔：指数退避 0.5s → 1s
  - 触发条件：LLM API timeout（>10s）、rate limit（429）、网络错误

实现：
  在节点函数内用 tenacity 装饰器：
  @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=0.5))
```

### 4.2 节点级 Fallback（智能降级）

```
classify_ticket 失败：
  → fallback: category="general", sub_category="inquiry", confidence=0.0
  → 标记: classify_failed=True
  → pipeline 继续（不中断）

normalize_ticket 失败：
  → fallback: 使用 raw_ticket 原文继续
  → 标记: normalize_skipped=True

grade_retrieval 失败：
  → fallback: 所有 chunks relevance_score = similarity（直接使用向量相似度）
  → 标记: grade_skipped=True

draft_response 失败（重试后仍失败）：
  → fallback: 使用模板回复（见下）
  → 标记: draft_failed=True, draft_type="template"
  → 强制进入 HITL（draft_failed → decide_next_step 输出 HITL）

模板回复：
  "感谢您联系我们的支持团队。我们已收到您关于 {category} 的工单，正在为您处理。
   我们的团队会尽快与您取得联系。如有紧急情况，请致电…"
```

### 4.3 Pipeline 级 Escalate（不可恢复错误）

```
触发条件：
  - ingest_ticket 验证失败（无效输入）
  - 超过重试次数仍失败的关键节点
  - agent_run 超过最大运行时间（5分钟）

行为：
  - agent_run.status = FAILED
  - ticket.status = PENDING_REVIEW（强制 HITL，操作员手动处理）
  - 写 audit event: agent.pipeline_failed, detail={error_message, failed_node}
  - 不静默失败（必须有可查的错误记录）
```

### 4.4 Manual Takeover（完全人工接管）

```
触发条件：
  - 操作员通过 POST /tickets/{id}/reviews 提交 action=reject
  - 含义：整个 Agent 输出都不可用，操作员手动撰写回复

行为：
  - ticket 草稿标记为 rejected（draft.is_final=False）
  - ticket.status 回到 OPEN（等待操作员手动处理）
  - 写 audit event: review.rejected, detail={reason}
  - eval_run 记录: operator_action=reject, operator_edited=null（无草稿可 diff）

Note：reject 后操作员需要在 Console 中手动撰写回复并通过 POST /messages 接口发送。
```

---

## 五、并行执行策略

`score_priority` 和 `score_risk` 可并行执行：

```python
# LangGraph 并行分支
graph.add_node("score_priority", score_priority_node)
graph.add_node("score_risk", score_risk_node)
graph.add_node("merge_scores", merge_scores_node)

# classify 完成后，同时触发两个评分节点
graph.add_edge("classify_ticket", "score_priority")
graph.add_edge("classify_ticket", "score_risk")

# 两者都完成后，merge 结果再继续
graph.add_edge("score_priority", "merge_scores")
graph.add_edge("score_risk", "merge_scores")
```

`merge_scores_node`：规则节点，合并两个分支的结果到 state，无逻辑判断。

---

## 六、节点类型总览

| 节点                    | 类型     | 是否调用 LLM | 是否写 DB          | 是否有输出结构约束    |
| ----------------------- | -------- | ------------ | ------------------ | --------------------- |
| ingest_ticket           | 规则     | ✗            | ✗（仅写 step log） | ✗                     |
| normalize_ticket        | LLM      | ✓            | ✗                  | ✓（4字段 JSON）       |
| classify_ticket         | LLM      | ✓            | ✗                  | ✓（ClassifyOutput）   |
| score_priority          | 规则+LLM | 条件         | ✗                  | ✓（PriorityOutput）   |
| score_risk              | 规则+LLM | 条件         | ✗                  | ✓（RiskOutput）       |
| route_knowledge_domain  | 规则     | ✗            | ✗                  | ✓（filter dict）      |
| retrieve_knowledge      | 副作用   | ✗            | ✗（读 ChromaDB）   | ✓（Chunk list）       |
| grade_retrieval         | LLM      | ✓            | ✗                  | ✓（GradedChunk list） |
| rewrite_query_if_needed | LLM      | 条件         | ✗                  | ✓（2字段 JSON）       |
| draft_response          | LLM      | ✓            | ✗                  | ✓（DraftOutput）      |
| suggest_actions         | LLM      | ✓            | ✗                  | ✓（SuggestedActions） |
| policy_check            | 规则     | ✗            | ✗                  | ✓（PolicyFlags）      |
| decide_next_step        | 规则     | ✗            | ✗                  | ✓（next_step enum）   |
| pause_for_human_review  | 副作用   | ✗            | ✓                  | ✗                     |
| apply_human_review      | 副作用   | ✗            | ✓                  | ✗（HTTP 触发）        |
| escalate_case           | 副作用   | ✗            | ✓                  | ✗                     |
| finalize_ticket         | 副作用   | ✗            | ✓                  | ✗                     |
| record_audit_event      | 副作用   | ✗            | ✓                  | ✗                     |
| record_eval_signal      | 副作用   | ✗            | ✓                  | ✗                     |

**LLM 节点数：6（normalize, classify, score_priority[条件], score_risk[条件], grade, rewrite[条件], draft, suggest = 实际最多 6-8 次 LLM 调用）**

---

## 七、这不是 RAG 的关键证据

1. **决策树，不是检索树：** 工作流有 3 条不同的终止路径（PENDING_REVIEW / AUTO_DRAFT / FAILED），每条路径由规则节点决定，不是 LLM 决定
2. **结构化判断，不是自由生成：** 分类、优先级、风险、动作建议都是枚举类型的结构化输出，LLM 不能"发明"新的类别
3. **知识检索是中间步骤：** 检索 → 评级 → 可能重写 → 再检索，有质量控制，不是直接 retrieve + generate
4. **人工介入是设计，不是靠 LLM 判断：** `decide_next_step` 是纯规则节点，保证 HITL 触发的可预测性
5. **副作用节点持久化所有中间状态：** 每个阶段写 DB，pipeline 可以从任意点恢复或审计
6. **失败有分层处理：** node retry → node fallback → pipeline escalate → manual takeover，不是一报错就完

---

## PHASE 3 IMPLEMENTATION STATUS (v0.3.0)

| Node | Phase 3 Status | Implementation |
| ---- | -------------- | -------------- |
| ingest_ticket | DONE | Rule node, validates + initializes state |
| normalize_ticket | Pass-through | Direct copy, no LLM yet |
| classify_ticket | DONE (LLM) | DashScope qwen-plus, rule fallback on test key |
| score_priority | DONE (rules+LLM) | Keyword rules first; test key -> pure rules |
| score_risk | DONE (rules) | LEGAL_THREAT / PII_DETECTED / URGENT_PRIORITY |
| route_knowledge_domain | DONE (rules) | category->domain fixed map |
| retrieve_knowledge | DONE (ChromaDB) | DashScope embeddings + text fallback |
| grade_retrieval | DONE (rules) | 0.65*sim + 0.35*keyword_overlap |
| rewrite_query_if_needed | DONE | Category keyword expansion |
| draft_response | DONE (LLM) | DashScope LLM + template fallback + [A][B] citations |
| suggest_actions | Pass-through | Rule stub, Phase 4 to add LLM |
| policy_check | DONE (rules) | PII / legal keyword regex |
| decide_next_step | DONE (rules) | hitl_confidence_threshold=0.75 |
| pause_for_human_review | DONE | DB write, status=PENDING_REVIEW |
| apply_human_review | DONE (API) | review_service.py, not in graph |
| escalate_case | DONE | status=ESCALATED + audit event |
| finalize_ticket | DONE | writes draft + outbound message |
| record_audit_event | DONE | append-only, runtime tamper-guard |

### Grading Formula (Phase 3)

combined = 0.65 * similarity + 0.35 * keyword_overlap
quality: good if combined>=0.55 | acceptable if >=0.35 | poor if <0.35 | empty if no chunks

### Draft Generation (Phase 3)

1. _llm_draft() -> DashScope /chat/completions qwen-plus temperature=0.3
2. System prompt includes top-4 chunks as context + [A][B] citation refs
3. citations field: JSON array with citation_label / source / excerpt
4. Test key (starts with test): skip LLM, use template draft

### Knowledge Routing (Phase 3)

ChromaDB filter uses {domain: domain} metadata (not source field).
This matches ingest_chunks() which writes domain metadata to each chunk.