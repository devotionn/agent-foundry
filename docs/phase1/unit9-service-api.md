# Unit 9 — 服务化封装与 API 化

> **一句话定位**：这一课把前面手写过的 Agent 能力封成一个可调用的 FastAPI 服务，让项目第一次具备“对外提供接口”的交付形态。

---

## 目录

1. [这节课要做什么](#1-这节课要做什么)
2. [先建立整体认知](#2-先建立整体认知)
3. [数据是怎么流动的](#3-数据是怎么流动的)
4. [项目文件说明](#4-项目文件说明)
5. [先跑最小结果](#5-先跑最小结果)
6. [核心代码讲解](#6-核心代码讲解)
7. [为什么这么设计](#7-为什么这么设计)
8. [新手最容易踩的坑](#8-新手最容易踩的坑)
9. [学完这一课后你应该能回答](#9-学完这一课后你应该能回答)
10. [完成 Phase 1 的标准](#10-完成-phase-1-的标准)
11. [测试数据与手工验收建议](#11-测试数据与手工验收建议)12. [架构说明：三层分离与 App 工厂模式](#12-架构说明三层分离与-app-工厂模式)

---

## 1. 这节课要做什么

**项目目录**：`projects/phase1-foundations/unit9-service-api/`

**文件**：

| 文件                     | 职责                                                                            |
| ------------------------ | ------------------------------------------------------------------------------- |
| `unit9_shared.py`        | **纯逻辑层**：session 状态、消息构建、压缩决策、工具执行、日志构造；可离线测试  |
| `service_assistant.py`   | **运行时层**：持有 OpenAI client、驱动工具调用循环、触发摘要压缩、写 JSONL 日志 |
| `app.py`                 | **HTTP 边界层**：Pydantic 模型、`create_app()` 工厂函数、路由、错误映射         |
| `demo_client.py`         | 本地演示脚本：依次调用 5 个步骤展示完整交互流程                                 |
| `data/api_cases.json`    | 9 组 API 验收测试 case（含 422 / 404 边界 case）                                |
| `data/sessions.json`     | session 状态持久化文件                                                          |
| `data/request_log.jsonl` | 请求日志（追加写，每行一条 JSON）                                               |

**本节目标**：

- 学会设计 `session_id`
- 学会定义 `/chat`、`/health`、`/sessions/{id}` 接口
- 学会把记忆与工具调用封装到 service 层
- 理解“CLI demo”和“API 服务”在交付上的本质区别

---

## 2. 先建立整体认知

一个 CLI 项目说明你已经能把能力拼起来；一个 API 服务说明你已经能把能力**对外提供**。

这两者的差别在于：

- CLI 面向人类输入输出
- API 面向其他系统输入输出

一旦进入 API 形态，很多事情都必须显式化：

- 请求参数长什么样
- 返回结果长什么样
- 会话怎么标识
- 错误怎么返回
- 服务健康状态怎么探测

所以 Unit 9 不是简单把 `print()` 换成 `return`，而是开始正式学习“系统边界”。

---

## 3. 数据是怎么流动的

```text
客户端 POST /chat
  ↓
FastAPI 校验 ChatRequest
  ↓
app.py 调用 ApiAssistantService.chat()
  ↓
service 层读取 session_id 对应的会话状态
  ↓
拼接上下文：system + summary + recent_messages + 当前输入
  ↓
调用 LLM，必要时进入 tool_calls 循环
  ↓
写回 recent_messages / summary / request_log
  ↓
返回结构化 ChatResponse
```

这一条链非常重要，因为它把 Phase 1 前面所有知识点都串起来了：

- API 调用
- 记忆管理
- Function Calling
- 结构化响应
- 日志记录

---

## 4. 项目文件说明

```text
unit9-service-api/
├── unit9_shared.py        ← 纯逻辑：可离线测试，不依赖 OpenAI
├── service_assistant.py   ← 运行时：ApiAssistantService（LLM / 文件 I/O）
├── app.py                 ← HTTP 边界：create_app() 工厂 + 路由
├── demo_client.py         ← 本地演示脚本（需先启动 uvicorn）
└── data/
    ├── api_cases.json     ← 9 组 API 验收 case（含边界 case）
    ├── sessions.json      ← session 状态持久化
    └── request_log.jsonl  ← 请求日志（追加写）
```

### 三层职责划分

```
unit9_shared.py           ← Layer 1: 纯函数，无副作用，可离线测试
service_assistant.py      ← Layer 2: 运行时，LLM client + 文件 I/O
app.py                    ← Layer 3: HTTP 边界，Pydantic + 路由
```

这是 Phase 1 里第一次出现真正的多层架构。为什么要三层？

- `unit9_shared.py` 里的逻辑（消息拼装、压缩决策、工具分发）无需联网也能测试
- `service_assistant.py` 隔离了 `_call_llm()` ——测试只需 mock 这一个方法
- `app.py` 的 `create_app(service=None)` 工厂函数使测试可以注入 mock service

---

## 5. 先跑最小结果

```powershell
cd C:\path\to\agent-foundry
.\.venv-course\Scripts\Activate.ps1
cd projects\phase1-foundations\unit9-service-api
uvicorn app:app --reload
```

启动后你可以访问：

- `GET /health`
- `POST /chat`
- `GET /sessions/{session_id}`
- `DELETE /sessions/{session_id}`

### 5.1 最小请求示例（PowerShell / Windows）

**推荐方式：用 PowerShell 的 `Invoke-RestMethod`，无需安装额外工具。**

**健康检查：**

```powershell
# 在新的 PowerShell 窗口里运行（保持 uvicorn 进程在另一个窗口）
Invoke-RestMethod -Uri "http://127.0.0.1:8000/health" -Method Get
```

预期输出：

```
status model
------ -----
ok     qwen-plus
```

**发送消息（触发 get_datetime）：**

```powershell
$body = @{
    session_id = "demo-1"
    message    = "现在几点了？"
} | ConvertTo-Json -Compress

Invoke-RestMethod `
    -Uri    "http://127.0.0.1:8000/chat" `
    -Method Post `
    -ContentType "application/json" `
    -Body   $body
```

预期输出（字段值示例，实际内容由模型生成）：

```
session_id          : demo-1
answer              : 当前时间是 2025-07-14 10:30:00。
used_tools          : {get_datetime}
trace_id            : a1b2c3d4e5f6
has_summary         : False
recent_message_count: 2
```

**触发 calculator：**

```powershell
$body = @{
    session_id = "demo-1"
    message    = "2 的 10 次方是多少"
} | ConvertTo-Json -Compress

Invoke-RestMethod `
    -Uri    "http://127.0.0.1:8000/chat" `
    -Method Post `
    -ContentType "application/json" `
    -Body   $body
```

预期 `used_tools` 包含 `calculator`，`answer` 里包含 `1024`。

**查看会话状态：**

```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:8000/sessions/demo-1" -Method Get
```

预期输出：

```
session_id     : demo-1
summary        :
recent_messages: {@{role=user; content=现在几点了？}, ...}
total_turns    : 2
updated_at     : 2025-07-14T10:30:00.123456
```

**删除会话：**

```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:8000/sessions/demo-1" -Method Delete
```

预期输出：

```
deleted    : True
session_id : demo-1
```

**删除不存在的会话（应返回 404）：**

```powershell
try {
    Invoke-RestMethod -Uri "http://127.0.0.1:8000/sessions/nonexistent-id" -Method Delete
} catch {
    Write-Host "HTTP $($_.Exception.Response.StatusCode.Value__) — 符合预期"
}
```

### 5.2 最小请求示例（bash / Linux / macOS）

如果你在 Linux 生产环境验证，用 `curl`：

```bash
# 健康检查
curl http://127.0.0.1:8000/health

# POST /chat
curl -X POST http://127.0.0.1:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"session_id": "demo-1", "message": "现在几点了？"}'

# GET /sessions/{session_id}
curl http://127.0.0.1:8000/sessions/demo-1

# DELETE /sessions/{session_id}
curl -X DELETE http://127.0.0.1:8000/sessions/demo-1
```

### 5.3 Swagger UI 交互式测试（最友好）

uvicorn 启动后，浏览器访问：

```
http://127.0.0.1:8000/docs
```

FastAPI 自动生成可交互的接口文档，点击任意端点 → **Try it out** → 填参数 → **Execute** 即可，比手写 `Invoke-RestMethod` 更方便入门。

**ReDoc 版本（阅读友好）：**

```
http://127.0.0.1:8000/redoc
```

---

## 6. 核心代码讲解

### 6.1 `unit9_shared.py` — 纯逻辑层

这个文件的所有函数都是纯函数（不涉及网络或文件）。核心导出：

```python
@dataclass
class SessionState:
    session_id: str
    summary: str = ""
    recent_messages: list[dict] = field(default_factory=list)
    total_turns: int = 0
    updated_at: str = ""

def build_messages(state, user_input, system_prompt, window_size=6): ...
def should_compress(recent_messages, trigger=10) -> bool: ...
def execute_tool(name, args) -> str: ...
def build_chat_result(session_id, answer, used_tools, trace_id, ...) -> dict: ...
```

**为什么这么拆**：纯逻辑可以在没有 API key 的 CI 环境里测试，25+ 个单元测试全部离线运行。

### 6.2 `service_assistant.py` — 运行时层

```python
class ApiAssistantService:
    WINDOW_SIZE = 6          # 保留在上下文里的最近消息数
    SUMMARY_TRIGGER = 10     # 超过这个数量触发压缩
    MAX_TOOL_ROUNDS = 4      # 工具调用最多几轮

    def __init__(self, sessions_file=..., log_file=...):
        # 两个路径均可注入 → 测试用临时文件，不污染真实数据

    def _call_llm(self, messages, tools=None, tool_choice="auto"):
        # 唯一触碰 OpenAI client 的函数 — 测试只需 mock 这一个方法
```

`sessions_file` 和 `log_file` 可以在测试时注入临时路径，不会污染真实数据。

### 6.3 `app.py` — App 工厂模式

```python
def create_app(service: ApiAssistantService | None = None) -> FastAPI:
    _svc = []

    @app.on_event("startup")
    def _startup():
        if not _svc:
            _svc.append(ApiAssistantService())  # 只在 startup 里初始化

    return app

app = create_app()  # 生产入口
```

**工厂模式的核心价值**：`import app` 不会立刻实例化 `ApiAssistantService`（不需要 API key）。
测试可以这样注入 mock：

```python
mock_svc = Mock(spec=ApiAssistantService)
mock_svc.chat.return_value = {
    "session_id": "t1", "answer": "ok", "used_tools": [],
    "trace_id": "abc123", "has_summary": False, "recent_message_count": 2,
}
test_app = create_app(service=mock_svc)
client = TestClient(test_app)
```

### 6.4 `ChatRequest` / `ChatResponse`

```python
class ChatRequest(BaseModel):
    session_id: str = Field(..., min_length=1, max_length=80)
    message:    str = Field(..., min_length=1, max_length=4000)
```

`session_id` 是多会话的核心字段。  
`trace_id` 是日志关联的 key：每次调用自动生成，写入 `request_log.jsonl`，出问题时能对上日志。

### 6.5 会话压缩机制（沿用 Unit 6）

```python
old_msgs, window = split_for_compression(state.recent_messages, WINDOW_SIZE)
state.summary = new_summary  # LLM 摘要，失败时降级到 fallback_summary
state.recent_messages = window  # 保留最近 WINDOW_SIZE 条
```

---

## 7. 为什么这么设计

### 为什么先做同步接口，而不是先做 streaming

因为 Phase 1 的目标是先把服务边界和数据流讲清楚。同步接口更容易让新手看懂整个请求生命周期。

### 为什么 `app.py` 不直接写所有逻辑

如果把会话、工具、日志、摘要都写进接口函数里，代码会很快失控。分层之后：

- HTTP 层更清晰
- 业务层更可测试
- 后续更容易迁移到 WebSocket、SSE、消息队列

### 为什么用 `create_app()` 工厂而不是模块级全局 service

模块级 `service = ApiAssistantService()` 会在 `import app` 时立刻执行，测试环境没有 API key 就崩了。工厂函数把初始化延迟到 startup 事件，并允许测试注入 mock。

### 为什么只保留少量工具

本单元重点不是扩充工具数量，而是理解"如何把 Agent 能力服务化"。保留少量核心工具，避免教学重心跑偏。

---

## 8. 新手最容易踩的坑

### 坑 1：没有 `session_id`

没有 session_id，就没有真正的多会话能力，服务只能退化成单次调用。

### 坑 2：把 CLI 输出逻辑直接搬进 API

CLI 面向人，API 面向系统。API 返回应该是结构化字段，而不是彩色打印和说明性废话。

### 坑 3：接口层和业务层混在一起

一旦混写，后续加日志、鉴权、流式返回时会非常难改。

### 坑 4：模块级初始化 service

`service = ApiAssistantService()` 写在模块顶层会在 import 时触发——没有 API key 就炸了。用 `create_app()` 工厂 + startup 事件延迟初始化。

### 坑 5：服务化后忘了日志

服务最怕"调用方说出错了，你这边什么都没留下"。`request_log.jsonl` 至少给了你最基本的排查抓手。

---

## 9. 学完这一课后你应该能回答

- 为什么服务化一定要先定义输入输出契约
- 为什么 `session_id` 是会话系统的核心字段
- 为什么 service 层应该独立于 HTTP 层
- 为什么 `create_app()` 工厂函数比模块级 `service = ...` 更适合测试
- 为什么要把纯逻辑单独放进 `unit9_shared.py`

---

## 10. 完成 Phase 1 的标准

学完 Unit 9 之后，如果你已经能做到下面这些事，就说明扩展版 Phase 1 真正打通了：

- 能自己写基本 Agent 循环
- 能自己做历史摘要和上下文裁剪
- 能自己约束结构化输出
- 能自己记录日志并跑最小评测集
- 能把 Agent 封成一个本地 API 服务

做到这里，再进入 LangChain、LangGraph、RAG，理解会明显更扎实。

---

## 11. 测试数据与手工验收建议

`data/api_cases.json` 现在包含 9 组 API 验收样例，覆盖：

1. `GET /health` — 正常返回 200
2. `POST /chat` 缺少 `message` — 422
3. `POST /chat` 缺少 `session_id` — 422
4. `POST /chat` 空字符串 `message` — 422
5. `POST /chat` 空字符串 `session_id` — 422
6. `GET /sessions/nonexistent-session-xyz` — 404
7. `DELETE /sessions/nonexistent-session-xyz` — 404
8. `POST /chat` 正常数学请求（mock）— 200 + 完整 schema
9. `POST /chat` 正常时间请求（mock）— 200 + 完整 schema

**手工验收步骤**：

1. 启动服务：`uvicorn app:app --host 127.0.0.1 --port 8100`
2. 运行 demo：`python demo_client.py`（观察 5 步完整流程）
3. 检查 `data/request_log.jsonl` 是否追加了新记录
4. 检查 `data/sessions.json` 是否更新

---

## 12. 架构说明：三层分离与 App 工厂模式

```
unit9_shared.py           ← Layer 1: 纯函数，无副作用，可离线测试
service_assistant.py      ← Layer 2: 运行时，LLM client + 文件 I/O
app.py                    ← Layer 3: HTTP 边界，Pydantic + 路由
```

**测试策略**：

| 层                    | 测试方式                               | 需要 API key |
| --------------------- | -------------------------------------- | ------------ |
| `unit9_shared.py`     | 直接导入，纯 Python assert             | 否           |
| `ApiAssistantService` | 注入临时文件路径，mock `_call_llm`     | 否           |
| `app.py` 路由         | `TestClient(create_app(service=mock))` | 否           |

三层全部可离线验证。实际 LLM 集成测试在 `test_phase2_live_smoke.py` 里单独运行。
