# Support Ops Agent — State Contract（状态契约）

**版本：** 0.1.0  
**日期：** 2026-03-29  
**配套文档：** `workflow.md`（节点定义）、`retrieval-and-hitl.md`

---

## 一、设计原则

1. **State 是 pipeline 的唯一数据通道。** 节点之间不通过参数传递数据，只通过 State 读写。
2. **每个节点只返回它修改的字段。** LangGraph 的 reducer 负责合并，节点不需要复制整个 state。
3. **所有 LLM 输出都有 TypedDict schema 约束。** LLM 不能自由扩展 state 字段。
4. **失败信号通过 flags 字段表达，不通过 Python 异常。** 节点捕获异常后设置 flag，pipeline 继续执行。
5. **列表类型字段使用 append reducer。** `retrieved_chunks`、`graded_chunks`、`step_logs` 都是追加，不覆盖。

---

## 二、完整 State 定义

```python
from typing import TypedDict, Annotated, Optional
from operator import add as list_append
from dataclasses import dataclass
from datetime import datetime


# ─── 子类型定义 ───────────────────────────────────────────

@dataclass
class Chunk:
    id: str               # = knowledge_chunks.id = ChromaDB doc ID
    content: str
    source: str           # knowledge_sources.name
    doc_id: str           # knowledge_documents.id
    chunk_index: int
    similarity: float     # vector similarity, 0.0-1.0


@dataclass
class GradedChunk:
    chunk_id: str
    content: str
    source: str
    similarity: float
    relevance_score: float   # LLM grading，独立于 similarity
    relevance_reason: str    # LLM 给出的相关性判断理由
    citation_label: str      # 展示用：如 "[1]" "[billing-faq §2]"


@dataclass
class StepLog:
    """每个节点执行后追加一条，最终写 agent_steps 表"""
    node_name: str
    sequence_order: int
    started_at: datetime
    duration_ms: int
    input_summary: dict      # 摘要，不存全量（控制大小）
    output_summary: dict
    llm_model: Optional[str]
    prompt_tokens: Optional[int]
    completion_tokens: Optional[int]
    error: Optional[str]


# ─── 主 State ─────────────────────────────────────────────

class TicketState(TypedDict):

    # ── 输入（pipeline 启动时注入，后续只读）──────────────
    ticket_id: str
    run_id: str
    subject: str
    body: str
    customer_email: str
    source_channel: str      # 'api' | 'email' | 'slack'

    # ── normalize_ticket 输出 ─────────────────────────────
    normalized_subject: Optional[str]
    normalized_body: Optional[str]
    intent_summary: Optional[str]        # 1-2 句核心诉求摘要
    detected_language: Optional[str]     # 'zh' | 'en' | 'other'
    normalize_skipped: bool              # fallback flag

    # ── classify_ticket 输出 ──────────────────────────────
    category: Optional[str]
    sub_category: Optional[str]
    classification_confidence: Optional[float]
    classification_reasoning: Optional[str]
    classify_failed: bool

    # ── score_priority 输出 ───────────────────────────────
    priority: Optional[str]              # 'LOW'|'MEDIUM'|'HIGH'|'URGENT'
    urgency_reason: Optional[str]
    priority_method: Optional[str]       # 'rule' | 'llm'（记录是规则还是 LLM 判断的）

    # ── score_risk 输出 ───────────────────────────────────
    risk_flags: Annotated[list[str], list_append]   # 追加，不覆盖
    risk_level: Optional[str]            # 'NONE'|'LOW'|'MEDIUM'|'HIGH'
    requires_human: bool
    risk_summary: Optional[str]

    # ── route_knowledge_domain 输出 ───────────────────────
    knowledge_domain: Optional[str]      # 路由到的 KB 子域
    metadata_filter: Optional[dict]      # ChromaDB filter 参数

    # ── retrieve_knowledge 输出 ───────────────────────────
    retrieved_chunks: Annotated[list[Chunk], list_append]    # 追加（支持重写后追加）
    retrieval_query: Optional[str]       # 最终使用的检索 query

    # ── grade_retrieval 输出 ──────────────────────────────
    graded_chunks: list[GradedChunk]     # 覆盖（每次 grade 替换全部）
    retrieval_quality: Optional[str]     # 'good' | 'poor' | 'empty'
    grade_skipped: bool

    # ── rewrite_query_if_needed 输出 ──────────────────────
    rewrite_count: int                   # 累计重写次数（上限 1）
    rewritten_query: Optional[str]
    rewrite_reasoning: Optional[str]

    # ── draft_response 输出 ───────────────────────────────
    draft_content: Optional[str]         # 草稿正文
    draft_citations: list[dict]          # [{citation_label, source, chunk_id}]
    draft_char_count: int
    draft_failed: bool
    draft_type: Optional[str]            # 'llm' | 'template'（fallback 时为 template）

    # ── suggest_actions 输出 ──────────────────────────────
    primary_action: Optional[str]        # 见 workflow.md 动作枚举
    secondary_actions: list[str]
    action_reasoning: Optional[str]

    # ── policy_check 输出 ────────────────────────────────
    policy_flags: list[str]              # 所有 flag
    blocking_flags: list[str]            # 阻断发送的 flag
    warning_flags: list[str]             # 仅警告的 flag
    policy_passed: bool

    # ── decide_next_step 输出 ────────────────────────────
    next_step: Optional[str]             # 'HITL' | 'AUTO_DRAFT'
    hitl_reason: Optional[str]           # 触发 HITL 的主要原因
    secondary_hitl_reasons: list[str]    # 其余原因

    # ── pipeline 运行时元数据 ─────────────────────────────
    step_logs: Annotated[list[StepLog], list_append]   # 追加
    total_prompt_tokens: int             # 累加（自定义 reducer）
    total_completion_tokens: int         # 累加
    pipeline_error: Optional[str]        # 最后一个未捕获错误
    pipeline_status: str                 # 'running' | 'completed' | 'failed'
```

