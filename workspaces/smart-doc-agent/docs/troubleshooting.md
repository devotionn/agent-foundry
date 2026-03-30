# smart-doc-agent 踩坑记录

> 记录开发与调试过程中遇到的真实问题及解决方案，供后续维护参考。
>
> 时间：2026-03-26

---

## 坑 1：Embedding API 返回 404 — `coding` 端点不支持 embedding

### 症状

上传文档后状态一直是 `error`，`error_message` 为：

```
Embedding batch failed: Error code: 404
```

### 根本原因

根目录 `d:\code\my-first-agent\.env` 中配置了：

```env
BASE_URL=https://coding.dashscope.aliyuncs.com/v1
```

这个 `coding` 专用端点**只服务于 LLM 代码补全类模型**（如 `qwen3-coder-plus`），不提供 `text-embedding-v1` 接口，因此请求直接 404。

Pydantic `BaseSettings` 加载顺序为 `[workspace/.env, repo_root/.env]`，**根目录 `.env` 中的同名 key 会覆盖 workspace `.env`**，导致 `BASE_URL` 被意外替换。

### 解决方案

在 `apps/api/core/config.py` 中拆分 LLM URL 与 Embedding URL：

```python
# 之前：embedding 复用 LLM 的 BASE_URL
BASE_URL: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"

# 之后：单独维护 embedding 端点
BASE_URL: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
EMBEDDING_BASE_URL: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
```

在 `apps/api/rag/embeddings.py` 的 `DashScopeEmbeddings.__init__` 中改用 `settings.EMBEDDING_BASE_URL`。

同时在 `.env`、`.env.example`、`docker-compose.yml` 中均补充 `EMBEDDING_BASE_URL` 字段。

---

## 坑 2：API Key 仅对 `coding` 端点有效，标准 DashScope 端点返回 401

### 症状

切换到标准端点后，embedding 仍然失败：

```
Embedding batch failed: Error code: 401 - Invalid API key
```

### 根本原因

当前项目所用的 API Key（示例：`<project-scoped-api-key>`）是**阿里云编程专属套餐**的 Key，仅对 `coding.dashscope.aliyuncs.com` 端点有效，无法访问标准的 `text-embedding-v1` 模型。

### 解决方案

切换为**本地 Embedding**，在 `workspace/.env` 中设置：

```env
EMBEDDING_PROVIDER=local
```

本地实现使用 `sklearn.TfidfVectorizer`，无需任何 API Key，完全离线运行。

---

## 坑 3：`LocalEmbeddingsProvider` 接口错误，调用了不存在的方法

### 症状

切换到 `EMBEDDING_PROVIDER=local` 后，embedding 仍然报错：

```
AttributeError: 'LocalEmbeddings' object has no attribute 'embed_query'
```

### 根本原因

原代码中 `LocalEmbeddingsProvider` 的实现：

```python
class LocalEmbeddingsProvider:
    def __init__(self):
        self._model = LocalEmbeddings()  # 课程 shared utils 里的类

    async def embed_texts(self, texts):
        return [self._model.embed_query(t) for t in texts]  # ❌ 方法不存在

    async def embed_query(self, text):
        return self._model.embed_query(text)  # ❌ 方法不存在
```

而 `LocalEmbeddings`（来自课程 `shared` 模块）实际只有 `encode()` 和 `similarity()` 两个方法，没有 `embed_query()`。

### 解决方案

完全重写 `LocalEmbeddingsProvider`，使用 `sklearn.feature_extraction.text.TfidfVectorizer`：

```python
class LocalEmbeddingsProvider:
    _DIM = 512

    def __init__(self) -> None:
        from sklearn.feature_extraction.text import TfidfVectorizer
        self._vectorizer = TfidfVectorizer(max_features=self._DIM, sublinear_tf=True)
        self._fitted = False

    def _fit_if_needed(self, texts: list[str]) -> None:
        if not self._fitted:
            self._vectorizer.fit(texts)
            self._fitted = True

    def _to_vector(self, text: str) -> list[float]:
        vec = self._vectorizer.transform([text])
        arr = vec.toarray()[0]
        # 对齐到固定维度 _DIM（不足补零）
        result = [0.0] * self._DIM
        for i, v in enumerate(arr[: self._DIM]):
            result[i] = float(v)
        return result

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        self._fit_if_needed(texts)
        return [self._to_vector(t) for t in texts]

    async def embed_query(self, text: str) -> list[float]:
        self._fit_if_needed([text])
        return self._to_vector(text)
```

验证输出：3 个文本 → 3×512 float 向量，`embed_query` → 512 维向量。

---

## 坑 4：LangGraph `workflow.ainvoke()` 返回 `AddableValuesDict` 而非 `AgentState`

### 症状

RAG chat 接口返回 500，日志报错：

```
AttributeError: 'AddableValuesDict' object has no attribute 'citations'
```

