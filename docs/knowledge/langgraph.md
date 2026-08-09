# LangGraph — 有状态的 Agent 工作流框架

> **适用单元**：Unit 11+（贯穿 Phase 2 所有 Agent 开发）  
> **关联文档**：[Unit 11 教程](../phase2/unit11-langgraph.md) | [LangChain Core](langchain-core.md)  
> **前置知识**：[LangChain Core](langchain-core.md) | [Function Calling](function-calling.md)

---

## 1. 这个概念是什么

**一句大白话**：LangGraph 是一个把"有状态的多步骤 AI 工作流"变成有向图的框架。你用它来表示那些 LCEL 管道做不到的事：**有分支、有循环、有状态、多线程**。

**核心四要素：**

| 概念                 | 一句话                            | 生活类比                                 |
| -------------------- | --------------------------------- | ---------------------------------------- |
| **State**            | 系统的当前账本（所有节点共享）    | 工单单子，所有人都在这张单子上写信息     |
| **Node**             | 读账本、做处理、写变化量（delta） | 每个窗口/部门：拿单子→处理→写更新→传下去 |
| **Edge**             | 固定的"下一步走哪"                | 流程图里的实线箭头                       |
| **Router（条件边）** | 根据账本内容动态决定"下一步走哪"  | 流程图里的菱形判断框                     |

**第五个关键概念——Reducer：**

| 概念        | 一句话                                     |
| ----------- | ------------------------------------------ |
| **Reducer** | 把 Node 返回的 delta 合并进旧 State 的策略 |

---

## 2. 为什么会有这个概念

LCEL（Unit 10）解决了"线性链路"：A → B → C，三步走完。

但真实 Agent 有更复杂的需求，用表格说清楚：

| 需求                         | LCEL 能做吗    | LangGraph 的解法         |
| ---------------------------- | -------------- | ------------------------ |
| 根据问题类型走不同路径       | ❌（只有线性） | 条件边 + Router          |
| Tool 调用完再回到 Agent 继续 | ❌（没有循环） | 节点可以形成循环         |
| 多轮对话保持状态             | ❌（无状态）   | State + Reducer          |
| A 用户和 B 用户数据隔离      | ❌             | thread_id + Checkpointer |
| 某一步失败走备用路径         | ❌             | 错误边 + 兜底节点        |

---

## 3. 它解决什么问题

**没有 LangGraph 时，你手写一个带工具调用的 Agent 大概是这样：**

```python
# Phase 1 手写版——能用，但维护地狱
state = {"messages": [], "tool_results": {}}

while True:
    response = llm.call(state["messages"])

    if response.tool_calls:
        for tc in response.tool_calls:
            result = execute_tool(tc.name, tc.args)
            state["tool_results"][tc.id] = result
            state["messages"].append({"role": "tool", "content": result})
        continue  # 继续循环

    if "需要澄清" in response.content:
        user_input = ask_user()
        state["messages"].append({"role": "user", "content": user_input})
        continue  # 继续循环

    break
```

随着逻辑增加（加错误处理 / 加超时 / 加人工审核节点 / 加多 Agent），这个 `while True` + `if/else` 会变成难以维护的意大利面条代码。

**LangGraph 等价写法：**

```python
# 声明式，图结构清晰
graph.add_node("agent", agent_node)
graph.add_node("tools", tool_node)
graph.add_node("clarify", clarify_node)

graph.add_conditional_edges("agent", route_fn, {
    "tool_call": "tools",
    "clarify":   "clarify",
    "done":      END,
})
graph.add_edge("tools", "agent")      # 工具执行完 → 回到 agent
graph.add_edge("clarify", "agent")    # 澄清完 → 回到 agent
```

同样的逻辑，**图结构一眼能看清流程**，新增/修改节点不影响其他节点。

---

## 4. 在 Unit 11 中如何体现

### State 体现在哪

`state_graph_lab.py` 里的手写 dict 模拟了 State：

```python
state = {
    "messages": ["用户：帮我计算 12*8"],   # 消息历史
    "route": "tool",                       # 当前路由决定
    "tool_name": None,                     # 最近使用的工具
}
```

在真实 LangGraph 里：

```python
class AgentState(TypedDict):
    messages: Annotated[list[str], operator.add]  # add reducer
    route: str
    tool_name: str | None
```

### Reducer 体现在哪

`reduce_state()` 就是手写的 Reducer：

