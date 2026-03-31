# 研究工作流 — LangGraph StateGraph

## 概述

研究工作流是位于 `packages/agent/` 中的 9 节点线性 `StateGraph`。每次研究运行都恰好执行该图一次。图执行完成后，Worker 将证据、报告及 LLM 治理记录持久化到数据库，并通过 HITL 启发式规则决定最终运行状态。

所有四个 LLM 节点均通过 `packages/shared/llm.py::llm_call()` 调度：

- `model_name == "mock"`（默认）—— 确定性输出；无需 API 密钥
- 其他模型名称 —— 调用真实 OpenAI 兼容端点，失败时回退

所有连接器调用均使用 `search_safe()`，该方法在抛出类型化 `ConnectorError` 之前强制执行 `CONNECTOR_TIMEOUT_SECONDS` 超时及重试机制。

---

## 状态契约（packages/agent/state.py）

```python
class ResearchState(TypedDict):
    # 标识符（由 Worker 在图执行前设置）
    task_id: str
    run_id: str
    brief: str

    # 规划
    plan: list[str]        # 研究问题 -- plan_research
    tool_plan: list[dict]  # [{"tool": "web_search"|"file_search", "query": "..."}]

    # 证据（独立通道防止节点互相覆盖）
    web_evidence:  list[dict]   # gather_web_evidence
    file_evidence: list[dict]   # gather_file_evidence
    evidence_candidates: list[dict]  # 合并 + 去重 + 排序 -- merge_evidence

    # 工具失败日志（仅追加，跨采集节点共享）
    # 每条记录：{"connector": str, "error": str, "query": str, "kind": str}
    tool_errors: list[dict]

    # 综合分析
    findings: str           # synthesize_findings
    report_markdown: str    # draft_report（含 [N] 引用 + ## References）

    # HITL
    needs_review: bool
    review_reasons: list[str]

    # 执行追踪（每个节点追加一条记录）
    # {"step": str, "status": "ok"|"error"|"review_required"|"skipped", "detail": str}
    step_logs: list[dict]

    # LLM 治理（每个 LLM 节点追加一条记录）
    llm_calls: list[dict]   # make_llm_record() 输出；持久化到 llm_calls 表

    # 部分重跑
    resume_from: str | None  # None | "plan_research" | "route_tools" | "draft_report" | "synthesize_findings"
    operator_note: str | None
    # 因 resume_from 而被跳过的节点名称（仅追加）
    reused_checkpoints: list[str]
```

---

## 图拓扑（9 个节点，线性）

```
ingest_brief
    |
    v
plan_research          [LLM -> PlanOutput]
    |
    v
route_tools            [LLM -> ToolPlanOutput]
    |
    v
gather_web_evidence    [connector.search_safe -> web_evidence]
    |
    v
gather_file_evidence   [connector.search_safe -> file_evidence]
    |
    v
merge_evidence         [确定性：去重 + 排序]
    |
    v
synthesize_findings    [LLM -> FindingsOutput]
    |
    v
draft_report           [LLM -> ReportOutput]
    |
    v
apply_human_review     [仅启发式规则]
    |
    v
   END
```

---

## 节点契约

### ingest_brief

- **读取**：`brief`
- **写入**：`brief`（去除首尾空格），`step_logs`
- **异常**：去除空格后 brief 为空时抛出 `ValueError`

### plan_research

- **读取**：`brief`
- **写入**：`plan: list[str]`，`llm_calls`，`step_logs`
- **LLM**：`llm_call(output_schema=PlanOutput, mock_fn=_mock_plan)`
- **Mock**：关键词提取 -> 研究问题（确定性）
- **真实**：LLM 将简报分解为 3–5 个聚焦问题

### route_tools

- **读取**：`plan`
- **写入**：`tool_plan: list[dict]`，`llm_calls`，`step_logs`
- **LLM**：`llm_call(output_schema=ToolPlanOutput, mock_fn=_mock_tool_plan)`
- **Mock**：每个问题分配 `web_search`，前 3 个额外分配 `file_search`
- **真实**：LLM 根据问题类型选择工具

### gather_web_evidence

- **读取**：`tool_plan`（仅 web_search 条目）
- **写入**：`web_evidence: list[dict]`，`tool_errors`，`step_logs`
- **连接器**：`WebSearchConnector.search_safe(query, max_results=3)`
- **出错时**：`ConnectorError` 追加到 `tool_errors`；运行继续

### gather_file_evidence

- **读取**：`tool_plan`（仅 file_search 条目）
- **写入**：`file_evidence: list[dict]`，`tool_errors`，`step_logs`
- **连接器**：`FileSearchConnector.search_safe(query, max_results=2)`

### merge_evidence

- **读取**：`web_evidence`，`file_evidence`
- **写入**：`evidence_candidates`（按 `source_uri` 去重，按 `score` 降序排序）

### synthesize_findings

- **读取**：`evidence_candidates[:6]`，`plan`
- **写入**：`findings: str`，`llm_calls`，`step_logs`
- **LLM**：`llm_call(output_schema=FindingsOutput, mock_fn=_mock_findings)`
- **说明**：`resume_from="draft_report"` 时**不跳过**此节点 —— 基于已预填证据重新综合，确保 `draft_report` 获得最新文本

### draft_report

- **读取**：`evidence_candidates`，`plan`，`findings`，`brief`
- **写入**：`report_markdown: str`，`llm_calls`，`step_logs`
- **LLM**：`llm_call(output_schema=ReportOutput, mock_fn=_mock_report)`
- **引用格式**：行内 `[N]` 标记 + `## References` 页脚
- **引用索引**：`[N]` 对应 `evidence_candidates[N-1]`（插入顺序）

