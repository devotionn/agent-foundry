# 学习进度日志 — My First Agent

> **开始日期**：2026 年 3 月 24 日
> **目标**：从零基础构建 LLM/Agent 完整项目，6 个月内找到 AI 开发相关工作
> **API**：阿里百炼，模型 qwen-plus（或 qwen3.5-plus）
> **本文件用途**：记录每个单元的完成状态、交付物清单、核心技术点、踩坑记录

> ⚠️ **结构说明（重要，必读）**：本仓库当前采用 **9+5 结构**：
>
> - Phase 0：环境预备
> - Phase 1：Unit 1 – Unit 9（原理、工程基础与单 Agent，全部 **不依赖框架**）
> - Phase 2：Unit 10 – Unit 14（LangChain / LangGraph / RAG / 检索工程 / Agentic RAG）
> - Phase 3：Unit 15 – Unit 17（作品集 / 面试准备 / 进阶方向）
>
> 如果你在其他文档或历史讨论里看到过 **"Phase 2 从 Unit 6 开始"** 或 **"Unit 8 是 RAG"** 之类的描述，
> 那是旧版结构，已废弃。请以本文件和 [README.md](../README.md) 为准。

---

## 环境信息

| 项目            | 值                                              |
| --------------- | ----------------------------------------------- |
| Python 虚拟环境 | .venv-course（C:\path\to\agent-foundry/.venv-course）           |
| 运行命令示例    | .venv-course\Scripts\python.exe projects\...\script.py |
| 操作系统        | Windows（PowerShell，GBK 编码，不可用 emoji）   |
| LLM 额外参数    | extra_body={"enable_thinking": False}           |
| .env 位置       | 项目根目录 .env，不提交 Git                     |

---

## 安装包清单

```
langchain>=0.3.0
langchain-openai>=0.2.0
langchain-core>=0.3.0
langchain-community>=0.3.0
langchain-chroma               # 替代废弃的 langchain_community.Chroma
langgraph>=0.2.0
chromadb>=0.5.0
faiss-cpu>=1.7.0
python-dotenv
openai>=1.0.0
fastapi>=0.110.0
uvicorn[standard]
httpx                          # Unit 9 HTTP 接口测试用
rich                           # Unit 5 CLI 界面
```

> 安装命令：python -m pip install -c requirements/course-constraints.txt -r requirements.txt
> 国内镜像：python -m pip install -c requirements/course-constraints.txt -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

---

## 关键基础设施：LocalEmbeddings

Phase 2 全程（Unit 12–14）使用本地词频 Embedding 方案，**不调用任何嵌入 API**。

```python
# projects/phase2-agent-core/shared/local_embeddings.py
import math, re
from collections import Counter
from dataclasses import dataclass

def tokenize(text: str) -> list[str]:
    return re.findall(r"[\w\u4e00-\u9fff]+", text.lower())

@dataclass
class LocalEmbeddings:
    """基于词频的离线相似度计算，用于演示 RAG 管道。"""
    def encode(self, text: str) -> Counter:
        return Counter(tokenize(text))
    def similarity(self, left: str, right: str) -> float:
        ...  # 余弦相似度
```

⚠️ **重要限制**：这是**词频匹配**（TF），不是语义 Embedding。

- 能匹配："RAG 检索增强" vs "检索器原理"（共享汉字词）
- 不能匹配："laptop" vs "notebook"（语义相同但无共享词）
- 真实生产应使用 sentence-transformers 或 OpenAI ext-embedding-ada-002
- Phase 2 用它是为了让整个课程**完全离线可运行**，不消耗 Token

---

---

## Phase 0 — 环境预备

**目标**：补齐 Python 环境、依赖安装、命令行操作、路径与环境变量基础。

| 文件                                      | 内容             |
| ----------------------------------------- | ---------------- |
| docs/phase0/environment-setup.md          | 完整环境搭建教程 |
| projects/phase0-prep/environment_check.py | 一键环境自检脚本 |

**自检命令**：

```powershell
cd C:\path\to\agent-foundry
.\.venv-course\Scripts\Activate.ps1
python projects/phase0-prep/environment_check.py
```

---

---

## Phase 1 — 原理、工程基础与单 Agent

**阶段目标**：不依赖任何框架，从 API 调用到完整 Agent 服务，手写每一层。
**完成标准**：能解释每行代码干了什么、数据怎么流动、出错从哪里查。

