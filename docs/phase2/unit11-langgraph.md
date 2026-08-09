# Unit 11 — LangGraph 状态工作流与工具编排

> **阶段**：Phase 2 / Unit 11  
> **项目目录**：`projects/phase2-agent-core/unit11-langgraph/`  
> **核心技术**：State / Node / Edge / Router / Reducer / thread summary  
> **前置**：Unit 10（LangChain LCEL）完成
> **主动实验**：[先用纯函数掌握状态、路由和不可变追加](../../labs/unit11-langgraph/README.md)

---

## 目录

1. 这节课要做什么
2. 先建立整体认知
3. 数据是怎么流动的
4. Windows 环境准备
5. Linux 生产环境下的对应认知
6. 项目文件说明
7. 先跑最小结果
8. 安装与运行
9. 核心代码讲解
10. 关键数据 / 配置 / 输入输出讲解
11. 关键概念速览
12. 为什么这么设计
13. 本地学习写法 vs Linux 生产写法
14. 一个最小可运行完整示例
15. 新手检查清单
16. 常见问题与排错指南
17. 学完后的下一步学习路径
18. 真实框架最小实验

---

## 1. 这节课要做什么

Unit 10 教你用 `|` 管道串联三个组件（Prompt → Model → Parser），解决了"线性链路怎么标准化"的问题。

Unit 11 要解决的是另一类问题：**当链路不再是一条直线时，怎么办？**

真实 Agent 经常需要：

- **条件分支**：这个问题要调工具，那个问题直接回答——两条路
- **循环**：调完工具，结果回填给模型，模型再判断要不要再调一次——转圈
- **状态管理**：多轮对话里，之前聊过什么要"记在账本上"，下一步用
- **线程隔离**：A 用户和 B 用户的历史不能混

这些靠 `while True + if/else` 手写可以做到，但一旦逻辑复杂，代码会变成噩梦——**LangGraph 就是为了把这种"有状态的、有分支的流程"变成可维护的有向图**。

这节课做两件事：

1. **`state_graph_lab.py`** — 用纯 Python 模拟状态图的核心机制：路由判断 + 状态合并（reducer）
2. **`tool_workflow_agent.py`** — 演示工具编排的两个关键动作：工具选择（本质是路由）+ 线程摘要（防止历史无限堆积）

**重要提醒：这两个脚本没有 `import langgraph`。**

和 Unit 10 一样，故意为之——先理解状态机制和路由逻辑，不让框架安装问题干扰。本单元现在额外提供 `langgraph_runtime_demo.py` 作为真实框架最小实验；Unit 14 再把图编排和检索系统组合成综合项目。

---

## 2. 先建立整体认知

### LangGraph 是什么

**一句大白话**：LangGraph 是把"有状态的多步骤 AI 工作流"变成有向图的框架。它解决了 LCEL 管道做不到的事：**有分支、有循环、有状态、有线程隔离**。

**生活类比**：你去银行办理业务：

- 取号 → 等待 → 柜台办理（这是线性的，LCEL 管道能做）
- 但如果柜台说"你材料不够，去补一份再来"→ 回到上一步重新提交，这就是**循环**
- 柜台还需要看你的历史办理记录，而不只看今天来的材料，这就是**状态**
- 你和旁边那个人的记录不能搞混，这就是**线程隔离**

LangGraph 把这些全建模成一张图：

### LangGraph 的四个核心概念

```
State（账本）   ——  当前系统里所有重要信息的快照
Node（处理站）  ——  读取账本、做一步处理、返回账本的变化量（delta）
Edge（方向）   ——  固定写死"下一步去哪"
Router（岔路口）——  根据账本内容动态决定"下一步去哪"
```

**最重要的认知（新手最容易误解）：**

> Node 返回的不是**完整的新 State**，而是**这一步新增或修改了什么**（delta）。
> Graph 负责把 delta 合并进旧 State，这个合并动作叫 **Reducer**。

类比：

- State = 共同编辑的 Google Doc
- Node = 某人做的一次修改（只返回 diff，不是整份文档）
- Reducer = Google Doc 合并这次修改的逻辑

### LCEL vs LangGraph 一张图搞懂

```
LCEL（Unit 10）：线性管道，一条路走到底
    Input → A → B → C → Output

LangGraph（Unit 11）：有向图，有分支/循环/状态

         ┌─────────────────────────────┐
    Input │                             │  Output
         ▼                             │
      Router ──── "直接回答" ───► answer_node ──► end
         │
         └─── "需要工具" ──► tool_node ──► agent_node ──► end
                                 │
                        (tool 失败) └──► error_node ──► end
```

