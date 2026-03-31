# 端到端操作演练

本指南将带你从空数据库出发，一步步完成研究报告的生成、人工审核及部分节点重跑的完整流程。

---

## 前置条件

```bash
# 1. Install dependencies
pip install -r apps/api/requirements.txt

# 2. Start the API server (terminal A)
cd workspaces/research-ops-agent
uvicorn apps.api.main:app --port 8010 --reload

# 3. Start the background worker (terminal B — same directory)
python apps/worker/worker.py
```

两个进程共享同一个 SQLite 数据库（默认为工作区根目录下的 `research_ops.db`，可通过 `.env` 中的 `DATABASE_URL` 修改）。

**打开运营控制台**：访问 <http://localhost:8010/static/index.html>（或直接在浏览器中打开 `apps/web/index.html`，确保指向 8010 端口）。

---

## 第 1 步 — 创建任务

```bash
curl -s -X POST http://localhost:8010/v1/tasks \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Cloud storage market 2025",
    "brief": "Analyse the cloud object-storage market. Cover the top three vendors, pricing trends in 2024, and emerging competition from open-source alternatives.",
    "priority": "HIGH"
  }' | python -m json.tool
```

**预期响应**：

```json
{
  "id": "task-<uuid>",
  "title": "Cloud storage market 2025",
  "status": "PENDING",
  "priority": "HIGH",
  "created_at": "2025-01-15T10:00:00Z"
}
```

请保存 `id`，后续步骤会用到。

> **在 UI 中**：点击侧边栏的 **+** 按钮，填写 Title / Brief / Priority，然后点击 **Create**。

---

## 第 2 步 — 将运行加入队列

```bash
TASK_ID="task-<uuid>"   # replace with your task ID

curl -s -X POST http://localhost:8010/v1/tasks/${TASK_ID}/runs \
  | python -m json.tool
```

**预期响应**：

```json
{
  "id": "run-<uuid>",
  "task_id": "task-<uuid>",
  "status": "QUEUED",
  "created_at": "2025-01-15T10:01:00Z"
}
```

Worker 会在数秒内拾取该运行，并推进 9 节点的 LangGraph 工作流。

> **在 UI 中**：点击任务头部面板中的 **Run now**。

---

## 第 3 步 — 轮询状态

```bash
RUN_ID="run-<uuid>"   # replace with your run ID

# Wait for SUCCEEDED, FAILED, or NEEDS_REVIEW
curl -s http://localhost:8010/v1/runs/${RUN_ID} | python -m json.tool
```

当 `status` 为 `RUNNING` 或 `QUEUED` 时，UI 每 3 秒自动刷新一次。

---

## 第 4 步 — 查看执行步骤

```bash
curl -s http://localhost:8010/v1/runs/${RUN_ID}/steps | python -m json.tool
```

每行显示 LangGraph 节点名称、状态（`SUCCEEDED` / `SKIPPED` / `FAILED`）、实际耗时，以及连接器错误信息（类型 + 重试次数）。

> **在 UI 中**：打开 **Steps** 标签页。

---

## 第 5 步 — 查看证据

```bash
curl -s http://localhost:8010/v1/runs/${RUN_ID}/evidence | python -m json.tool
```

每条证据包含 `title`、`source_uri`、`score`（0–1）、`excerpt`、`domain` 和 `source_type`（`web_search` | `file_search`）。

> **在 UI 中**：打开 **Evidence** 标签页，可使用筛选框和排序下拉菜单。

---

## 第 6 步 — 阅读报告

```bash
curl -s http://localhost:8010/v1/runs/${RUN_ID}/report | python -m json.tool
```

**预期响应**：

```json
{
  "id": "report-<uuid>",
  "run_id": "run-<uuid>",
  "status": "DRAFT",
  "version": 1,
  "content_markdown": "# Cloud Storage Market 2025\n\n...[N] citations...",
  "created_at": "2025-01-15T10:02:30Z"
}
```

> **在 UI 中**：打开 **Report** 标签页查看渲染后的 Markdown 报告。

---

## 第 7 步 — 处理 NEEDS_REVIEW 状态

若任何 HITL（人工审核）启发式规则被触发（例如证据条目少于 3 条，或引用数低于 2），运行状态将变为 `NEEDS_REVIEW`。

**查看触发审核的原因**：

```bash
curl -s http://localhost:8010/v1/runs/${RUN_ID}/trace \
  | python -m json.tool | grep -A5 '"review_reasons"'
```

### 选项 A — 批准

```bash
curl -s -X POST http://localhost:8010/v1/runs/${RUN_ID}/review \
  -H "Content-Type: application/json" \
  -d '{
    "action": "approve",
    "reviewer": "alice",
    "notes": "Evidence quality is acceptable for this brief."
  }' | python -m json.tool
```

运行状态变为 `SUCCEEDED`；任务状态变为 `COMPLETED`。

### 选项 B — 拒绝