---

### Unit 1 — LLM API 基础 ✅

**路径**：projects/phase1-foundations/unit1-llm-api/
**文档**：docs/phase1/unit1-llm-api.md

#### 交付物

| 文件         | 内容                                   |
| ------------ | -------------------------------------- |
| hello_llm.py | API 基础调用、流式输出、多消息格式演示 |
| chatbot.py   | 多轮对话 CLI，保留完整对话历史         |

#### 核心技术点

- OpenAI 兼容 API（openai SDK）
- 消息角色：system / user / assistant
- 流式输出：stream=True + for chunk in response
- 模型参数：temperature、max_tokens

#### 关键代码模式

```python
from openai import OpenAI
client = OpenAI(api_key=os.getenv("DASHSCOPE_API_KEY"),
                base_url=os.getenv("BASE_URL"))
response = client.chat.completions.create(
    model=os.getenv("DEFAULT_MODEL"),
    messages=[{"role": "user", "content": "你好"}],
    stream=True,
    extra_body={"enable_thinking": False}
)
for chunk in response:
    print(chunk.choices[0].delta.content or "", end="", flush=True)
```

#### 踩坑记录

- .env 文件在 Windows 资源管理器里创建会变成 .env.txt，必须用命令行 New-Item -Name ".env"
- stream=True 后不能再用 response.choices[0].message.content，需要循环 chunk.choices[0].delta

---

### Unit 2 — Prompt Engineering ✅

**路径**：projects/phase1-foundations/unit2-prompt-engineering/
**文档**：docs/phase1/unit2-prompt-engineering.md

#### 交付物

| 文件                  | 内容                                                       |
| --------------------- | ---------------------------------------------------------- |
| prompt_techniques.py  | Zero-shot / Few-shot / CoT / 角色扮演 / JSON 输出 5 大技巧 |
| structured_chatbot.py | 结构化 System Prompt 的多轮对话助手                        |

#### 核心技术点

- **Zero-shot**：直接提问，不给示例
- **Few-shot**：在 Prompt 中嵌入 2-3 个示例，引导输出格式
- **Chain-of-Thought (CoT)**：在 Prompt 里加"请一步步思考"，提升推理准确率
- **角色扮演**：System 消息定义 AI 人设和行为规则
- **JSON 强制输出**：Prompt 末尾注明"只输出 JSON，不要输出其他内容"

#### 踩坑记录

- Few-shot 示例和真实问题格式要保持完全一致，格式不同会导致模型"学习"错误模式
- CoT 提示词效果因模型和问题类型而异，不是万能的

---

### Unit 3 — Python 异步编程 ✅

**路径**：projects/phase1-foundations/unit3-async-python/
**文档**：docs/phase1/unit3-async-python.md

#### 交付物

| 文件            | 内容                            |
| --------------- | ------------------------------- |
| async_basics.py | 5 个演示，覆盖 asyncio 核心场景 |

#### 5 个演示

1. **同步 vs 异步速度对比** — 串行 3s vs 并发 1s，体感最直观
2. **asyncio.gather 并发** — 多任务同时运行，结果按顺序返回
3. **异步流式输出** — async for chunk in response，Unit 5 助手的核心
4. **超时控制 + 容错** — asyncio.wait_for + return_exceptions=True
5. **Semaphore 限流** — 并发调用 LLM 时防止触发速率限制

#### 关键模式

```python
import asyncio

# gather：等所有任务完成，按输入顺序返回结果
results = await asyncio.gather(*tasks)

# Semaphore：最多同时 3 个并发 LLM 请求
sem = asyncio.Semaphore(3)
async with sem:
    result = await llm_call()
```

---

### Unit 4 — Function Calling ✅

**路径**：projects/phase1-foundations/unit4-function-calling/
**文档**：docs/phase1/unit4-function-calling.md

#### 交付物

| 文件                       | 内容                                     |
| -------------------------- | ---------------------------------------- |
| function_calling_basics.py | 5 个演示，完整 Function Calling 生命周期 |
| multi_tool_agent.py        | 多工具 Agent 循环（至多 5 轮）           |

#### 5 个演示