---

## 3. 数据是怎么流动的

### 状态合并（Reducer）完整流程

```
初始 State = {
    "messages": ["用户：帮我计算 12*8"],
    "route": "tool",
    "tool_name": None,
}

                │
                ▼ router 判断 -> "tool"
       执行 tool_node
                │
                │ 返回 delta（只返回变化量）：
                │  {
                │    "messages": ["工具 calculator 返回：96"],  ← 追加
                │    "tool_name": "calculator",                 ← 设置
                │  }
                │
                ▼ Reducer 合并 state + delta
新 State = {
    "messages": ["用户：帮我计算 12*8", "工具 calculator 返回：96"],  ← 追加了
    "route": "tool",                 ← 保持不变
    "tool_name": "calculator",       ← 被更新
}
```

**注意 messages 字段的处理方式**：不是覆盖，而是**追加**（`append`）。这就是 Reducer 的核心价值——不同字段可以有不同的合并策略：

- `messages` → 追加（add reducer）
- `tool_name` → 覆盖（最后一次赋值生效）
- `route` → 覆盖

### 工具编排数据流

```
thread_cases.json 中的一条记录：
{
  "question": "现在几点了",
  "messages": [
    {"role": "user",      "content": "我最近在学 LangGraph"},
    {"role": "assistant", "content": "你已经看到 StateGraph 和 ToolNode 了"}
  ]
}
        │
        ▼ select_tool("现在几点了")
        │  → "get_datetime"
        │
        ▼ summarize_thread(messages, keep_last=1)
        │  → {
        │      "recent_messages": [最后1条消息],
        │      "mentioned_topics": ["LangGraph"]   ← 从历史里提取的主题
        │    }
        │
        ▼ 展示：工具选择结果 + 线程摘要
```

**为什么要线程摘要？**

如果每次都把全部历史消息塞进 LLM 的 context，随着对话变长，token 消耗会爆炸。线程摘要是一种取舍：**保留最近几条消息 + 提取关键主题**，让 LLM 既知道当前上下文，又不超出 context 限制。

---

## 4. Windows 环境准备

```powershell
# 进入项目根目录
cd C:\path\to\agent-foundry

# 激活虚拟环境
.\.venv-course\Scripts\Activate.ps1

# 安装 LangGraph（如果还没装）
python -m pip install -c requirements/course-constraints.txt -r requirements/phase2.txt

# 或者全量安装
python -m pip install -c requirements/course-constraints.txt -r requirements.txt

# 验证安装
python -c "import langgraph; print(langgraph.__version__)"
python -c "from langgraph.graph import StateGraph; print('OK')"
```

本节两个脚本完全离线运行，不需要 API Key 和网络。

---

## 5. Linux 生产认知

```bash
source .venv-course/bin/activate
python -m pip install -c requirements/course-constraints.txt -r requirements.txt
python -c "import langgraph; print(langgraph.__version__)"
```

**生产环境的关键差异：**

| 维度       | 本节教学写法                   | 生产实践                                             |
| ---------- | ------------------------------ | ---------------------------------------------------- |
| State 定义 | 手写 Python dict               | `TypedDict` + `Annotated` 字段校验                   |
| Reducer    | 手写 `reduce_state()` 函数     | `operator.add` 或自定义 reducer 注解                 |
| 路由       | 手写 `classify_route()` 函数   | `add_conditional_edges(router_function)`             |
| 线程持久化 | 无（内存状态，进程结束即丢失） | `SqliteSaver` / `PostgresSaver` checkpointer         |
| thread_id  | 无                             | `config={"configurable": {"thread_id": "user_123"}}` |
| 线程摘要   | 手写 `summarize_thread()`      | `langgraph.prebuilt` 内置摘要链或自定义 trimmer      |

> **生产里最关键的差距**：本节没有 checkpointer，意味着 State 在内存里，进程结束就消失。
> 生产中必须加 `SqliteSaver` / `PostgresSaver`，状态才能跨进程、跨请求持久化。

---

## 6. 项目文件说明

### 三轨架构

| 轨道           | 文件                        | 需要 LangGraph | 需要 API Key | 核心技能                         |
| -------------- | --------------------------- | :------------: | :----------: | -------------------------------- |
| 概念轨（离线） | `state_graph_lab.py`        |       ✗        |      ✗       | State/Reducer/Router 机制        |
| 概念轨（离线） | `tool_workflow_agent.py`    |       ✗        |      ✗       | 工具路由 + 线程摘要              |
| 框架轨（离线） | `langgraph_runtime_demo.py` |       ✓        |      ✗       | 真实 StateGraph/START/END        |
| 实战轨（在线） | `react_agent_real.py`       |       ✓        |      ✓       | create_react_agent + MemorySaver |