```bash
curl -s -X POST http://localhost:8010/v1/runs/${RUN_ID}/review \
  -H "Content-Type: application/json" \
  -d '{
    "action": "reject",
    "reviewer": "alice",
    "notes": "Report quality is insufficient; evidence is off-topic."
  }' | python -m json.tool
```

运行状态变为 `FAILED`。

> **在 UI 中**：打开 **Review** 标签页，填写 Reviewer 和 Notes，然后点击 **Approve** 或 **Reject**。

---

## 第 8 步 — 请求部分重跑

若报告需要改进但证据已足够，可仅从 `draft_report` 节点开始重跑，避免重新获取所有证据：

```bash
curl -s -X POST http://localhost:8010/v1/runs/${RUN_ID}/review \
  -H "Content-Type: application/json" \
  -d '{
    "action": "request_rerun",
    "reviewer": "alice",
    "resume_from": "draft_report",
    "operator_note": "Focus the report on pricing trends; evidence is sufficient."
  }' | python -m json.tool
```

**预期响应**：

```json
{
  "message": "Re-run enqueued",
  "new_run_id": "run-<new-uuid>"
}
```

新运行将：

- 从父运行继承 `plan`、`tool_plan`、`evidence` 和 `findings`
- 仅重新执行 `draft_report` 和 `apply_human_review`
- 在步骤表中将所有跳过的节点记录为 `status=SKIPPED`
- 在元数据中设置 `parent_run_id` 和 `resume_from`

`resume_from` 的有效值及其跳过范围：

| Checkpoint            | 跳过的节点                             | 重新执行的节点                                |
| --------------------- | -------------------------------------- | --------------------------------------------- |
| `plan_research`       | `ingest_brief`                         | 从 plan_research 起的所有节点                 |
| `route_tools`         | `ingest_brief`, `plan_research`        | `route_tools` → evidence → report             |
| `synthesize_findings` | `ingest_brief` … `synthesize_findings` | `draft_report`, `apply_human_review`          |
| `draft_report`        | `ingest_brief` … `merge_evidence`      | `synthesize_findings`, `draft_report`, review |

> **在 UI 中**：打开 **Review** 标签页，从 **Resume from checkpoint** 下拉菜单选择检查点，填写 Operator note，然后点击 **Request Re-run**。

---

## 第 9 步 — 查看续跑结果

```bash
NEW_RUN_ID="run-<new-uuid>"

# See which nodes were skipped
curl -s http://localhost:8010/v1/runs/${NEW_RUN_ID}/trace \
  | python -m json.tool | grep -A10 '"reused_checkpoints"'

# Confirm parent linkage
curl -s http://localhost:8010/v1/runs/${NEW_RUN_ID} \
  | python -m json.tool | grep -E '"parent_run_id|"resume_from'
```

> **在 UI 中**：打开新运行的 **Trace** 标签页，查看紫色 **Reused Checkpoints** 面板和蓝色 **Resume Lineage** 区块。

---

## 第 10 步 — 审查治理记录

```bash
# Full audit log (paginated)
curl -s "http://localhost:8010/v1/audit?limit=20" | python -m json.tool

# LLM calls for the resumed run (tokens, latency, model, prompt version)
curl -s http://localhost:8010/v1/runs/${NEW_RUN_ID}/llm-calls | python -m json.tool
```

> **在 UI 中**：打开 **Governance** 标签页，查看 token 用量汇总、工具错误计数及每次 LLM 调用的详细记录。

---

## 演示场景

| 场景                   | 步骤                                        |
| ---------------------- | ------------------------------------------- |
| 正常路径 — 自动批准    | 1 → 2 → 3 (wait SUCCEEDED) → 4 → 5 → 6      |
| HITL 人工审核流程      | 1 → 2 → 3 (NEEDS_REVIEW) → 7A / 7B          |
| 部分重跑（仅重跑报告） | 1 → 2 → 7 (request_rerun, draft_report) → 9 |
| 治理与审计             | any run → 10                                |
| 连接器错误分类         | Steps tab → connector error kind badge      |

---

## 故障排查

| 现象                                    | 可能原因                     | 解决方法                                  |
| --------------------------------------- | ---------------------------- | ----------------------------------------- |
| 加入队列时返回 `{"detail":"Not found"}` | 任务 ID 有误或数据库未初始化 | 重新确认任务 ID                           |
| 运行一直停留在 `QUEUED`                 | Worker 未启动                | 执行 `python apps/worker/worker.py`       |
| 审核时返回 `HTTP 403`                   | 已启用鉴权但未传递密钥       | 添加 `X-API-Key` 请求头或在 UI 中设置密钥 |
| 报告为 `None`                           | Worker 在运行中途崩溃        | 查看 Worker 日志，删除任务后重新加入队列  |
| 所有步骤均为 `SKIPPED`                  | 续跑起点超出所有节点范围     | 选择更靠前的 `resume_from` 检查点         |
