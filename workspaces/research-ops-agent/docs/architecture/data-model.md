# 数据模型草稿

## 核心实体

### ResearchTask（研究任务）

- `id`
- `title`（标题）
- `brief`（简报）
- `status`（状态）
- `priority`（优先级）
- `requested_by`（请求人）
- `created_at`（创建时间）

### ResearchRun（研究运行）

- `id`
- `task_id`（关联任务 ID）
- `status`（状态）
- `planner_version`（规划器版本）
- `prompt_version`（提示词版本）
- `started_at`（开始时间）
- `finished_at`（结束时间）
- `last_error`（最近错误）

### EvidenceItem（证据条目）

- `id`
- `run_id`（关联运行 ID）
- `source_type`（来源类型）
- `source_uri`（来源 URI）
- `title`（标题）
- `excerpt`（摘录）
- `retrieved_at`（采集时间）
- `score`（相关性得分）
- `domain`（来源域）

### Claim（主张）

- `id`
- `run_id`
- `text`（文本）
- `confidence`（置信度）
- `support_status`（支撑状态）

### ClaimEvidenceLink（主张–证据关联）

- `claim_id`
- `evidence_id`
- `support_type`（支撑类型）

### ReportDraft（报告草稿）

- `id`
- `run_id`
- `version`（版本号）
- `content_markdown`（Markdown 内容）
- `status`（状态）
- `review_notes`（审核备注）

### AuditEvent（审计事件）

- `id`
- `task_id`
- `run_id`
- `actor`（操作人）
- `action`（动作）
- `payload_json`（载荷 JSON）
- `created_at`（创建时间）