### 文件清单

```
unit11-langgraph/
├── unit11_shared.py           ← 纯逻辑层（所有可测函数集中在此）★ 新增
│                                - classify_route / simulate_graph_path / build_route_explanation
│                                - select_tool / build_tool_selection_trace
│                                - append_messages / reduce_state / build_reducer_trace
│                                - extract_topics / summarize_thread / build_thread_summary_preview
│                                - build_runtime_result / render_runtime_result
│                                - VALID_ROUTES / VALID_TOOL_NAMES / TOPIC_KEYWORDS（常量）
│
├── state_graph_lab.py         ← 概念轨：状态图机制演示（无 LangGraph 导入，设计如此）
│                                  Demo 1: 路由判断 + 执行路径  Demo 2: reducer trace
│                                  Demo 3: state snapshot（模拟 graph.stream() 节点快照）
│
├── tool_workflow_agent.py     ← 概念轨：工具编排演示
│                                  Demo 1: 工具路由   Demo 2: 线程摘要  Demo 3: 主题提取
│
├── langgraph_runtime_demo.py  ← 框架轨：使用真实 StateGraph + START/END（离线可运行）
├── react_agent_real.py        ← 实战轨：4 个真实 create_react_agent 演示（需要 API Key）
└── data/
    ├── graph_cases.json       ← 8 条路由案例（含 expected_path / teaching_note）
    ├── thread_cases.json      ← 5 条线程案例（含 expected_topics / keep_last）
    ├── reducer_cases.json     ← 5 条 reducer 测试案例（含 initial_state / delta / expected_messages_count）
    └── runtime_cases.json     ← 5 条 runtime 演示案例（含 expected_route / expected_tool）
```

### 学习路线建议

| 阶段  | 运行哪个文件                | 目标                                                         |
| ----- | --------------------------- | ------------------------------------------------------------ |
| 第1步 | `state_graph_lab.py`        | 理解 State / Node / Edge / Reducer 概念（3 个 Demo）         |
| 第2步 | `tool_workflow_agent.py`    | 理解工具路由和 context 管理（3 个 Demo）                     |
| 第3步 | `langgraph_runtime_demo.py` | 看真实 LangGraph StateGraph 跑起来（无 API Key）             |
| 第4步 | `react_agent_real.py`       | 用 `create_react_agent` + `MemorySaver` 实战（需要 API Key） |

### 数据文件字段说明

`graph_cases.json` 每条记录：

- `question` — 用户输入
- `expected_route` — 预期路由（`tool` / `direct` / `clarify`）
- `expected_path` — 预期执行路径列表（如 `["router", "tool_node", "agent_node", "end"]`）
- `teaching_note` — 讲解要点（可选）

`thread_cases.json` 每条记录：

- `question` — 当前用户输入
- `expected_tool` — 预期选择的工具名
- `messages` — 历史对话（`summarize_thread` 的输入）
- `expected_topics` — 预期提取的主题列表
- `keep_last` — 保留最近几条消息（可选）

`reducer_cases.json` 每条记录：

- `case_id` — 案例 ID
- `initial_state` — 初始 state dict
- `delta` — Node 返回的 delta dict
- `expected_messages_count` — 合并后 messages 应有的条数

`runtime_cases.json` 每条记录：

- `case_id` — 案例 ID
- `question` — 用户输入
- `expected_route` — 预期路由
- `expected_tool` — 预期工具（可选）

---

## 7. 先跑最小结果

**先跑，再理解代码。**

```powershell
cd C:\path\to\agent-foundry
.\.venv-course\Scripts\Activate.ps1

python projects/phase2-agent-core/unit11-langgraph/state_graph_lab.py
```

**预期输出：**

```
Unit 11 / 状态图路径模拟
====================================================

【路由判断演示】
  ✓ 问题：'帮我计算 12 * 8'
     预期路由：tool  实际路由：tool
     执行路径：router -> tool_node -> agent_node -> end
  ✓ 问题：'LangGraph 为什么比 while True 更适合复杂工作流'
     预期路由：direct  实际路由：direct
     执行路径：router -> answer_node -> end
  ✓ 问题：'（空问题）'
     预期路由：clarify  实际路由：clarify
     执行路径：router -> clarify_node -> end

【状态合并演示 (reduce_state)】
  合并前 messages 数量：1
  合并后 messages 数量：2
  合并后 tool_name：calculator
  合并后 messages 内容：['用户：帮我计算 12*8', '工具 calculator 返回：96']
```