---

## 三、Reducer 策略

LangGraph 中，State 字段的更新方式由 reducer 决定。

### 3.1 默认 reducer（覆盖）

没有 `Annotated` 标注的字段使用默认 reducer：**新值覆盖旧值**。

```python
# 节点返回 {"category": "billing"}
# State 中 category 直接被替换
category: Optional[str]          # 覆盖
```

适用：所有单值字段（分类结果、优先级、置信度等）

### 3.2 `list_append` reducer（追加）

```python
from operator import add as list_append
from typing import Annotated

retrieved_chunks: Annotated[list[Chunk], list_append]
```

- 节点返回 `{"retrieved_chunks": [chunk1, chunk2]}`
- State 中 `retrieved_chunks` 变为旧列表 + 新列表
- 用途：`retrieved_chunks`（支持 rewrite 后追加新检索结果）、`risk_flags`、`step_logs`

### 3.3 自定义 accumulator reducer（累加）

```python
def add_tokens(current: int, new: int) -> int:
    return current + new

total_prompt_tokens: Annotated[int, add_tokens]
total_completion_tokens: Annotated[int, add_tokens]
```

每个 LLM 节点返回本次调用的 token 数，最终累加到 state。

### 3.4 注意：`graded_chunks` 使用覆盖

```python
graded_chunks: list[GradedChunk]   # 无 Annotated → 覆盖
```

每次 `grade_retrieval` 执行都替换整个 graded_chunks 列表（包括 rewrite 后重新 grade 的场景），不追加。

---

## 四、结构化输出 Contract

每个 LLM 节点的输出都有严格的 Pydantic 模型约束，通过 `response_format={"type": "json_object"}` + Pydantic 解析实现。

---

### 4.1 `ClassifyOutput`

```python
from pydantic import BaseModel, Field
from typing import Literal

VALID_CATEGORIES = Literal[
    "billing", "account", "technical", "shipping", "general"
]
VALID_SUB_CATEGORIES = Literal[
    "payment_failed", "refund_request", "invoice_question", "subscription_change",
    "login_issue", "password_reset", "account_locked", "data_deletion_request",
    "bug_report", "feature_request", "integration_issue", "performance_issue",
    "delivery_delay", "wrong_item", "lost_package", "return_request",
    "feedback", "complaint", "inquiry"
]

class ClassifyOutput(BaseModel):
    category: VALID_CATEGORIES
    sub_category: VALID_SUB_CATEGORIES
    confidence: float = Field(ge=0.0, le=1.0)
    reasoning: str = Field(max_length=200)  # 简短说明，不超过 200 字

    class Config:
        # 如果 LLM 返回了未知类别，Pydantic 直接报 ValidationError
        # → 节点 fallback 到 general/inquiry/0.0
        extra = "forbid"
```

**提示约束：**

```
请从以下类别中选择最匹配的分类，不允许返回列表之外的值。
category 可选值: billing, account, technical, shipping, general
sub_category 可选值: [完整列表]
```

