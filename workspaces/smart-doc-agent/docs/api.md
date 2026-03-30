# API 参考 — Smart Doc Agent

基础 URL：`http://localhost:8000/api/v1`

所有响应遵循统一信封格式：

```json
{ "data": <payload>, "error": null }
// 或出错时：
{ "data": null, "error": { "code": "DOC_NOT_FOUND", "message": "...", "request_id": "uuid" } }
```

---

## 健康检查

### GET /health

返回服务存活状态及各组件状态。

**响应 200**

```json
{
  "status": "ok",
  "components": {
    "database": "ok",
    "vector_store": "ok",
    "llm": "ok"
  },
  "version": "0.1.0"
}
```

---

## 文档管理

### POST /documents/upload

上传文档并触发摄取流水线。

**请求**：`multipart/form-data`

- `file`（必填）：文件二进制 — PDF、TXT 或 MD
- `knowledge_base_id`（可选，字符串）：文档分组；默认为 `"default"`

**约束**：

- 文件大小上限：10 MB
- 允许类型：`application/pdf`、`text/plain`、`text/markdown`
- 魔数字节校验（不仅依赖扩展名）

**响应 201**

```json
{
  "data": {
    "doc_id": "uuid",
    "filename": "example.pdf",
    "status": "indexed",
    "chunk_count": 42,
    "knowledge_base_id": "default",
    "created_at": "2026-03-26T12:00:00Z"
  }
}
```

**错误码**：

- `FILE_TOO_LARGE`（413）
- `FILE_TYPE_NOT_ALLOWED`（422）
- `PARSE_FAILED`（422）
- `INDEX_FAILED`（500）

---

### GET /documents

列出所有文档。

**查询参数**：

- `knowledge_base_id`（可选）：按知识库过滤
- `limit`（默认 20，最大 100）
- `offset`（默认 0）

**响应 200**

```json
{
  "data": {
    "items": [
      {
        "doc_id": "uuid",
        "filename": "...",
        "status": "indexed",
        "chunk_count": 42,
        "knowledge_base_id": "default",
        "created_at": "..."
      }
    ],
    "total": 5,
    "limit": 20,
    "offset": 0
  }
}
```

---

### GET /documents/{doc_id}

获取文档元数据。

**响应 200** — 结构与上方单条数据相同。
**错误**：`DOC_NOT_FOUND`（404）

---

### DELETE /documents/{doc_id}

删除文档并从向量数据库中移除其所有分块。

**响应 204** — 无响应体。
**错误**：`DOC_NOT_FOUND`（404）

---

## 对话

### POST /chat/sessions

创建新的对话会话。

**请求体**（可选 JSON）：

```json
{ "knowledge_base_id": "default", "title": "我的问答" }
```

**响应 201**

```json
{
  "data": {
    "session_id": "uuid",
    "knowledge_base_id": "default",
    "title": "我的问答",
    "created_at": "..."
  }
}
```

---

### GET /chat/sessions

列出对话会话。

**响应 200** — 分页列表。

---

### GET /chat/sessions/{session_id}

获取会话元数据及最近 20 条消息。

---

### POST /chat/sessions/{session_id}/messages

提问。根据 `Accept` 请求头返回流式 SSE 或完整 JSON。

**请求体**：

```json
{ "query": "退款政策是什么？" }
```

**响应（JSON，Accept: application/json）200**

```json
{
  "data": {
    "message_id": "uuid",
    "query": "退款政策是什么？",
    "answer": "根据文档，退款政策规定……",
    "citations": [
      {
        "doc_id": "uuid",
        "filename": "policy.pdf",
        "chunk_index": 3,
        "excerpt": "退款将在 7 个工作日内处理……",
        "score": 0.87
      }
    ],
    "is_grounded": true,
    "latency_ms": 1240
  }
}
```

**响应（SSE，Accept: text/event-stream）**

```
data: {"type": "token", "content": "根据"}
data: {"type": "token", "content": "文档"}
...
data: {"type": "citations", "citations": [...]}
data: {"type": "done", "is_grounded": true, "latency_ms": 1240}
```

**错误码**：

- `SESSION_NOT_FOUND`（404）
- `QUERY_TOO_LONG`（422）
- `NO_DOCUMENTS_IN_KB`（422）
- `LLM_ERROR`（502）
- `RETRIEVAL_EMPTY` — 在答案中优雅处理，不作为 HTTP 错误

---

### DELETE /chat/sessions/{session_id}

删除会话及其消息历史。

**响应 204**

---

## 速率限制

| 接口                              | 限制             |
| --------------------------------- | ---------------- |
| POST /documents/upload            | 每 IP 10 次/分钟 |
| POST /chat/sessions/{id}/messages | 每 IP 30 次/分钟 |
| 其他所有接口                      | 每 IP 60 次/分钟 |

超出限制返回 HTTP 429，并携带 `Retry-After` 响应头。