### apply_human_review

- **读取**：`evidence_candidates`，`tool_errors`，`tool_plan`，`report_markdown`
- **写入**：`needs_review: bool`，`review_reasons: list[str]`，`step_logs`
- **逻辑**：`packages/agent/heuristics.check_needs_review(state)`

---

## HITL 启发式规则（packages/agent/heuristics.py）

| 检查项         | 阈值              | 常量                  |
| -------------- | ----------------- | --------------------- |
| 证据条目数     | ≥ 3 条            | `MIN_EVIDENCE_COUNT`  |
| 工具错误率     | 失败率 < 50%      | `MAX_TOOL_ERROR_RATE` |
| 引用数量       | ≥ 2 个 `[N]` 标记 | `MIN_CITATION_COUNT`  |

任一检查触发时：`needs_review=True` -> Worker 将 `run.status` 设为 `NEEDS_REVIEW`。
操作员通过 `POST /v1/runs/{id}/review` 处理。

---

## Worker 图后处理流程

```
graph.astream() 完成
       |
       +-- 批量创建 EvidenceItem 行   (evidence_candidates)
       +-- 创建 ReportDraft 行        (report_markdown)
       +-- 写入 LlmCall 行            (llm_calls)
       +-- 检查 needs_review
               |
               +-- True  -> run.status = NEEDS_REVIEW  (task 保持 IN_PROGRESS)
               +-- False -> run.status = SUCCEEDED     (task -> COMPLETED)
```

---

## LLM 治理记录模式

```python
{
    "node_name":          str,        # 例如："plan_research"
    "model_name":         str,        # 例如："mock" 或 "qwen3-coder-next"
    "prompt_version":     str,        # 例如："v1"
    "temperature":        float,
    "max_tokens":         int,
    "prompt_tokens":      int,        # 估算值/计数值
    "completion_tokens":  int,
    "duration_ms":        float,
    "error_type":         str | None, # None | "timeout" | "schema_error" | "transport_error"
    "prompt_text":        str | None, # 仅当 STORE_FULL_PROMPTS=true（已脱敏）
    "completion_text":    str | None, # 同上
}
```

---

## 连接器接口（packages/connectors/）

```python
class BaseConnector:
    name: str  # "web_search" | "file_search" | "mock"

    async def search(self, query: str, max_results: int = 5) -> list[EvidenceCandidate]:
        raise NotImplementedError

    async def search_with_timeout(self, query, max_results, timeout) -> list[EvidenceCandidate]:
        # asyncio.TimeoutError 时抛出 ConnectorError(kind=timeout)

    async def search_with_retry(self, query, max_results, timeout, max_retries) -> list[EvidenceCandidate]:
        # 重试 timeout + transport_error；不重试 schema_error + empty_result

    # 具体连接器实现：
    async def search_safe(self, query, max_results=5) -> list[EvidenceCandidate]:
        # 以配置的超时时间和重试次数调用 search_with_retry()

@dataclass
class EvidenceCandidate:
    source_type: str    # web_search | file_search | mock
    source_uri:  str    # URL / 路径 / 标识符
    title:       str
    excerpt:     str    # 最多约 500 字符
    score:       float  # 相关性 0.0–1.0
    domain:      str    # 主机名或分类
    metadata:    dict   # 提供商特定的元数据
```

### 连接器错误类型（ConnectorErrorKind）

| 类型              | 是否重试 | 来源                                            |
| ----------------- | -------- | ----------------------------------------------- |
| `timeout`         | 是       | `search_with_timeout` 中的 `asyncio.TimeoutError` |
| `transport_error` | 是       | 网络/HTTP 故障                                  |
| `rate_limited`    | 是       | HTTP 429 或提供商特定限速                       |
| `schema_error`    | 否       | 查询为空或响应格式错误                          |
| `empty_result`    | 否       | 搜索返回零结果                                  |

---

## 部分重跑

`nodes.py` 中的 `_RESUME_SKIP_SETS` 字典将每个检查点映射到必须跳过的节点。每个可跳过节点的顶部均调用 `_should_skip(state, node_name)` 进行判断。

| resume_from           | 跳过的节点                             | 必须重新执行的节点                            |
| --------------------- | -------------------------------------- | --------------------------------------------- |
| `plan_research`       | `ingest_brief`                         | plan_research 起所有节点                      |
| `route_tools`         | `ingest_brief`, `plan_research`        | route_tools 起所有节点                        |
| `draft_report`        | `ingest_brief` → `merge_evidence`      | `synthesize_findings`, `draft_report`, review |
| `synthesize_findings` | `ingest_brief` → `synthesize_findings` | `draft_report`, `apply_human_review`          |

续跑通过 `POST /v1/runs/{id}/review` 触发，携带 `action=request_rerun` + 可选的 `resume_from` + 可选的 `operator_note`。**不存在单独的 `/resume` 端点**。Worker 创建带有 `resume_from` 字段的新运行，并从父运行中预填相应的状态字段。

---

## 输出模式（packages/shared/llm.py）

```python
class PlanOutput(BaseModel):
    questions: list[str]

class ToolPlanEntry(BaseModel):
    tool:  str    # "web_search" | "file_search"
    query: str

class ToolPlanOutput(BaseModel):
    assignments: list[ToolPlanEntry]

class FindingsOutput(BaseModel):
    findings: str  # Markdown 要点摘要

class ReportOutput(BaseModel):
    report_markdown: str  # 含 [N] 引用标注的完整 Markdown 报告
```