```powershell
python projects/phase2-agent-core/unit11-langgraph/tool_workflow_agent.py
```

**预期输出：**

```
Unit 11 / 工具编排示例
====================================================
✓ 问题：'现在几点了'
   预期工具：get_datetime  实际工具：get_datetime
   线程摘要：最近消息=[{'role': 'assistant', 'content': '你已经看到 StateGraph 和 ToolNode 了'}]
   提到的主题：['LangGraph']

✓ 问题：'请帮我算一下 24 / 3'
   预期工具：calculator  实际工具：calculator
   线程摘要：最近消息=[{'role': 'assistant', ...}]
   提到的主题：['RAG']
```

全部 `✓` 表示路由和工具选择与预期一致，说明环境正常。

---

## 8. 安装与运行

```powershell
cd C:\path\to\agent-foundry
.\.venv-course\Scripts\Activate.ps1

# 安装（全量）
python -m pip install -c requirements/course-constraints.txt -r requirements.txt

# 运行两个教学脚本
python projects/phase2-agent-core/unit11-langgraph/state_graph_lab.py
python projects/phase2-agent-core/unit11-langgraph/tool_workflow_agent.py
```

---

## 9. 核心代码讲解

### 9.1 state_graph_lab.py

**整体结构：**

```
load_graph_cases()         读取 3 条路由案例
classify_route(question)   判断走哪条路（tool / direct / clarify）
append_messages(...)       messages 字段的追加合并策略
reduce_state(state, delta) 通用状态合并（先处理 messages，再处理其他字段）
simulate_graph_path(...)   根据路由结果返回执行路径列表
run_demo()                 演示路由 + 状态合并
```

**`classify_route()` — 路由函数，LangGraph 里叫"条件边函数"**

```python
def classify_route(question: str) -> str:
    q = question.strip().lower()
    if not q:
        return "clarify"     # 空问题 → 要求澄清
    if any(keyword in q for keyword in ["天气", "计算", "时间", "tool", "查"]):
        return "tool"        # 需要工具 → 走工具链路
    if len(q) < 4:
        return "clarify"     # 问题太短 → 要求澄清
    return "direct"          # 否则直接回答
```

这个函数在真实 LangGraph 里是传给 `add_conditional_edges()` 的函数：

```python
# 真实 LangGraph 等价代码
graph.add_conditional_edges(
    "router",                    # 从哪个节点出发
    classify_route,              # 路由函数（接收 state，返回字符串）
    {                           # 字符串 → 目标节点的映射
        "tool": "tool_node",
        "direct": "answer_node",
        "clarify": "clarify_node",
    }
)
```

**`reduce_state()` — 最重要的函数，必须理解**

```python
def reduce_state(state: dict, delta: dict) -> dict:
    reduced = dict(state)             # 先把旧 state 复制一份

    if "messages" in delta:
        reduced["messages"] = append_messages(   # messages 字段：追加
            list(state.get("messages", [])),
            list(delta["messages"]),
        )

    for key, value in delta.items():
        if key == "messages":
            continue                  # messages 已经单独处理了
        reduced[key] = value          # 其他字段：直接覆盖

    return reduced
```

**为什么 messages 要追加，不能覆盖？**

想象你和 AI 的对话：

- 第1轮：你说"帮我算计"，AI 说"结果是96"
- 第2轮：你说"谢谢"

如果 messages 字段直接覆盖，第2轮 Node 写入 `["用户：谢谢"]`，之前的对话全没了。追加才是正确行为——messages 是一个**只增不减的历史记录**（除非主动裁剪）。

在真实 LangGraph 中，用 `TypedDict` + `Annotated` 声明：

```python
from typing import Annotated
from typing_extensions import TypedDict
import operator

class AgentState(TypedDict):
    messages: Annotated[list, operator.add]   # ← 用 add reducer，追加而非覆盖
    route: str                                # ← 覆盖
    tool_name: str | None                     # ← 覆盖
```

这就是 `reduce_state()` 里手写逻辑的框架等价物。

### 9.2 tool_workflow_agent.py

**整体结构：**

```
load_thread_cases()              读取 2 条线程案例
select_tool(question)            工具选择（关键词匹配路由）
summarize_thread(messages, k)    线程摘要（保留最近 k 条 + 提取主题）
run_demo()                       演示工具选择 + 摘要
```