---

### 4.2 `PriorityOutput`

```python
class PriorityOutput(BaseModel):
    priority: Literal["LOW", "MEDIUM", "HIGH", "URGENT"]
    urgency_reason: Optional[str] = Field(None, max_length=200)
    method: Literal["rule", "llm"]   # 用于 eval 分析：规则触发 vs LLM 判断
```

---

### 4.3 `RiskOutput`

```python
VALID_RISK_FLAGS = Literal[
    "legal_risk", "reputational_risk", "fraud_risk", "data_risk", "vip_risk"
]
VALID_RISK_LEVELS = Literal["NONE", "LOW", "MEDIUM", "HIGH"]

class RiskOutput(BaseModel):
    risk_flags: list[VALID_RISK_FLAGS] = Field(default_factory=list)
    risk_level: VALID_RISK_LEVELS
    requires_human: bool
    risk_summary: Optional[str] = Field(None, max_length=300)
```

---

### 4.4 `DraftOutput`

```python
class CitationRef(BaseModel):
    citation_label: str   # 如 "[1]" 或 "[billing-faq §2]"
    source: str           # knowledge_sources.name
    chunk_id: str         # knowledge_chunks.id

class DraftOutput(BaseModel):
    content: str = Field(min_length=10, max_length=1000)
    citations: list[CitationRef] = Field(default_factory=list)
    draft_type: Literal["llm", "template"] = "llm"
    has_kb_support: bool   # 是否有有效 KB 支撑
    language: Literal["zh", "en", "other"]

    @validator("content")
    def no_preamble(cls, v):
        # 禁止以"当然！很乐意帮忙"等 AI 套话开头
        FORBIDDEN_STARTS = ["当然", "Of course", "Sure", "Absolutely", "Great question"]
        for s in FORBIDDEN_STARTS:
            if v.strip().startswith(s):
                raise ValueError(f"Draft must not start with '{s}'")
        return v
```

---

### 4.5 `SuggestedActions`

```python
VALID_ACTIONS = Literal[
    "SEND_REPLY", "REQUEST_MORE_INFO", "ISSUE_REFUND", "RESET_ACCOUNT",
    "ESCALATE_TO_LEGAL", "ESCALATE_TO_SECURITY", "ESCALATE_TO_MANAGER",
    "FLAG_FOR_REVIEW", "CLOSE_NO_ACTION"
]

class SuggestedActions(BaseModel):
    primary_action: VALID_ACTIONS
    secondary_actions: list[VALID_ACTIONS] = Field(default_factory=list)
    action_reasoning: str = Field(max_length=300)
```

---

### 4.6 `PolicyFlags`

```python
VALID_POLICY_FLAGS = Literal[
    "contains_pii", "contains_refund_commitment", "contains_legal_admission",
    "exceeds_length", "missing_citations", "low_kb_coverage"
]
BLOCKING_FLAG_SET = {"contains_pii", "contains_legal_admission"}

class PolicyFlags(BaseModel):
    flags: list[VALID_POLICY_FLAGS]
    blocking_flags: list[VALID_POLICY_FLAGS]
    warning_flags: list[VALID_POLICY_FLAGS]
    policy_passed: bool

    @validator("policy_passed", always=True)
    def compute_policy_passed(cls, v, values):
        return len(values.get("blocking_flags", [])) == 0
```

---

## 五、State 初始化契约

Pipeline 启动时，`agent_worker.py` 构造初始 state：

```python
def build_initial_state(ticket: Ticket, run_id: str) -> TicketState:
    return TicketState(
        # 输入
        ticket_id=ticket.id,
        run_id=run_id,
        subject=ticket.subject,
        body=ticket.body,
        customer_email=ticket.customer_email,
        source_channel=ticket.source_channel,

        # 其余所有字段设置默认值
        normalized_subject=None,
        normalized_body=None,
        intent_summary=None,
        detected_language=None,
        normalize_skipped=False,

        category=None,
        sub_category=None,
        classification_confidence=None,
        classification_reasoning=None,
        classify_failed=False,

        priority=None,
        urgency_reason=None,
        priority_method=None,

        risk_flags=[],
        risk_level=None,
        requires_human=False,
        risk_summary=None,

        knowledge_domain=None,
        metadata_filter=None,

        retrieved_chunks=[],
        retrieval_query=None,

        graded_chunks=[],
        retrieval_quality=None,
        grade_skipped=False,

        rewrite_count=0,
        rewritten_query=None,
        rewrite_reasoning=None,

        draft_content=None,
        draft_citations=[],
        draft_char_count=0,
        draft_failed=False,
        draft_type=None,

        primary_action=None,
        secondary_actions=[],
        action_reasoning=None,

        policy_flags=[],
        blocking_flags=[],
        warning_flags=[],
        policy_passed=True,

        next_step=None,
        hitl_reason=None,
        secondary_hitl_reasons=[],

        step_logs=[],
        total_prompt_tokens=0,
        total_completion_tokens=0,
        pipeline_error=None,
        pipeline_status="running",
    )
```