### 根本原因

`rag_service.py` 中：

```python
result: AgentState = await workflow.ainvoke(state)  # 类型注解是错的！
result.citations  # ❌ AddableValuesDict 没有属性访问
```

LangGraph 的 `StateGraph.ainvoke()` **实际返回 `langgraph.pregel.io.AddableValuesDict`**（本质上是个 `dict`），而不是 `AgentState` dataclass 实例，即使 `State` 定义为 dataclass 也如此。Python 的类型注解不做运行时检查，所以不会提前报错。

### 解决方案

在拿到结果后手动重建 dataclass 实例：

```python
raw = await workflow.ainvoke(state)
# LangGraph 返回 AddableValuesDict，需要重建 dataclass
if not isinstance(raw, AgentState):
    result = AgentState(**raw)
else:
    result = raw
```

### 延伸说明

如果将 `AgentState` 改为继承 `TypedDict` 而非 `@dataclass`，则可以直接用 `raw["citations"]` 访问，也是一种规避方式，但会失去 dataclass 的默认值和 `__init__` 便利性。

---

## 坑 5：uvicorn 后台进程无法通过 `Stop-Process` 彻底杀死

### 症状

想要重启 API 以让新配置生效，但：

```powershell
netstat -ano | findstr ":8000"
# 反复出现 3 个 PID，kill 后立即复活
```

### 根本原因

uvicorn 以 `--reload` 模式启动时会产生**主进程 + watchdog 子进程**两层结构。`Stop-Process` 只杀了子进程，watchdog 会立即重新拉起。另外 Windows 的 Hyper-V/WSL NAT 层也会在 `netstat` 中显示 PID 0 的端口占用条目，无法 kill。

### 解决方案

不要试图杀死 8000 端口的进程，改为**在新端口（8001）启动干净的进程**：

```powershell
# 必须使用 --app-dir 指定 API 目录，否则 uvicorn 找不到 main 模块
d:\code\my-first-agent\.venv\Scripts\python.exe -m uvicorn main:app `
    --app-dir "d:\code\my-first-agent\workspaces\smart-doc-agent\apps\api" `
    --host 0.0.0.0 --port 8001
```

直接 `cd` 到目录再运行 `python -m uvicorn main:app` 也可以，但在 VS Code 终端中 `Set-Location` 经常被工具简化掉导致 CWD 丢失，所以用 `--app-dir` 更可靠。

---

## 坑 6：VS Code 终端工具会简化并截断命令

### 症状

让终端执行：

```powershell
Set-Location "apps/api"; python -m uvicorn main:app --port 8001 2>&1 | Select-Object -First 5
```

实际执行的是被工具简化后的版本，`Set-Location` 被去掉，且 `Select-Object -First 5` 在拿到 5 行输出后就终止了进程。

### 规律

- `run_in_terminal` 工具会简化链式命令，有时会丢弃前面的 `cd`/`Set-Location`
- `isBackground=false` 时，管道到 `Select-Object -First N` 会在输出满 N 行后关闭进程（适用于快速检查，但会误杀服务器进程）
- `isBackground=true` 时命令才会真正在后台持续运行

### 解决方案

- 需要持续运行的服务一律使用 `isBackground=true`
- 通过 `--app-dir` 参数代替 `cd + 相对路径`，避免依赖 CWD
- 不要在服务器启动命令中使用管道截断（如 `| Select-Object -First N`）

---

## 坑 7：Chat 接口路径错误 — `/api/v1/sessions` 实际是 `/api/v1/chat/sessions`

### 症状

调用 `POST /api/v1/sessions` 创建会话，返回 404：

```json
{ "detail": "Not Found" }
```

### 根本原因

Chat 相关路由统一挂载在 `/api/v1/chat/` 前缀下，完整路径为：

```
POST   /api/v1/chat/sessions                        # 创建会话
GET    /api/v1/chat/sessions                        # 列出会话
GET    /api/v1/chat/sessions/{session_id}           # 获取会话详情
DELETE /api/v1/chat/sessions/{session_id}           # 删除会话
POST   /api/v1/chat/sessions/{session_id}/messages  # 发送消息
```

而文档相关路由在 `/api/v1/documents/`，健康检查在 `/api/v1/health`。

### 解决方案

不确定路径时，先访问 `/openapi.json` 查完整路由表：

```powershell
Invoke-RestMethod "http://localhost:8001/openapi.json" |
    Select-Object -ExpandProperty paths |
    Get-Member -MemberType NoteProperty |
    Select-Object Name
```

---

## 坑 8：会话创建响应没有 `data` 包装层

### 症状

调用 `POST /api/v1/chat/sessions` 后，用 `r.json()["data"]["id"]` 取 session_id 抛出 `KeyError: 'data'`。

### 根本原因

不同接口的响应结构**不统一**：