**`select_tool()` — 工具选择就是路由**

```python
def select_tool(question: str) -> str:
    q = question.lower()
    if any(keyword in q for keyword in ["天气", "weather"]):
        return "get_weather"
    if any(keyword in q for keyword in ["时间", "日期", "几点", "time", "date"]):
        return "get_datetime"
    if any(keyword in q for keyword in ["计算", "+", "-", "*", "/"]):
        return "calculator"
    return "no_tool"
```

本质：**工具选择 = 路由判断**，只是输出的是工具名而不是节点名。在真实 LangGraph 里，LLM 的 `tool_calls` 就充当这个路由函数——LLM 自己决定用哪个工具，比关键词匹配准确得多。

**`summarize_thread()` — 防止 context 无限膨胀**

```python
def summarize_thread(messages: list[dict], keep_last: int = 2,
                     topic_keywords: dict | None = None) -> dict:
    kept = messages[-keep_last:]                    # 只保留最近 k 条
    topics = extract_topics(messages, topic_keywords)  # 遍历全部历史提取主题
    return {
        "recent_messages": kept,
        "mentioned_topics": topics,
        "total_messages": len(messages),
        "kept_messages": len(kept),
    }
```

`extract_topics()` 里使用 `TOPIC_KEYWORDS` 字典（默认覆盖 LangGraph、RAG、VectorDB、LangChain、Memory、Agent、Reducer、State 等 8 个主题），调用方可以传入自定义 `topic_keywords` 覆盖默认行为。返回值额外提供 `total_messages` / `kept_messages` 便于在测试里做精确断言。

**两步缺一不可：**

1. `tail = messages[-keep_last:]` — 截取最近 2 条，避免历史越来越长导致 context 超限
2. `mentioned_topics` 提取 — 虽然历史被截断，但"我们聊过 LangGraph 和 RAG"这个事实被保留下来

这正是大型对话系统里"**滑动窗口 + 关键信息压缩**"策略的最小教学版本。

---

## 10. 关键数据 / 配置讲解

### 10.1 `data/graph_cases.json`

```json
[
  { "question": "帮我计算 12 * 8", "expected_route": "tool" },
  {
    "question": "LangGraph 为什么比 while True 更合适",
    "expected_route": "direct"
  },
  { "question": "", "expected_route": "clarify" }
]
```

三个案例覆盖路由函数的三条分支，每条分支都标注了 `expected_route` 方便做"预期 vs 实际"的验证。

### 10.2 `data/thread_cases.json`

```json
[
  {
    "question": "现在几点了",
    "expected_tool": "get_datetime",
    "messages": [
      {"role": "user",      "content": "我最近在学 LangGraph"},
      {"role": "assistant", "content": "你已经看到 StateGraph 和 ToolNode 了"}
    ]
  },
  ...
]
```

`messages` 字段是 `summarize_thread` 的演示输入——历史里提到了 "LangGraph"，所以摘要里会出现 `mentioned_topics: ["LangGraph"]`。

### 10.3 环境变量

本节两个脚本完全离线运行，**不需要**任何环境变量或 API Key。

---

## 11. 关键概念速览

| 概念                | 一句话                        | 对应 Phase 1 手写版                    |
| ------------------- | ----------------------------- | -------------------------------------- |
| **State**           | 系统当前账本，所有节点共享    | 你手写 `chat_history` / `context` dict |
| **Node**            | 读 State、做处理、返回 delta  | 你手写的每个处理函数                   |
| **Edge**            | 固定的"下一步"                | `func_a(); func_b()` 顺序调用          |
| **Router / 条件边** | 动态决定"下一步"              | `if/elif/else` 决定调哪个函数          |
| **Reducer**         | 把 Node 的 delta 合并进 State | 你手写的 messages 追加逻辑             |
| **thread_id**       | 标识一个独立的对话线程        | 你手写的 `session_id` / `user_id`      |
| **Checkpointer**    | State 的持久化存储            | `json.dump(state)` 保存到文件          |
| **线程摘要**        | 历史截断 + 关键信息压缩       | 你手写的"只保留最近N条"逻辑            |

---

## 12. 为什么这么设计

**Q: 为什么 Node 只返回 delta 而不是完整 State？**

A: 因为多个 Node 可能并行执行（LangGraph 支持并行节点），如果每个 Node 都返回完整 State 然后覆盖，并行节点之间就会互相覆盖对方的修改。返回 delta 后由 Reducer 统一合并，才能正确处理并发写入。