1. **基础工具调用** — 完整生命周期：用户提问 → LLM 决策调用哪个工具 → 执行工具 → 结果回传 → 最终回答
2. **LLM 自主选择工具** — 多工具场景，LLM 根据问题判断用哪个
3. **并行工具调用** — 一次响应里 LLM 同时调用多个独立工具
4. **tool_choice 强制/禁止** — tool_choice="required" 强制一定要调工具
5. **工具执行错误处理** — 工具抛出异常后回传错误信息，LLM 优雅回退

#### 并行工具调用的关键认知

```python
# 一次响应可能有多个 tool_calls，每个有自己的 tool_call_id
for tool_call in response.choices[0].message.tool_calls:
    tool_name = tool_call.function.name
    tool_args = json.loads(tool_call.function.arguments)
    result = execute_tool(tool_name, tool_args)
    # 回传时必须用 tool_call_id 对应，不能搞混
    messages.append({
        "role": "tool",
        "tool_call_id": tool_call.id,   # ← 必须匹配
        "content": str(result)
    })
```

#### 踩坑记录

- 并行工具调用时，messages.append 的 tool_call_id 必须和 tool_call.id 完全一致，否则 API 报错

---

### Unit 5 — Phase 1 里程碑：星智 CLI 助手 ✅

**路径**：projects/phase1-foundations/unit5-smart-assistant/
**文档**：docs/phase1/unit5-smart-assistant.md

#### 交付物

| 文件         | 内容                                                   |
| ------------ | ------------------------------------------------------ |
| main.py      | CLI 入口，Rich 渲染彩色界面                            |
| assistant.py | SmartAssistant 核心类（流式 + 工具循环）               |
| tools.py     | 10 个工具：天气/时间/计算/单位换算/搜索/笔记 CRUD/名言 |
| demo.py      | 非交互自动演示，6 个场景覆盖全部工具                   |

#### 架构

```
用户输入
  ↓
SmartAssistant.chat()
  ├── AsyncOpenAI 流式 API 请求
  ├── 流式响应处理：
  │     ├── 文字 delta → 实时打印
  │     └── tool_calls delta → 静默积累
  ├── 若有 tool_calls → _execute_tools()
  │     ├── get_weather / get_datetime / calculator
  │     ├── unit_convert / web_search
  │     └── note_write / note_read / note_list / note_delete
  ├── 工具结果回填 messages → 再次请求 LLM
  └── 最终流式打印回答
```

#### 关键技术（综合 Unit 1–4）

- **流式 + 工具同时处理**：响应里既有文字 delta 也可能有 tool_calls delta，需要分别处理
- **工具循环上限** MAX_TOOL_ROUNDS = 8：防止工具调用死循环
- **异步流式**：async for chunk in await client.chat.completions.create(stream=True)

---

### Unit 6 — 记忆机制与上下文管理 ✅

**路径**：projects/phase1-foundations/unit6-memory-context/
**文档**：docs/phase1/unit6-memory-context.md

#### 交付物

| 文件                | 内容                                            |
| ------------------- | ----------------------------------------------- |
| memory_assistant.py | 手写记忆系统：滑动窗口 + 摘要压缩 + JSON 持久化 |
| demo.py             | 长对话演示，观察摘要触发时机                    |

#### 核心数据结构

```python
@dataclass
class SessionState:
    session_id: str
    summary: str = ""           # 历史对话的压缩摘要
    recent_messages: list = field(default_factory=list)  # 最近 N 条原始消息
    total_turns: int = 0
```

#### 数据流

```
用户输入
  ↓ 读取 SessionState
  ↓ 拼接：system_prompt + summary + recent_messages + 用户输入
  ↓ 调用 LLM 得到回答
  ↓ 写入 recent_messages
  ↓ 若 recent_messages 超过阈值：
      → 调用摘要 LLM 压缩早期历史
      → 摘要写入 summary，recent_messages 只保留最近窗口
  ↓ 整个 SessionState 写入 sessions.json
```

#### 踩坑记录

- sessions.json 存在文件权限问题时静默失败，应在写入前加 try/except 并打印明确错误
- 摘要 LLM 调用失败时需要 fallback（直接截断早期消息），避免整个对话中断

---

### Unit 7 — 结构化输出与状态契约 ✅

**路径**：projects/phase1-foundations/unit7-structured-output/
**文档**：docs/phase1/unit7-structured-output.md

#### 交付物

