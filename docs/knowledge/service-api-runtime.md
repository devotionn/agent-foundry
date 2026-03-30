# Service API 运行时设计 — FastAPI + App 工厂模式

> **知识点定位**：这篇文档讲"把 Agent 服务化时的运行时关键决策"——从接口契约到 App 工厂，从 session 生命周期到日志追踪。对应 Unit 9 `unit9-service-api`。

---

## 1. 为什么要服务化

| 形态     | 交付对象 | 状态管理   | 并发       | 可测试性          |
| -------- | -------- | ---------- | ---------- | ----------------- |
| CLI 脚本 | 人类     | 单次运行   | 单线程     | 难（stdout）      |
| API 服务 | 其他系统 | 跨请求持久 | 多请求并发 | 容易（HTTP 契约） |

一旦变成 API 服务，你必须显式化：请求参数、响应结构、会话标识、错误码、健康探测。

---

## 2. 接口契约：Pydantic 做边界守卫

```python
class ChatRequest(BaseModel):
    session_id: str = Field(..., min_length=1, max_length=80)
    message:    str = Field(..., min_length=1, max_length=4000)

class ChatResponse(BaseModel):
    session_id:           str
    answer:               str
    used_tools:           list[str]
    trace_id:             str
    has_summary:          bool
    recent_message_count: int
```

**为什么 min_length=1**：空字符串在语义上是无效输入，但 Python 的 `str` 类型允许它。Pydantic 的 `Field(min_length=1)` 在 HTTP 层把这个约束显式化——调用方得到 422 而不是业务层崩溃。

**`trace_id` 的作用**：每次 `chat()` 调用生成一个唯一 hex（`uuid.uuid4().hex[:12]`），同步写入 `request_log.jsonl`。出问题时调用方报 trace_id，你可以精确定位那条日志。

---

## 3. App 工厂模式

### 反模式：模块级全局 service

```python
# ❌ 这样写会在 import app 时立刻触发 ApiAssistantService() 初始化
service = ApiAssistantService()

@app.post("/chat")
def chat(payload):
    return service.chat(...)
```

**问题**：

- 没有 API key 的 CI 环境 `import app` 就崩
- 测试无法注入 mock service（除非 patch sys.modules）
- 测试之间 service 状态不隔离

### 正确模式：`create_app()` 工厂

```python
def create_app(service: ApiAssistantService | None = None) -> FastAPI:
    _svc = []

    if service is not None:
        _svc.append(service)          # 测试：直接使用注入的 mock

    fastapp = FastAPI(...)

    @fastapp.on_event("startup")
    def _startup():
        if not _svc:
            _svc.append(ApiAssistantService())  # 生产：startup 时懒创建

    @fastapp.post("/chat")
    def chat(payload: ChatRequest):
        return _svc[0].chat(...)

    return fastapp

app = create_app()  # 模块级：生产入口，不会立刻初始化 service
```

**优势**：

- `import app` 不触发 OpenAI client 初始化
- 测试注入 mock：`create_app(service=mock_svc)`
- 每个测试用例可以拿到干净的 app 实例

---

## 4. Session 生命周期

```
POST /chat (session_id="u1", message="hello")
    ↓
get_or_create_session("u1")   # 不存在 → 创建空 SessionState
    ↓
build_messages(state, "hello", SYSTEM_PROMPT, window=6)
    ↓
_call_llm(messages, tools=[...])
    ↓
handle tool_calls (循环最多 4 轮)
    ↓
state.recent_messages += [user_msg, assistant_msg]
state.total_turns += 1
    ↓
_compress_if_needed()         # 超过 10 条 → LLM 摘要 → 更新 state.summary
    ↓
save_sessions()               # 持久化到 data/sessions.json
    ↓
_write_log()                  # 追加 data/request_log.jsonl
    ↓
return ChatResponse(...)
```

### Session 状态字段说明

| 字段              | 类型         | 说明                                    |
| ----------------- | ------------ | --------------------------------------- |
| `session_id`      | `str`        | 业务侧标识，由调用方负责生成            |
| `summary`         | `str`        | 摘要记忆：旧消息被压缩后存这里          |
| `recent_messages` | `list[dict]` | 滑动窗口：最近 N 条 user/assistant 消息 |
| `total_turns`     | `int`        | 累计对话轮数（不重置）                  |
| `updated_at`      | `str`        | 最后一次更新的 ISO 时间戳               |

---

## 5. 多轮工具调用循环