**Q: 为什么 messages 用追加（add）而不是覆盖？**

A: 消息历史是时序数据，必须保持有序。如果 Node B 覆盖了 Node A 写入的消息，对话历史就不完整了。追加策略保证每个 Node 的输出都被记录，LLM 下次调用时能看到完整的对话上下文。

**Q: 为什么这两个脚本没有 `import langgraph`？**

A: Phase 2 教学策略：先理解机制，再学框架 API。Unit 11 的核心不是"怎么调 StateGraph.add_node()"，而是理解"State、Node、Reducer、Router 各自是什么、为什么存在"。这些概念搞清楚之后，真实 LangGraph 的 API 一眼就能看懂。

**Q: `classify_route()` 只用关键词匹配，真实场景用什么？**

A: 生产里通常用 LLM 本身来做路由（让模型判断用哪个工具），或者用专门的分类模型。关键词匹配可靠性低（"计算"这词可能在很多不需要计算的句子里出现），但胜在可解释和无推理延迟，适合教学演示。

---

## 13. 本地学习写法 vs Linux 生产写法

| 场景       | 本节教学（纯 Python 模拟）  | 真实 LangGraph 代码                                   |
| ---------- | --------------------------- | ----------------------------------------------------- |
| State 定义 | 普通 dict                   | `TypedDict` + `Annotated[list, operator.add]`         |
| Node       | 普通函数，返回 delta dict   | 接收 `state: AgentState`，返回 `dict`                 |
| Router     | `classify_route(question)`  | `add_conditional_edges(node, route_fn, mapping)`      |
| Reducer    | 手写 `reduce_state()`       | 字段类型注解自动应用                                  |
| 执行       | 手写`simulate_graph_path()` | `graph.compile().invoke(state)`                       |
| 持久化     | 无                          | `MemorySaver()` / `SqliteSaver()` / `PostgresSaver()` |

---

## 14. 最小可运行完整示例

这是真实 LangGraph 代码，展示 Unit 11 所有概念的实际用法：

```python
# test_real_graph.py（放在 unit11-langgraph/ 目录下运行）
from __future__ import annotations

import operator
from typing import Annotated
from typing_extensions import TypedDict

from langgraph.graph import StateGraph, END

# 1. State 定义：TypedDict + Annotated reducer
class AgentState(TypedDict):
    messages: Annotated[list[str], operator.add]  # 追加 reducer
    route: str
    tool_name: str

# 2. Nodes：每个函数接收 state，返回 delta
def router_node(state: AgentState) -> dict:
    question = state["messages"][-1] if state["messages"] else ""
    route = "tool" if any(k in question for k in ["计算", "天气", "时间"]) else "direct"
    return {"route": route}   # delta：只改 route 字段

def tool_node(state: AgentState) -> dict:
    return {
        "messages": [f"[tool_node] 调用工具处理：{state['messages'][-1]}"],  # 追加
        "tool_name": "calculator",
    }

def answer_node(state: AgentState) -> dict:
    return {"messages": [f"[answer_node] 直接回答：{state['messages'][-1]}"]}

# 3. Router 函数（返回字符串 → 对应 edge 映射里的 key）
def route_decision(state: AgentState) -> str:
    return state["route"]   # "tool" 或 "direct"

# 4. 构建图
builder = StateGraph(AgentState)

builder.add_node("router", router_node)
builder.add_node("tool_node", tool_node)
builder.add_node("answer_node", answer_node)

builder.set_entry_point("router")

# 条件边：根据 route_decision 结果决定走哪条
builder.add_conditional_edges("router", route_decision, {
    "tool":   "tool_node",
    "direct": "answer_node",
})

builder.add_edge("tool_node",   END)
builder.add_edge("answer_node", END)

graph = builder.compile()

# 5. 调用
for question in ["帮我计算 12*8", "LangGraph 是什么"]:
    initial_state: AgentState = {"messages": [question], "route": "", "tool_name": ""}
    result = graph.invoke(initial_state)
    print(f"问题：{question}")
    print(f"消息历史：{result['messages']}")
    print(f"使用工具：{result.get('tool_name', '无')}\n")
```

```powershell
cd projects\phase2-agent-core\unit11-langgraph
python test_real_graph.py
```

**预期输出：**

```
问题：帮我计算 12*8
消息历史：['帮我计算 12*8', '[tool_node] 调用工具处理：帮我计算 12*8']
使用工具：calculator

问题：LangGraph 是什么
消息历史：['LangGraph 是什么', '[answer_node] 直接回答：LangGraph 是什么']
使用工具：无
```