```python
def reduce_state(state, delta):
    result = dict(state)
    # messages 字段：追加（add reducer）
    if "messages" in delta:
        result["messages"] = [*state.get("messages", []), *delta["messages"]]
    # 其他字段：直接覆盖（last-write-wins reducer）
    for key, val in delta.items():
        if key != "messages":
            result[key] = val
    return result
```

### Router 体现在哪

`classify_route()` 就是路由函数：

```python
def classify_route(question: str) -> str:  # 返回字符串 → 决定走哪条边
    if any(k in question for k in ["计算", "天气", "时间"]):
        return "tool"
    if not question or len(question) < 4:
        return "clarify"
    return "direct"
```

---

## 5. 最小示例

### 5.1 最小 LangGraph（3个节点 + 条件边）

```python
import operator
from typing import Annotated
from typing_extensions import TypedDict
from langgraph.graph import StateGraph, END

class State(TypedDict):
    messages: Annotated[list[str], operator.add]   # 追加 reducer
    route: str

def router(state: State) -> dict:
    q = state["messages"][-1]
    return {"route": "tool" if "计算" in q else "direct"}

def tool_node(state: State) -> dict:
    return {"messages": ["[工具结果]: 42"]}   # 追加

def answer_node(state: State) -> dict:
    return {"messages": ["[直接回答]: 这是一个关于 LangGraph 的问题"]}

def decide(state: State) -> str:
    return state["route"]   # "tool" 或 "direct"

# 构建图
g = StateGraph(State)
g.add_node("router", router)
g.add_node("tool",   tool_node)
g.add_node("answer", answer_node)
g.set_entry_point("router")
g.add_conditional_edges("router", decide, {"tool": "tool", "direct": "answer"})
g.add_edge("tool",   END)
g.add_edge("answer", END)

graph = g.compile()
result = graph.invoke({"messages": ["帮我计算一下"], "route": ""})
print(result["messages"])
# → ['帮我计算一下', '[工具结果]: 42']
```

### 5.2 带持久化的多轮对话（加 MemorySaver）

```python
from langgraph.checkpoint.memory import MemorySaver

checkpointer = MemorySaver()
graph = g.compile(checkpointer=checkpointer)

# 第1轮：thread_id = "user_alice"
result1 = graph.invoke(
    {"messages": ["帮我计算 12*8"], "route": ""},
    config={"configurable": {"thread_id": "user_alice"}}
)

# 第2轮：同一 thread_id，自动恢复上一轮状态
result2 = graph.invoke(
    {"messages": ["再帮我算 100/4"], "route": ""},
    config={"configurable": {"thread_id": "user_alice"}}
)
# result2["messages"] 包含两轮所有消息！
```

---

## 6. 常见误区

### 误区1：Node 返回完整 State 而不是 delta

```python
# ❌ 错误：返回整个 state，会覆盖其他节点写入的字段
def tool_node(state: State) -> dict:
    return {
        "messages": state["messages"] + ["工具结果"],   # 手动追加
        "route": "done",
        "tool_name": "calculator",
    }

# ✅ 正确：只返回这一步新增/修改的字段
def tool_node(state: State) -> dict:
    return {
        "messages": ["工具结果"],   # Reducer 会追加
        "tool_name": "calculator",
        # route 没改，不需要返回
    }
```

### 误区2：以为 `thread_id` 只是一个标记，可以随便传

`thread_id` 是 Checkpointer 持久化 State 的 key。同一个 `thread_id` 的多次调用共享同一个 State（多轮对话）；不同 `thread_id` 的调用完全隔离。**用错 `thread_id` = 把两个用户的历史混在一起。**

```python
# A 用户的对话
graph.invoke(input, config={"configurable": {"thread_id": "alice"}})

# B 用户的对话——必须用不同 thread_id
graph.invoke(input, config={"configurable": {"thread_id": "bob"}})

# 同一个用户的第2轮——用同一个 thread_id
graph.invoke(input, config={"configurable": {"thread_id": "alice"}})   # 正确
graph.invoke(input, config={"configurable": {"thread_id": "bob"}})    # 错！用了 B 的历史
```

### 误区3：没有 Checkpointer 时以为多轮对话自动生效

没有 `checkpointer`，每次 `graph.invoke()` 都是全新的 State，没有记忆：

```python
graph = builder.compile()                            # 无 checkpointer → 无记忆
graph = builder.compile(checkpointer=MemorySaver())  # 有 checkpointer → 有记忆
```