---

## 六、State 向 DB 的映射

Pipeline 完成后，`agent_worker.py` 将 final_state 写入数据库：

| State 字段                  | 写入位置                                                             |
| --------------------------- | -------------------------------------------------------------------- |
| `category`, `sub_category`  | `tickets.category`（使用 `category/sub_category` 组合或仅 category） |
| `classification_confidence` | `tickets.confidence`                                                 |
| `priority`                  | `tickets.priority`                                                   |
| `next_step`                 | `tickets.status`（CLASSIFYING → PENDING_REVIEW / AUTO_DRAFT）        |
| `draft_content`             | `ticket_drafts.content`                                              |
| `draft_citations`           | `ticket_drafts.kb_sources`（JSON 序列化）                            |
| `hitl_reason`               | `eval_runs.hitl_reason`                                              |
| `risk_flags`                | `eval_runs.detail`（JSON 字段）                                      |
| `step_logs`                 | `agent_steps`（每条 StepLog → 一行）                                 |
| `total_prompt_tokens`       | `agent_runs.total_prompt_tokens`                                     |
| `total_completion_tokens`   | `agent_runs.total_completion_tokens`                                 |
| `pipeline_status`           | `agent_runs.status`                                                  |
| `pipeline_error`            | `agent_runs.error_message`                                           |

---

## 七、State 字段不变性约束

以下字段一旦设置，后续节点不得修改：

| 字段                  | 设置节点          | 原因                                     |
| --------------------- | ----------------- | ---------------------------------------- |
| `ticket_id`, `run_id` | 初始化            | 唯一标识，不可变                         |
| `subject`, `body`     | 初始化            | 原始输入，保留用于 audit                 |
| `category`            | `classify_ticket` | 后续节点基于此分类路由，改变会破坏一致性 |

如果 `normalize_ticket` 产出了更好的 subject/body，使用 `normalized_subject` / `normalized_body` 字段，**不覆盖原始字段**。

---

## 八、State 快照：完整流程后的示例值

```python
# 一张 billing/refund_request 工单，confidence=0.91，AUTO_DRAFT 路径
{
    "ticket_id": "a1b2c3d4-...",
    "run_id": "run-uuid-...",
    "subject": "Request for refund",
    "body": "I purchased the plan 3 days ago and want to cancel...",

    "normalized_subject": "Refund request for recent plan purchase",
    "intent_summary": "Customer wants a refund for a plan purchased 3 days ago.",
    "detected_language": "en",
    "normalize_skipped": False,

    "category": "billing",
    "sub_category": "refund_request",
    "classification_confidence": 0.91,
    "classification_reasoning": "Subject and body clearly indicate a billing refund request.",
    "classify_failed": False,

    "priority": "MEDIUM",
    "priority_method": "llm",

    "risk_flags": [],
    "risk_level": "NONE",
    "requires_human": False,

    "knowledge_domain": "billing",
    "metadata_filter": {"source": ["billing-faq", "refund-policy"]},

    "retrieved_chunks": [/* 6 chunks */],
    "graded_chunks": [/* 4 graded, top 3 relevance ≥ 0.4 */],
    "retrieval_quality": "good",
    "rewrite_count": 0,

    "draft_content": "Thank you for contacting us. Our refund policy allows...[1]",
    "draft_citations": [{"citation_label": "[1]", "source": "refund-policy", "chunk_id": "..."}],
    "draft_char_count": 245,
    "draft_type": "llm",

    "primary_action": "SEND_REPLY",
    "secondary_actions": [],

    "policy_flags": [],
    "blocking_flags": [],
    "policy_passed": True,

    "next_step": "AUTO_DRAFT",
    "hitl_reason": None,

    "total_prompt_tokens": 1204,
    "total_completion_tokens": 184,
    "pipeline_status": "completed",
    "step_logs": [/* 8 StepLog entries */]
}
```