---

## 15. 新手检查清单

完成本节后，确认：

- [ ] `state_graph_lab.py` 运行后看到路由判断全部 `✓` 且 `reduce_state` 演示消息从1条变2条
- [ ] `tool_workflow_agent.py` 运行后看到工具选择全部 `✓` 且线程摘要中正确提取了主题
- [ ] 能解释 State / Node / Edge / Router 各是什么
- [ ] 知道 Node 返回 delta 不是完整 State，理解为什么
- [ ] 知道 messages 用追加 reducer 而不是覆盖，理解为什么
- [ ] 知道 `summarize_thread` 的两步策略（截断 + 主题提取），知道为什么要这样做
- [ ] 知道这两个脚本没有 `import langgraph` 是有意为之
- [ ] 看懂第 14 节的真实 LangGraph 代码，能对应到本节的概念

---

## 16. 常见问题与排错

### 问题1：运行报 `ModuleNotFoundError: No module named 'shared'`

```powershell
# 必须从项目根目录运行
cd C:\path\to\agent-foundry
python projects/phase2-agent-core/unit11-langgraph/state_graph_lab.py
```

### 问题2：`pip install langgraph` 报版本冲突

LangGraph 依赖特定版本的 `langchain-core`：

```powershell
python -m pip install -c requirements/course-constraints.txt -r requirements/phase2.txt
# 或者让 pip 自动解析
python -m pip install -c requirements/course-constraints.txt -r requirements.txt
```

### 问题3：真实 LangGraph 代码里 `operator.add` 不起作用，messages 被覆盖了

检查 State 定义里是否正确用了 `Annotated`：

```python
# 错误：没有 Annotated，messages 字段默认是覆盖
class State(TypedDict):
    messages: list[str]         # 每次赋值都覆盖！

# 正确：加 Annotated + operator.add，启用追加 reducer
from typing import Annotated
import operator

class State(TypedDict):
    messages: Annotated[list[str], operator.add]   # 追加
```

### 问题4：条件边（`add_conditional_edges`）总是走同一条路

检查路由函数的返回值和 mapping 的 key 是否完全一致（大小写、拼写）：

```python
# 路由函数返回 "tool_call"
def route_fn(state): return "tool_call"

# 但 mapping 里写的是 "tool"——不匹配，会报错或走默认
builder.add_conditional_edges("router", route_fn, {"tool": "tool_node"})   # 错！

# 正确：必须完全匹配
builder.add_conditional_edges("router", route_fn, {"tool_call": "tool_node"})
```

### 问题5：`summarize_thread` 里主题提取到的内容不对

主题提取使用 `TOPIC_KEYWORDS` 字典（在 `unit11_shared.py` 里定义），默认识别 LangGraph、RAG、VectorDB、LangChain、Memory、Agent、Reducer、State 共 8 个主题。如果你的对话里有其他关键词，可以传入自定义字典：

```python
summary = summarize_thread(messages, topic_keywords={"MyTopic": "CustomLabel"})
```

生产里应该用 LLM summarizer 或 NLP 工具提取主题，关键词匹配仅用于教学演示。

### 常见报错速查

| 报错                                           | 原因                                | 解决                                 |
| ---------------------------------------------- | ----------------------------------- | ------------------------------------ |
| `ModuleNotFoundError: shared`                  | 不在项目根目录                      | `cd C:\path\to\agent-foundry`          |
| `TypeError: 'NoneType' object is not iterable` | State 里某字段初始值是 None         | 初始化 State 时给 messages 一个 `[]` |
| `KeyError: 'tool'` in conditional_edges        | 路由函数返回值和 mapping key 不匹配 | 检查字符串完全一致                   |
| `ImportError: langgraph.graph`                 | LangGraph 未安装                    | `python -m pip install -c requirements/course-constraints.txt -r requirements/phase2.txt`       |
| `InvalidUpdateError`                           | Node 返回了完整 State 而非 delta    | 只返回"这一步改了什么"的字段         |

---

## 17. 下一步学习路径

Unit 11 学完后，你应该能回答：

- State / Node / Edge / Router 各自是什么，对应 Phase 1 的哪段手写代码？
- 为什么 Node 返回 delta 而不是完整 State？
- messages 为什么要追加而不能覆盖？
- 线程摘要解决的是什么问题（context 超限），怎么用两步策略处理？

**Unit 12（RAG 基础）预览：**

Unit 11 解决的是"流程怎么走"，Unit 12 要解决的是"知识从哪里来"：