| 文件                 | 内容                                      |
| -------------------- | ----------------------------------------- |
| structured_output.py | JSON schema、提取、校验、修复重试完整流程 |
| demo.py              | 自然语言 → 结构化 TaskPlan 演示           |

#### 四层防线

```
Prompt（约束模型输出格式）
  ↓ extract_json_object()    # 第一层：清洗 Markdown 代码块，提取 {…}
  ↓ json.loads()             # 第二层：解析 JSON
  ↓ validate_task_plan()     # 第三层：检查字段完整性和枚举值
  ↓ 校验失败 → 把错误回喂模型，提示修复  # 第四层：Repair 重试
```

#### 关键认知

**结构化输出不是只靠 Prompt**。一个健壮的实现需要：

- Prompt 约束输出格式
- Parser 提取和清洗
- Validator 检查字段
- Repair 处理失败情况

Unit 7 的 TaskPlan 就是 LangGraph StateGraph State 的前身——本质上都是"定义系统在当前时刻的信息结构"。

#### 踩坑记录

- LLM 经常在 JSON 外面包 \\\json ... \\\` 代码块，必须先清洗再 json.loads()
- schema 中 enum 约束的字段值必须完全匹配大小写，不能有空格

---

### Unit 8 — 日志、评测与稳定性 ✅

**路径**：projects/phase1-foundations/unit8-observability-evals/
**文档**：docs/phase1/unit8-observability-evals.md

#### 交付物

| 文件                 | 内容                                    |
| -------------------- | --------------------------------------- |
| race_logger.py       | 最小 JSONL trace 记录器（每条请求一行） |
| eval_runner.py       | 请求重试 + 规则检查 + 报告输出          |
| data/eval_cases.json | 评测集（3 条 case）                     |

#### 数据流

```
eval_cases.json
  ↓ 逐条发起请求
  ↓ ask_with_retry()（失败自动重试，最多 3 次）
  ↓ 成功 → 记录 trace（request_ok）
    失败 → 记录 trace（request_error）
  ↓ judge_answer()：检查 must_include / must_not_include / max_chars
  ↓ 记录 eval_case trace
  ↓ 生成 reports/report_时间戳.json
```

#### 工程思维转折点

|             | demo 思维      | 工程思维                       |
| ----------- | -------------- | ------------------------------ |
| 判断标准    | 能跑一次就行   | 能观察、能复现、能比较、能回归 |
| 改了 Prompt | 凭感觉觉得更好 | 跑 eval，数字说话              |
| 出了问题    | 不知道从哪查   | 查 trace.jsonl，定位到具体请求 |

#### 踩坑记录

-     race.jsonl 默认写在当前工作目录，从不同目录运行脚本会找不到日志文件
- eval_cases.json 的 must_include 区分大小写，评测结果异常时先检查大小写

---

### Unit 9 — 服务化封装与 API 化 ✅

**路径**：projects/phase1-foundations/unit9-service-api/
**文档**：docs/phase1/unit9-service-api.md

#### 交付物

| 文件                 | 内容                                                    |
| -------------------- | ------------------------------------------------------- |
| service_assistant.py | 业务核心：会话状态 / 工具调用 / 摘要记忆 / request log  |
| app.py               | FastAPI 入口：/health / POST /chat / GET /sessions/{id} |

#### 启动命令

```powershell
cd C:\path\to\agent-foundry
.\.venv-course\Scripts\Activate.ps1
cd projects\phase1-foundations\unit9-service-api
uvicorn app:app --reload
```

#### 验证接口

```powershell
# 健康检查
Invoke-RestMethod -Uri http://localhost:8000/health -Method Get

# 发对话请求
$body = '{"session_id": "test01", "message": "现在几点了"}'
Invoke-RestMethod -Uri http://localhost:8000/chat -Method Post `
  -ContentType "application/json" -Body $body
```

#### 数据流（Phase 1 全链路收束）

```
POST /chat
  ↓ FastAPI 校验 ChatRequest（Pydantic）
  ↓ ApiAssistantService.chat(session_id, message)
  ↓ 读取会话状态（Unit 6 记忆机制）
  ↓ 拼接上下文（system + summary + recent_messages + 当前输入）
  ↓ 调用 LLM（Unit 1 API）
  ↓ 若有 tool_calls → 执行工具（Unit 4 Function Calling）
  ↓ 写回 recent_messages（Unit 6 滑动窗口）
  ↓ 记录日志（Unit 8 trace logger）
  ↓ 返回 ChatResponse（Unit 7 结构化输出）