| 接口                                | 响应结构                                              |
| ----------------------------------- | ----------------------------------------------------- |
| `POST /documents/upload`            | `{"data": {"id": "...", "status": "pending", ...}}`   |
| `GET /documents/{id}`               | 直接返回文档对象，无 `data` 包装                      |
| `POST /chat/sessions`               | **直接返回会话对象**，无 `data` 包装                  |
| `POST /chat/sessions/{id}/messages` | `{"user_message": {...}, "assistant_message": {...}}` |

没有统一的 `ApiResponse<T>` 包装层，各端点风格不一致。

### 解决方案

调用时用 `.get("data", r.json())` 做防御性取值，或针对每个端点单独处理：

```python
# 文档上传有 data 包装
doc_id = r.json()["data"]["id"]

# 会话创建直接是对象
resp = r.json()
session_id = resp.get("data", resp)["id"]

# 消息发送是 user_message / assistant_message 两个字段
body = r.json()
answer = body["assistant_message"]["content"]
citations = body["assistant_message"]["citations"]
```

---

## 坑 9：升级前遗留的 `error` 状态文档永久留存数据库

### 症状

修复 embedding 之前上传的文档，状态永远停在 `status: error`，即使 embedding 已经修好，重新查询这些文档也不会自动重试。

### 根本原因

文档状态机是单向的：`pending → processing → ready / error`。一旦进入 `error` 状态，没有自动重试或重置机制。修复 embedding bug 之后已入库的 error 文档不受影响。

### 解决方案

手动删除旧的 error 文档，重新上传：

```powershell
# 列出所有文档，找出 status=error 的
Invoke-RestMethod "http://localhost:8001/api/v1/documents" | ConvertTo-Json -Depth 5

# 逐个删除
Invoke-RestMethod "http://localhost:8001/api/v1/documents/{doc_id}" -Method Delete
```

或直接删除 SQLite 数据库文件重置（仅开发环境）：

```powershell
Remove-Item "workspaces\smart-doc-agent\storage\app.db" -Force
```

---

## 坑 10：`GET /documents` 和 `GET /chat/sessions` 不带参数时返回空

### 症状

```python
r = httpx.get("http://localhost:8001/api/v1/documents")
print(r.json())  # {"data": [], "total": 0}  ← 明明有数据却返回空
```

### 根本原因

文档和会话接口都**按 knowledge_base_id 隔离**。不传此参数时，API 不返回任何数据（而不是返回全部）。这是有意设计，但没有在 API 文档中明确说明。

### 影响

编写测试清理函数时，直接 `GET /documents` 拿不到任何数据，导致旧数据无法清理，后续测试被遗留数据污染（文档计数多出 1 条）。

### 解决方案

凡需要枚举/清理数据，必须显式指定 `knowledge_base_id`：

```python
# 错误：拿不到数据
r = client.get("/api/v1/documents")

# 正确：指定 KB
r = client.get("/api/v1/documents", params={"knowledge_base_id": "my-kb"})
```

测试清理函数需要遍历所有已知 KB 名：

```python
TEST_KBS = ["test-kb", "rag-full-test", ...]

async def clean_db(client):
    for kb in TEST_KBS:
        docs = client.get("/documents", params={"knowledge_base_id": kb}).json()["data"]
        for doc in docs:
            client.delete(f"/documents/{doc['id']}")
```

---

## 快速参考

| 问题                                        | 关键文件                               | 状态              |
| ------------------------------------------- | -------------------------------------- | ----------------- |
| Embedding 404                               | `core/config.py` + `rag/embeddings.py` | ✅ 已修复         |
| API Key 401                                 | `workspace/.env`                       | ✅ 切换为 local   |
| LocalEmbeddings 接口错误                    | `rag/embeddings.py`                    | ✅ 已重写         |
| AgentState dict 访问错误                    | `services/rag_service.py`              | ✅ 已修复         |
| uvicorn 进程无法重启                        | —                                      | ✅ 改用 8001 端口 |
| Chat 路由路径 `/chat/sessions`              | `api/v1/chat.py`                       | ✅ 已确认         |
| 响应结构不统一                              | 各端点                                 | ✅ 已记录         |
| error 状态文档不自动重试                    | `services/document_service.py`         | ✅ 手动删除重传   |
| `/documents`+`/sessions` 不带 kb 参数返回空 | 所有列表端点                           | ✅ 已记录         |

### 当前生产配置（2026-03-26）

```env
BASE_URL=https://coding.dashscope.aliyuncs.com/v1   # LLM 用 coding 端点
EMBEDDING_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1  # 备用，当前未生效
EMBEDDING_PROVIDER=local                             # 使用本地 TF-IDF embedding
DEFAULT_MODEL=qwen3-coder-plus
```

> ⚠️ 如果将来拿到能访问标准 DashScope embedding 端点的 API Key，
> 将 `EMBEDDING_PROVIDER` 改回 `dashscope` 即可，无需改代码。