### 误区4：条件边 mapping 的 key 和路由函数返回值不一致

```python
# 路由函数返回 "needs_tool"
def route_fn(state): return "needs_tool"

# 但 mapping 里写的是 "tool"——不匹配，运行时报错
builder.add_conditional_edges("router", route_fn, {
    "tool": "tool_node",    # ❌ key 是 "tool"，但函数返回 "needs_tool"
})
```

---

## 7. 新手最容易踩的坑

### 坑1：messages 字段没加 `Annotated`，变成了覆盖

```python
# 会覆盖，每次执行后只剩最后一个 Node 写的消息
class State(TypedDict):
    messages: list[str]                              # 覆盖

# 正确：追加
class State(TypedDict):
    messages: Annotated[list[str], operator.add]     # 追加
```

### 坑2：入口节点没设置 `set_entry_point()`

```python
g.add_node("router", router_fn)
# 忘了这行 → 图不知道从哪开始运行
g.set_entry_point("router")   # 必须设置！
```

### 坑3：循环图没有出口，运行超时

```python
# tool_node 完成后又回到 agent，agent 又总是返回 "tool"
# 没有出口 → 无限循环

# 必须保证某个条件下路由函数返回 END 方向
def route_fn(state):
    if state["round_count"] >= 5:
        return "done"      # ← 出口
    if state.get("tool_calls"):
        return "tool"
    return "done"

builder.add_conditional_edges("agent", route_fn, {
    "tool": "tool_node",
    "done": END,           # ← END 是 langgraph.graph.END 常量
})
```

### 坑4：State 字段初始值忘了给，运行时 `KeyError`

```python
# 调用时 messages 没给初始值
graph.invoke({"route": ""})   # KeyError: 'messages'

# 正确：给所有字段初始值
graph.invoke({"messages": [], "route": ""})
```

---

## 8. Windows 学习时怎么理解/操作

```powershell
# 安装
cd C:\path\to\agent-foundry
.\.venv-course\Scripts\Activate.ps1
python -m pip install -c requirements/course-constraints.txt -r requirements/phase2.txt

# 验证
python -c "from langgraph.graph import StateGraph, END; print('OK')"
python -c "from langgraph.checkpoint.memory import MemorySaver; print('OK')"
```

**Windows 具体注意事项：**

- `SqliteSaver`（本地文件持久化）在 Windows 路径写法要注意用 `Path` 对象而非字符串手写路径
- 调试时建议用 `graph.get_graph().draw_ascii()` 打印 ASCII 图结构，直观看到节点和边

---

## 9. Linux 生产环境下要注意什么

```bash
# 生产推荐使用 PostgresSaver 或 RedisSaver 做持久化，而非 MemorySaver（内存丢失）
pip install langgraph-checkpoint-postgres psycopg2-binary

# PostgresSaver 示例
from langgraph.checkpoint.postgres import PostgresSaver

with PostgresSaver.from_conn_string("postgresql://user:pass@host/db") as saver:
    saver.setup()   # 初次使用创建表
    graph = builder.compile(checkpointer=saver)
```

**生产环境注意：**

| 场景       | 开发/学习                           | 生产推荐                                            |
| ---------- | ----------------------------------- | --------------------------------------------------- |
| 状态持久化 | `MemorySaver`（内存，进程结束丢失） | `PostgresSaver` / `RedisSaver`                      |
| 线程管理   | 随机 `thread_id`                    | 与用户系统 ID 绑定（如 `user_id + session_id`）     |
| 日志       | `print()`                           | LangSmith 追踪 + 结构化日志                         |
| 超时控制   | 无                                  | `graph.invoke(..., config={"recursion_limit": 10})` |
| 并发       | 无                                  | `asyncio` + `graph.ainvoke()`                       |

---

## 10. 与其他相关概念的关系

```
Phase 1 手写工具循环（Unit 4/5）
        │
        │ "把 while True + if/else 变成有向图"
        ▼
  LangGraph（Unit 11）
        │                     │
        │ "加检索能力"          │ "使用 LCEL 组件作为节点"
        │                     ▼
        │             LangChain Core（Unit 10）
        │             PromptTemplate | ChatModel | OutputParser
        ▼
  RAG 检索节点（Unit 12/14）
  ─ Retriever 也是 Runnable
  ─ 可以直接作为 LangGraph 的一个节点
        │
        ▼
  RAG Agent（Unit 14）= LangGraph 工作流 + RAG 检索节点
  ─ 用户问题 → 路由 → 检索 → LLM 整合 → 回答
```