```python
for round_idx in range(MAX_TOOL_ROUNDS):
    force_text = (round_idx == MAX_TOOL_ROUNDS - 1)
    response = _call_llm(
        messages,
        tools=TOOL_DEFINITIONS,
        tool_choice="none" if force_text else "auto",   # 最后一轮强制文本回答
    )
    choice = response.choices[0]

    if choice.finish_reason == "tool_calls":
        # 1. 把 assistant tool_call 消息追加进 messages
        # 2. 执行所有 tool calls
        # 3. 把 tool result 追加进 messages
        continue  # 继续下一轮

    # 文本回答 → 跳出循环
    answer = choice.message.content
    break
```

**为什么最后一轮强制文本**：防止模型一直循环调工具而不给最终答案。`tool_choice="none"` 强制模型用文字回答。

**为什么 MAX_TOOL_ROUNDS = 4**：大多数问题 1-2 轮工具调用就够了。设上限是为了避免失控消耗。

---

## 6. 摘要压缩策略

```
recent_messages 超过 SUMMARY_TRIGGER（10条）
    ↓
split_for_compression(recent_messages, WINDOW_SIZE=6)
    → old_msgs: 前 N 条（会被压缩）
    → window:   最近 6 条（保留原文）
    ↓
尝试 LLM 摘要（build_summary_messages → _call_llm）
    ↓ 失败时
fallback_summary（保留上一次摘要 or 截断文本）
    ↓
state.summary = new_summary
state.recent_messages = window
```

**失败降级的重要性**：摘要失败不能让整个 `chat()` 崩溃——用 `try/except Exception` + fallback，保证会话继续。

---

## 7. 请求日志（request_log.jsonl）

```json
{
  "timestamp": "2025-07-14T10:30:00.123456",
  "trace_id": "a1b2c3d4e5f6",
  "session_id": "demo-1",
  "user_input": "2的10次方",
  "answer": "1024",
  "used_tools": ["calculator"],
  "latency_ms": 1234.56
}
```

- **JSONL 格式**（每行一条 JSON）：易于 `grep`、`jq`、流式读取
- **`latency_ms`**：用 `time.perf_counter()` 测量，包括所有工具调用轮次
- **`used_tools`**：去重的工具名列表，方便统计工具使用频率

---

## 8. HTTP 错误映射

| 场景                   | HTTP 状态码 | 触发方式                                |
| ---------------------- | ----------- | --------------------------------------- |
| 缺少必需字段           | 422         | Pydantic 自动校验                       |
| 字段值不合法（空串等） | 422         | Pydantic `Field(min_length=...)`        |
| session 不存在         | 404         | `HTTPException(status_code=404)`        |
| 内部错误（LLM 超时等） | 500         | `except Exception → HTTPException(500)` |

422 是 FastAPI + Pydantic 的默认错误码，优于 400——它携带了精确的字段级错误信息。

---

## 9. 测试策略：三层全部可离线验证

| 层                    | 测试工具                               | 需要 API key |
| --------------------- | -------------------------------------- | ------------ |
| `unit9_shared.py`     | 直接 assert                            | 否           |
| `ApiAssistantService` | 注入临时路径 + mock `_call_llm`        | 否           |
| `app.py` 路由         | `TestClient(create_app(service=mock))` | 否           |

```python
# 示例：路由测试

from unittest.mock import Mock
from fastapi.testclient import TestClient
from app import create_app
from service_assistant import ApiAssistantService

mock_svc = Mock(spec=ApiAssistantService)
mock_svc.chat.return_value = {
    "session_id": "t1", "answer": "好的", "used_tools": [],
    "trace_id": "abc000", "has_summary": False, "recent_message_count": 2,
}

client = TestClient(create_app(service=mock_svc))
resp = client.post("/chat", json={"session_id": "t1", "message": "你好"})
assert resp.status_code == 200
assert resp.json()["trace_id"] == "abc000"
```

**FastAPI TestClient**：基于 `requests` 的同步客户端，无需启动真实服务器。是测试路由、Pydantic 校验、错误映射的标准工具。

---

## 10. 生产启动命令

```bash
# 开发模式（热重载）
uvicorn app:app --reload --host 127.0.0.1 --port 8100

# 生产模式（多 worker）
uvicorn app:app --host 0.0.0.0 --port 8100 --workers 4
```

**注意**：多 worker 模式下 `sessions.json` 会有写竞争问题（Phase 1 教学范围内不处理，Phase 2 用 LangGraph / 数据库解决）。