```
Unit 11：工作流有了 → 节点之间数据怎么流
Unit 12：检索系统  → 外部文档怎么切块、怎么检索、怎么喂回 LLM
```

把 Unit 11 的 LangGraph 工作流 + Unit 12 的 RAG 检索结合，就是所谓的 **RAG Agent**（Unit 14 毕业项目）：

```
用户问题 → Router 判断 → 检索节点（RAG） → Agent 节点（LLM 整合答案）→ 回答
```

## 18. 真实框架最小实验

### 18.1 `langgraph_runtime_demo.py` — 离线 StateGraph 实验（无需 API Key）

这个脚本直接使用 `langgraph.graph.StateGraph`、`START`、`END` 构建一张真实可运行的状态图，验证你的 LangGraph 包安装是否正确。

```powershell
cd C:\path\to\agent-foundry
python projects/phase2-agent-core/unit11-langgraph/langgraph_runtime_demo.py
```

**预期输出（节选）：**

```
Unit11 LangGraph Runtime Demo
====================================================
[Demo 1] 最小 StateGraph
  节点：agent_node -> tool_node -> agent_node -> __end__
  最终 state：{'messages': [...], 'tool_calls': ['calculator']}

[Demo 2] 条件边路由
  问题：帮我计算 12 * 8  → route: tool
  问题：LangGraph 是什么 → route: direct
```

这个实验不依赖外部模型，但你看到的是真正的 LangGraph 节点、条件边和 `.compile()` 后的 graph app 用法。

---

### 18.2 `react_agent_real.py` — 4 个真实 Agent 演示（需要 API Key）★ 强烈推荐

**这是本节最重要的实战脚本。** 用 LangGraph 的 `create_react_agent` + `MemorySaver` 搭建一个具备工具调用和多轮记忆的真实 Agent，并展示其内部的 StateGraph 结构。

```powershell
cd C:\path\to\agent-foundry
# 确保 .env 里有 DASHSCOPE_API_KEY
python projects/phase2-agent-core/unit11-langgraph/react_agent_real.py
```

**4 个演示内容：**

| Demo   | 演示什么         | 核心用法                                                                |
| ------ | ---------------- | ----------------------------------------------------------------------- |
| Demo 1 | 最小 ReAct Agent | `create_react_agent(llm, tools)` + `.invoke()`                          |
| Demo 2 | 多轮记忆         | `MemorySaver` + `thread_id`，3 轮对话记住上文                           |
| Demo 3 | 流式观察         | `graph.stream(stream_mode="values")` 看每步 state 变化                  |
| Demo 4 | 手搭 StateGraph  | 不用 `create_react_agent`，手写 AgentState + ToolNode + tools_condition |

**预期输出（节选，内容因模型而异）：**

```
====================================================
Unit 11 / 真实 LangGraph ReAct Agent 演示
（需要 DASHSCOPE_API_KEY，模型：qwen-plus）
====================================================

--- Demo 1: 最小 ReAct Agent ---
工具列表：calculator, get_datetime, explain_concept
用户：帮我计算 (2 + 3) * 7 是多少
[API 调用中...]
工具 calculator 被调用：(2 + 3) * 7
计算结果：35
Agent 最终回答：(2 + 3) * 7 的结果是 35。

--- Demo 2: MemorySaver 多轮记忆 ---
第1轮：我叫 Alice，请记住我的名字
  Agent：好的，Alice，我记住了。
第2轮：帮我算 5 + 7
  Agent：5 + 7 = 12。
第3轮：我的名字是什么？
  Agent：你的名字是 Alice。

--- Demo 3: 流式观察 ---
[Step 1] state: {messages: [HumanMessage(...)]}
[Step 2] state: {messages: [..., AIMessage(tool_calls=[...])]}
[Step 3] state: {messages: [..., ToolMessage(...)]}
[Step 4] state: {messages: [..., AIMessage(content='最终回答...')]}

--- Demo 4: 手搭 StateGraph（等价于 create_react_agent 内部实现）---
nodes: ['agent', 'tools']
edges: agent -> (tools | __end__), tools -> agent
```

**Demo 4 解答了最重要的问题：**

> "`create_react_agent` 内部到底做了什么？我能自己写吗？"

Demo 4 手动搭建了完全等价的 StateGraph，你会发现 `create_react_agent` 不过是这几十行代码的封装。理解内部结构后，当你需要在 Agent 里加自定义逻辑（比如"工具调用失败后走备选分支"），就知道在哪里改。