**关键关系：**

- LangGraph 的 Node 函数可以调用 LCEL 链（`node = lambda state: {"output": chain.invoke(state["input"])}`)
- 带 `ToolNode` 的 LangGraph 图在概念上等价于 Phase 1 的 `_execute_tools()` 循环
- Checkpointer 在 LangGraph 里的地位等价于 Phase 1 里你手写的 `save_session()` + `load_session()`

---

## 11. 学完后应该记住什么

### 三个核心心智模型

**1. State 是账本，Node 写差异，Reducer 合并**

```
不要让 Node 返回完整 State（会覆盖其他节点的写入）
要让 Node 只返回 delta（只返回这一步改了什么）
Reducer 决定如何合并：messages 追加，其他字段覆盖
```

**2. 条件边的 key 必须和路由函数返回值完全一致**

```python
def route(state): return "needs_tool"           # 返回这个字符串

add_conditional_edges("node", route, {
    "needs_tool": "tool_node",    # key 必须完全一样
    "done": END,
})
```

**3. Checkpointer + thread_id = 多轮对话 + 线程隔离**

```
无 checkpointer → 每次 invoke 都是新对话，无记忆
有 checkpointer → 同一 thread_id 的多次调用共享 State
不同 thread_id → 完全隔离，互不影响
```

### 高频错误速查

| 错误                              | 原因                                   | 解决                                       |
| --------------------------------- | -------------------------------------- | ------------------------------------------ |
| messages 每次只有最新的，历史丢失 | 没加 `Annotated[list, operator.add]`   | 给 messages 字段加 add reducer             |
| `KeyError` in conditional_edges   | 路由函数返回值和 mapping key 不匹配    | 检查字符串完全一致                         |
| 图陷入无限循环                    | 没有出口条件，路由总返回"有工具需要调" | 加 round_count 限制或必须有指向 END 的分支 |
| 多轮对话不记住历史                | compile() 时没传 checkpointer          | 加 `compile(checkpointer=MemorySaver())`   |
| `InvalidUpdateError`              | Node 返回了完整 State                  | 改为只返回 delta                           |

---

## 12. graph.stream() vs model.stream()

这两个 `.stream()` 名字相同，行为完全不同，是新手最常混淆的点之一。

| 维度     | `graph.stream()`                                        | `model.stream()`                                |
| -------- | ------------------------------------------------------- | ----------------------------------------------- |
| 流的单位 | **State 快照**（每执行完一个 Node，发送一次当前 State） | **token**（每生成一个 token，发送一次文本片段） |
| 典型用途 | 实时观察 Agent 走了哪些节点                             | 实时在界面打字效果                              |
| 输出类型 | `dict`（一次完整 State）                                | `str`（一次一个 token）                         |
| 示例     | `for state in graph.stream(...):`                       | `for token in model.stream(...):`               |

**graph.stream() 示例：**

```python
# stream_mode="values" → 每个 Node 执行完后返回完整 State
for state_snapshot in graph.stream(
    {"messages": ["帮我算 12*8"], "route": ""},
    stream_mode="values",
):
    print(f"消息数：{len(state_snapshot['messages'])}")

# 输出（每个节点执行完才发一条）：
# 消息数：1   ← router 节点执行完后
# 消息数：2   ← tool_node 执行完后（追加了工具结果）
```

**model.stream() 示例：**

```python
# 每生成一个 token 就发一次
for chunk in model.stream([HumanMessage("帮我算 12*8")]):
    print(chunk.content, end="", flush=True)   # 实时打字效果
```

**实际上两者可以组合：** 在 `graph.stream()` 的每个 State 快照里，如果最新消息是 AIMessage，可以从中取 content；如果需要 token 级别的流，需要用 LangGraph 的 `stream_mode="messages"` 模式（返回 LangChain message 对象的流）。

---

## 13. MemorySaver vs 生产持久化

| 维度          | `MemorySaver`              | `SqliteSaver`                             | `PostgresSaver`                             |
| ------------- | -------------------------- | ----------------------------------------- | ------------------------------------------- |
| 存储位置      | 内存                       | 本地 SQLite 文件                          | PostgreSQL 数据库                           |
| 进程结束后    | **数据丢失**               | 数据保留                                  | 数据保留                                    |
| 多进程/多实例 | 不支持（每个进程独立内存） | 不支持（文件锁，单进程）                  | 支持（多实例共享同一 DB）                   |
| 典型场景      | 本地开发、教学演示         | 单机应用、本地测试                        | 生产 API 服务                               |
| 安装          | 内置 `langgraph`           | `pip install langgraph-checkpoint-sqlite` | `pip install langgraph-checkpoint-postgres` |