```

#### Phase 1 完成标准

- [ ] 能解释 Unit 1–9 每个模块的职责
- [ ] 能独立从零实现工具调用循环（不看代码）
- [ ] 能说清楚"为什么 Agent 需要结构化输出"
- [ ] 能跑通 app.py 并用命令行验证 /chat 接口
- [ ] 能解释 trace.jsonl 里每个字段的含义

---

---

## Phase 2 — 框架抽象、工作流与检索系统

**阶段目标**：在理解手写实现的前提下，学习 LangChain / LangGraph 是对哪一层的封装，
以及 RAG 系统如何从 demo 走向工程化。

**重要说明**：

- Unit 10/11 的教学脚本（lcel_migration.py、state_graph_lab.py）刻意不引入真实框架，用于建立"手写版 → 框架版"的概念映射
- langchain_runtime_demo.py / langgraph_runtime_demo.py 包含真实框架调用（用 fake_model 演示）
- lcel_real_demo.py / react_agent_real.py 是真实 API 调用脚本，需要有效的 API Key

---

### Unit 10 — LangChain 抽象与 LCEL ✅

**路径**：projects/phase2-agent-core/unit10-langchain/
**文档**：docs/phase2/unit10-langchain.md

#### 交付物

| 文件                      | 内容                                                   |
| ------------------------- | ------------------------------------------------------ |
| lcel_migration.py         | 概念映射演示（无 LangChain 导入，建立手写→框架对照表） |
| structured_chain_lab.py   | JSON 提取 + 契约校验演示（无 LangChain 导入）          |
| langchain_runtime_demo.py | 真实 LangChain 链路（fake_model 代替 LLM，离线可运行） |
| lcel_real_demo.py         | ✨新增：真实 ChatOpenAI + LCEL 链完整端对端演示        |

#### 核心概念映射

| Phase 1 手写版                      | LangChain 框架版                                     |
| ----------------------------------- | ---------------------------------------------------- | --- | ------------------- |
| 手写字符串拼接 prompt               | ChatPromptTemplate.from_messages(...)                |
| client.chat.completions.create(...) | ChatOpenAI(model=..., base_url=...).invoke(messages) |
| 手写 json.loads() 清洗              | JsonOutputParser()                                   |
| 手写 for 循环决定调用顺序           | prompt                                               | llm | parser（LCEL 管道） |
| print(f"中间结果={x}")              | .with_config(run_name=...) + callbacks               |

#### LCEL 数据流

```
ChatPromptTemplate.invoke({"topic": "...", "task": "..."})
  ↓ 渲染为 [SystemMessage, HumanMessage]
ChatOpenAI.invoke(messages)
  ↓ HTTP 请求 → DashScope API → AIMessage
OutputParser.invoke(ai_message)
  ↓ StrOutputParser → "..." 字符串
    JsonOutputParser → {...} 字典
    PydanticOutputParser → MyModel 对象
```

#### lcel_real_demo.py 演示内容（需要 API Key）

1. **最小链路**：prompt | llm | StrOutputParser() + .invoke()
2. **流式输出**：chain.stream() 逐 token 打印
3. **并行链路**：RunnableParallel 同时跑两条链
4. **Pydantic 结构化输出**：定义 dataclass → PydanticOutputParser 自动校验

#### 踩坑记录

- ChatOpenAI 默认调 OpenAI API，必须显式传 base_url 才能对接 DashScope
- PydanticOutputParser 需要在 Prompt 里加 {format_instructions}，否则模型不知道输出格式

---

### Unit 11 — LangGraph 状态工作流 ✅

**路径**：projects/phase2-agent-core/unit11-langgraph/
**文档**：docs/phase2/unit11-langgraph.md

#### 交付物

| 文件                      | 内容                                                              |
| ------------------------- | ----------------------------------------------------------------- |
| state_graph_lab.py        | 状态机核心演示（无 LangGraph 导入，建立 State/Node/Reducer 概念） |
| tool_workflow_agent.py    | 工具选择 + 线程摘要演示（无 LangGraph 导入）                      |
| langgraph_runtime_demo.py | 真实 StateGraph 构建（fake node，离线可运行）                     |
| react_agent_real.py       | ✨新增：真实 create_react_agent + ChatOpenAI + MemorySaver        |

#### LangGraph 四核心概念

| 概念                 | 一句话                              | 类比                |
| -------------------- | ----------------------------------- | ------------------- |
| **State**            | 系统的当前账本，所有节点共享        | Google Doc          |
| **Node**             | 读账本 → 处理 → 返回变化量（delta） | 某人的一次编辑      |
| **Edge**             | 固定的"下一步"                      | 流程图实线箭头      |
| **Router（条件边）** | 根据账本内容决定"下一步"            | 菱形判断框          |
| **Reducer**          | 把 Node 返回的 delta 合并进旧 State | Google Doc 合并修改 |

#### Phase 1 手写循环 → LangGraph 的迁移

```python
# Phase 1 手写版（能用，但逻辑复杂时维护噩梦）
while True:
    response = llm.call(state["messages"])
    if response.tool_calls:
        for tc in response.tool_calls:
            result = execute_tool(tc.name, tc.args)
            state["messages"].append(...)
    else:
        break

# LangGraph 版（相同逻辑，图结构表达）
agent = create_react_agent(llm, tools, checkpointer=MemorySaver())
for event in agent.stream({"messages": [HumanMessage("你好")]},
                           config={"configurable": {"thread_id": "1"}}):
    print(event)
```

#### react_agent_real.py 演示内容（需要 API Key）

1. **最小 ReAct Agent**：create_react_agent(llm, tools) 完成工具调用
2. **MemorySaver 多轮对话**：thread_id="session1" 跨轮保持状态
3. **graph.stream() 观察执行**：逐步看 agent → tool → agent 的过程
4. **自定义 StateGraph**：手写 Node + 条件边，理解 create_react_agent 的内部实现

#### 踩坑记录

- create_react_agent 要求工具函数必须有 @tool 装饰器，或者是 LangChain 的 Tool 对象
- MemorySaver 的 thread_id 必须每次请求都传，不传就是无状态的

---

### Unit 12 — 最小 RAG 管道 ✅

**路径**：projects/phase2-agent-core/unit12-rag/
**文档**：docs/phase2/unit12-rag.md

#### 交付物

| 文件                | 内容                             |
| ------------------- | -------------------------------- |
| retrieval_basics.py | RAG 六步管道核心函数（完全离线） |
| local_rag_qa.py     | 问答系统演示，含离线答案生成     |
| data/source_docs/   | 三篇教学语料 .md 文件            |

#### RAG 六步管道

```
data/source_docs/*.md
  ↓ read_source_documents()  → [{id, source, content}]
  ↓ chunk_documents()        → [{source, doc_id, chunk_id, content}]
  ↓ LocalEmbeddings.encode() → 词频向量（⚠️ 非语义 Embedding）
  ↓ retrieve_chunks(query)   → Top-K 最相似的块（余弦相似度排序）
  ↓ format_context()         → "[来源:file.md#0] 内容..."
  ↓ build_grounded_prompt()  → "问题: xxx\n参考片段: xxx"
  ↓ LLM（本节用离线模板代替）→ 有据可查的答案
```

#### ⚠️ LocalEmbeddings 的局限性（重要）

本节使用的 LocalEmbeddings 是**词频（TF）余弦相似度**，不是神经网络语义 Embedding。

| 对比     | LocalEmbeddings（本课）    | 真实 Embedding（生产）           |
| -------- | -------------------------- | -------------------------------- |
| 底层     | 词频计数 + 余弦            | 神经网络，768/1536 维            |
| 能匹配   | 共享词汇的文本             | 语义相近的文本                   |
| 不能匹配 | "汽车" vs "车辆"（字不同） | 都能匹配                         |
| API      | 无，本地计算               | OpenAI / DashScope / HuggingFace |
| 用途     | 教学演示，完全离线         | 生产 RAG 系统                    |

**切换到真实 Embedding 的方法**（生产时参考）：

```python
# 替换方案1：HuggingFace sentence-transformers（本地，无 API 费用）
from langchain_huggingface import HuggingFaceEmbeddings
embeddings = HuggingFaceEmbeddings(model_name="BAAI/bge-small-zh-v1.5")

# 替换方案2：OpenAI / DashScope（需 API Key）
from langchain_openai import OpenAIEmbeddings
embeddings = OpenAIEmbeddings(model="text-embedding-ada-002", base_url=..., api_key=...)
```

#### 踩坑记录

- chunk_overlap 不能 >= chunk_size，否则死循环
- RAG 效果差时，先检查"是检索没找到相关块"还是"找到了但 LLM 没看进去"，这两个问题的解法完全不同

---

### Unit 13 — 向量数据库与检索工程化 ✅

**路径**：projects/phase2-agent-core/unit13-vectordb/
**文档**：docs/phase2/unit13-vectordb.md

#### 交付物

| 文件                  | 内容                                                   |
| --------------------- | ------------------------------------------------------ |
| ectordb_basics_new.py | metadata 过滤 + 索引选型判断演示                       |
| persistent_rag.py     | 文档变更检测（manifest diff）+ ChromaDB 持久化完整流程 |
| data/source_docs/     | 演示用 .md 文件                                        |

#### Unit 12 → Unit 13 的三步进化

| 问题             | Unit 12 状态     | Unit 13 解决                         |
| ---------------- | ---------------- | ------------------------------------ |
| 数据在内存       | 重启全没         | ChromaDB 持久化写盘                  |
| 没有变更检测     | 源文档改了不知道 | manifest diff（类 Git hash）         |
| 无 metadata 过滤 | 全库搜索         | where={"source": "tech-kb"} 精准过滤 |

#### FAISS vs ChromaDB 选型

| 维度          | FAISS            | ChromaDB           |
| ------------- | ---------------- | ------------------ |
| 检索速度      | 极快（原生 C++） | 够快               |
| 持久化        | 需自己序列化     | 自动写盘           |
| Metadata 过滤 | 需额外开发       | 内置支持           |
| 增删改        | 麻烦（要重建）   | 支持 upsert/delete |
| 适合场景      | 大规模、只读索引 | 原型到中小规模生产 |

#### 踩坑记录

- from langchain_community import Chroma 已废弃，改用 from langchain_chroma import Chroma
- FAISS.load_local() 必须加 allow_dangerous_deserialization=True，否则报安全错误
- ChromaDB PersistentClient 的 path 要使用绝对路径，相对路径在不同工作目录下行为不一致

---

### Unit 14 — Phase 2 收官：Agentic RAG ✅

**路径**：projects/phase2-agent-core/unit14-rag-agent/
**文档**：docs/phase2/unit14-rag-agent.md

#### 交付物

| 文件                     | 内容                                                                  |
| ------------------------ | --------------------------------------------------------------------- |
| rag_agent_graph.py       | 三个决策函数：route_query / should_retry_retrieval / choose_next_step |
| eval_runner.py           | 离线评测模块：judge_answer + run_offline_eval                         |
| langgraph_rag_runtime.py | 真实 LangGraph RAG 图（含真实 LLM 调用）                              |
| data/manual_cases.json   | 11 条决策测试用例                                                     |
| data/eval_cases.json     | 评测集（4 条）                                                        |
| data/knowledge/          | tech-kb.md + career-kb.md 知识库语料                                  |

#### Agentic RAG 核心架构（普通 RAG vs Agentic RAG）

```
普通 RAG（Unit 12）：固定流水线，没有决策
问题 → 检索 → 拼 Prompt → LLM → 答案

Agentic RAG（Unit 14）：有决策层的系统

问题
  ├─ route_query()           → "tech" / "career" / "direct"
  │
  ├─ 检索 top-K 块
  │
  ├─ should_retry_retrieval()
  │    ├─ 分数太低 → 改写问题重新检索
  │    ├─ 超过重试上限 → fallback 兜底回答
  │    └─ 分数够好 → 基于检索内容调用 LLM 生成答案
  │
  └─ eval_runner.judge_answer()  ← 离线评测，独立于生成链
```

#### 离线评测的重要性

改了路由逻辑或调整了 chunk_size 之后，怎么知道系统没变差？
答案：**跑评测集**。每次修改后执行 python eval_runner.py，看 pass_rate 变化。
这是从"demo 思维"到"工程思维"的关键一步。

#### Phase 2 完成标准

- [ ] 能用 ChatOpenAI | prompt | StrOutputParser() 完成一次真实 API 调用
- [ ] 能用 create_react_agent 构建一个调用真实工具的 Agent
- [ ] 能解释 LangGraph 的 State / Node / Reducer / Router 这四个概念
- [ ] 能手写 RAG 六步管道，不依赖框架
- [ ] 能解释 FAISS 和 ChromaDB 的适用场景差异
- [ ] 能跑 eval_runner.py 并解读 pass_rate 报告

---

---

## Phase 3 — 作品集、面试准备与进阶方向

> **编号说明**：Phase 3 单元接续 Phase 2 的全局编号，使用 **Unit 15、16、17**（不与 Phase 2 的 Unit 10–14 重叠）。文件目录已对应命名为 `unit15-portfolio`、`unit16-interview`、`unit17-advanced`。

---

### Phase 3 / Unit 15 — 作品集打磨 ✅

**路径**：projects/phase3-landing/unit15-portfolio/
**文档**：docs/phase3/unit15-portfolio.md
**运行方式**：调用真实 LLM API，需要配置 `.env`

#### 交付物

| 文件                     | 内容                                                                |
| ------------------------ | ------------------------------------------------------------------- |
| portfolio_builder.py     | 5 个演示：代码扫描 / 亮点卡片 / 技术栈矩阵 / README 生成 / 报告导出 |
| data/portfolio_report.md | 生成的完整作品集报告                                                |

---

### Phase 3 / Unit 16 — 简历与面试准备 ✅

**路径**：projects/phase3-landing/unit16-interview/
**文档**：docs/phase3/unit16-interview.md
**运行方式**：默认离线练习；只有显式传入 `--live` 才读取 `.env` 并请求模型反馈

#### 交付物

| 文件              | 内容                                                              |
| ----------------- | ----------------------------------------------------------------- |
| interview_prep.py | 5 个演示：技术自测 / 模拟面试官 / 简历优化 / STAR 法则 / 综合评估 |
| docs/phase3/interview-live-vibe-coding.md | 现场生成式面试专项：需求收敛、上下文管理、时间切片、故障恢复 |

---

### Phase 3 / Unit 17 — 进阶方向选择 ✅

**路径**：projects/phase3-landing/unit17-advanced/
**文档**：docs/phase3/unit17-advanced.md
**运行方式**：`advanced_topics.py` 完全离线；`advanced_topics_real.py` 是显式可选的真实 LangGraph + 模型轨道

#### 交付物

| 文件                    | 内容                                                                                                   |
| ----------------------- | ------------------------------------------------------------------------------------------------------ |
| advanced_topics.py      | 教学工具目录 / AST 安全计算 / 确定性多角色工作流 / 证据驱动 ADR（默认离线）                            |
| advanced_topics_real.py | 可注入 Fake 的真实 LangGraph StateGraph；仅 `main()` 的 live 边界读取配置并创建模型客户端              |

---

---

## 全局统计（当前 9+5 结构）

| 阶段     | 单元数 | 代码文件数 | 文档页数 |
| -------- | :----: | :--------: | :------: |
| Phase 0  |   1    |     1      |    1     |
| Phase 1  |   9    |    18+     |    9     |
| Phase 2  |   5    |    15+     |    5     |
| Phase 3  |   3    |     4      |    3     |
| **合计** | **18** |  **38+**   |  **18**  |

---

## 踩坑与全局已知问题

| 位置     | 问题                                        | 解决方案                                     |
| -------- | ------------------------------------------- | -------------------------------------------- |
| Unit 1   | .env 在 Windows 创建会变成 .env.txt         | 用命令行 New-Item -Name ".env"               |
| Unit 4/5 | 并行工具调用的 tool_call_id 必须一一对应    | 按 tool_call.id 循环，不要用索引             |
| Unit 12+ | LocalEmbeddings 是词频匹配，不是语义检索    | 生产环境替换为真实 Embedding 模型            |
| Unit 13  | from langchain_community import Chroma 废弃 | 改用 from langchain_chroma import Chroma     |
| Unit 13  | FAISS.load_local() 报安全错误               | 加 allow_dangerous_deserialization=True      |
| Unit 14  | ChromaDB update() 触发 ONNX 下载（79MB）    | update() 必须显式传 embeddings 参数          |
| Unit 14  | route_query() 是关键词匹配，不是 LLM 路由   | 生产升级参考 unit14-rag-agent.md Section 9.1 |
| 全局     | Windows PowerShell GBK 编码，emoji 乱码     | print 全用 ASCII 替代：[OK]、[PASS]          |