**迁移示例：**

```python
# 开发时用 MemorySaver
from langgraph.checkpoint.memory import MemorySaver
graph = builder.compile(checkpointer=MemorySaver())

# 生产时换 PostgresSaver，其他代码不变
from langgraph.checkpoint.postgres import PostgresSaver
with PostgresSaver.from_conn_string(os.environ["DATABASE_URL"]) as saver:
    saver.setup()   # 初次使用建表
    graph = builder.compile(checkpointer=saver)
```

**关键原则：** Checkpointer 是可替换的插件，切换 checkpointer 不影响图本身的任何逻辑。

---

## 14. create_react_agent = 预构建的 StateGraph

`create_react_agent` 是 LangGraph 提供的一个快速构建 ReAct Agent 的函数，它的内部就是一个 StateGraph。理解这一点能帮你在需要自定义时知道去哪改。

**内部等价结构：**

```python
from langgraph.prebuilt import create_react_agent

# 一行代码
agent = create_react_agent(llm, tools, checkpointer=MemorySaver())

# 等价于手写以下代码：
from typing import Annotated
import operator
from typing_extensions import TypedDict
from langchain_core.messages import BaseMessage
from langgraph.graph import StateGraph, END
from langgraph.prebuilt import ToolNode, tools_condition

class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage], operator.add]

def agent_node(state: AgentState) -> dict:
    return {"messages": [llm.bind_tools(tools).invoke(state["messages"])]}

builder = StateGraph(AgentState)
builder.add_node("agent", agent_node)
builder.add_node("tools", ToolNode(tools))
builder.set_entry_point("agent")
builder.add_conditional_edges("agent", tools_condition)   # 有 tool_call → tools，否则 END
builder.add_edge("tools", "agent")

agent = builder.compile(checkpointer=MemorySaver())
```

**什么时候用 `create_react_agent`，什么时候手写？**

| 场景                                   | 推荐                         |
| -------------------------------------- | ---------------------------- |
| 标准 ReAct 循环（足够了）              | `create_react_agent`         |
| 工具失败后走备用分支                   | 手写（加 error_node）        |
| 需要在 agent 和 tools 之间加审核节点   | 手写（加 human_review_node） |
| 需要并行执行多个工具                   | 手写（多个 tool 分支）       |
| 需要自定义 State 字段（如 confidence） | 手写（自定义 TypedDict）     |

---

## 15. ToolNode ≠ 工具函数本身

新手常把 `ToolNode` 和工具函数 (如 `@tool def calculator(...)`) 混淆。

**关系图：**

```
@tool def calculator(expression: str) -> str:
    ...

ToolNode([calculator])   # 包装器，负责：
                          # 1. 从 AIMessage.tool_calls 里提取工具调用信息
                          # 2. 找到对应的工具函数并执行
                          # 3. 把执行结果包装成 ToolMessage 追加到 messages
```

**示例：**

```python
from langchain_core.tools import tool
from langgraph.prebuilt import ToolNode

@tool
def calculator(expression: str) -> str:
    """计算数学表达式"""
    return str(eval(expression))   # 生产环境不要用 eval！

@tool
def get_datetime() -> str:
    """获取当前时间"""
    from datetime import datetime
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

# ToolNode 把多个工具打包成一个图节点
tool_node = ToolNode([calculator, get_datetime])

# 等价于：
# def tool_node(state):
#     last_message = state["messages"][-1]  # AIMessage with tool_calls
#     results = []
#     for tc in last_message.tool_calls:
#         tool_fn = {t.name: t for t in [calculator, get_datetime]}[tc["name"]]
#         result = tool_fn.invoke(tc["args"])
#         results.append(ToolMessage(content=str(result), tool_call_id=tc["id"]))
#     return {"messages": results}  # delta，Reducer 会追加
```

**一个图里通常只有一个 `ToolNode`**，但它可以包含任意多个 `@tool` 函数。

---

> **关联单元**：  
> [Phase 2 / Unit 11 — LangGraph 教程](../phase2/unit11-langgraph.md)  
> **相关知识文档**：[LangChain Core](langchain-core.md) | [Function Calling](function-calling.md)
