# LangChain Core — LCEL、Runnable、PromptTemplate、OutputParser

> **适用单元**：Unit 10+（贯穿整个 Phase 2 Agent 开发旅程）  
> **关联文档**：[Unit 10 教程](../phase2/unit10-langchain.md) | [JSON 输出模式](json-output-patterns.md)  
> **前置知识**：[Prompt Engineering](prompt-engineering.md) | [Function Calling](function-calling.md)

---

## 1. 这个概念是什么

**一句大白话**：LangChain Core 是为 LLM 应用设计的"标准积木套件"——它把你在 Phase 1 手写过的三个动作（拼 prompt / 调模型 / 解析输出）变成可以用 `|` 管道符串联的标准零件。

这套套件的核心是四个东西：

| 概念               | 一句话                                           | 对应 Phase 1 手写版                  |
| ------------------ | ------------------------------------------------ | ------------------------------------ |
| **Runnable**       | 实现了 `.invoke()/.stream()/.batch()` 的统一接口 | 你手写的每个函数                     |
| **LCEL**           | 用 `\|` 把 Runnable 组件串成管道的表达语言       | `result = h(g(f(input)))` 的链式调用 |
| **PromptTemplate** | 带 `{variable}` 占位符的 prompt 模板             | `f"你是{role}，执行{task}"`          |
| **OutputParser**   | 把 AIMessage 文本转成 Python 对象                | `json.loads()` + 手写清洗            |

---

## 2. 为什么会有这个概念

Phase 1 手写 LLM 应用的代码长这样：

````python
def handle_request(user_input: str) -> dict:
    # 第1步：手写拼 prompt
    prompt = f"系统：你是导师。\n用户：{user_input}\n要求输出JSON包含：concept, why"

    # 第2步：手写调模型
    response = client.chat.completions.create(
        model="qwen-plus",
        messages=[{"role": "user", "content": prompt}],
    )
    raw = response.choices[0].message.content

    # 第3步：手写清洗 + 解析
    text = raw.strip()
    if text.startswith("```"):
        ...  # 去掉代码块
    return json.loads(text)
````

这段代码没有任何问题——能跑，能用。问题是：

- 三个步骤**强耦合**，你无法换掉其中任何一步（比如换一个 Parser）而不改动其他步骤
- 多处复用时，每次都要重新手写，**没有标准接口**
- 无法方便地在各步骤之间插入日志、重试、回调

LangChain Core 解决的就是这个问题：**给每一步定义标准接口（Runnable），然后用 `|` 把它们组合起来**。

---

## 3. 它解决什么问题

| 手写时的痛苦                              | LangChain Core 的解法                                        |
| ----------------------------------------- | ------------------------------------------------------------ |
| Prompt 字符串散落在代码各处，格式不统一   | `PromptTemplate` / `ChatPromptTemplate` 集中管理             |
| 换模型（GPT → Qwen → Claude）要改很多代码 | 所有模型实现同一个 `ChatModel` 接口，换模型只改一行          |
| JSON 清洗代码在每个项目里都要重写         | `JsonOutputParser` 内置处理代码块、前缀文字等                |
| 想加日志/重试/并行，需要包装大量样板代码  | Runnable 自带 `.with_retry()` `.with_fallbacks()` `.batch()` |
| 链路中间状态不好观察                      | LangSmith / 回调机制可以追踪每个节点的输入输出               |

---

## 4. 在 Unit 10 中如何体现

### Runnable — 统一接口

`lcel_migration.py` 里的函数（`render_handwritten_prompt`, `build_chain_debug_view` 等）在概念上就是 Runnable：

- 它们接收输入，产生输出
- 它们可以被组合使用

LangChain 里的 Runnable 多了一个约定：**必须实现 `.invoke()` 方法**，然后就能用 `|` 和其他 Runnable 连接。

```python
# 任何普通函数都可以变成 Runnable
from langchain_core.runnables import RunnableLambda

my_runnable = RunnableLambda(render_handwritten_prompt)
chain = my_runnable | chat_model | output_parser
```

### PromptTemplate — 模板化 prompt

`render_handwritten_prompt(case: dict)` 就是手写版 PromptTemplate：

```python
# 手写版
def render_handwritten_prompt(case: dict) -> str:
    return f"系统：你是{case['audience']}导师，风格：{case['style']}。\n用户：{case['goal']}"

# LangChain 版（功能完全等价）
from langchain_core.prompts import ChatPromptTemplate

template = ChatPromptTemplate.from_messages([
    ("system", "你是{audience}导师，风格：{style}。"),
    ("human", "{goal}"),
])
rendered = template.invoke(case)   # 传相同的 dict
```

### OutputParser — 输出解析

`extract_json_object()` + `json.loads()` 就是手写版 OutputParser：

```python
# 手写版（structured_chain_lab.py 里的）
extracted_str = extract_json_object(raw_text)   # 清洗代码块
payload = json.loads(extracted_str)              # 转 dict

# LangChain 版（功能完全等价）
from langchain_core.output_parsers import JsonOutputParser

parser = JsonOutputParser()
payload = parser.invoke(ai_message)   # 内部做了相同的清洗 + loads
```

---

## 5. 最小示例

### 5.1 最小 LCEL 链（3 个组件）

```python
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_openai import ChatOpenAI
import os

prompt = ChatPromptTemplate.from_messages([
    ("human", "用一句话解释：{concept}"),
])
model = ChatOpenAI(
    model=os.getenv("DEFAULT_MODEL", "qwen-plus"),
    base_url=os.getenv("BASE_URL") or "https://dashscope.aliyuncs.com/compatible-mode/v1",
    api_key=os.getenv("DASHSCOPE_API_KEY"),
)
parser = StrOutputParser()

chain = prompt | model | parser          # 这就是一条 LCEL 链
result = chain.invoke({"concept": "LCEL"})  # 传入变量 dict
print(result)
```

### 5.2 带 Pydantic 契约校验的链

```python
from pydantic import BaseModel, Field
from langchain_core.output_parsers import PydanticOutputParser

class StudyCard(BaseModel):
    concept: str = Field(description="概念名称")
    why_it_exists: str = Field(description="为什么存在")
    pitfall: str = Field(description="新手常见坑")

parser = PydanticOutputParser(pydantic_object=StudyCard)

# parser.get_format_instructions() 生成 prompt 里的格式说明
prompt = ChatPromptTemplate.from_messages([
    ("system", "按指定 JSON 格式输出。{format_instructions}"),
    ("human", "解释 {concept} 这个概念"),
]).partial(format_instructions=parser.get_format_instructions())

chain = prompt | model | parser
card: StudyCard = chain.invoke({"concept": "Runnable"})
print(card.concept, card.pitfall)   # 类型安全！
```

---

## 6. 常见误区

### 误区1：以为 `bind()` 能注入 prompt 变量

```python
# ❌ 错误：bind() 是给模型传 API 参数的，不是注入 prompt 变量
chain = prompt | model.bind(topic="Python") | parser

# ✅ 正确：prompt 变量通过 invoke() 的 dict 传入
chain.invoke({"topic": "Python"})

# bind() 正确用法：绑定模型固定参数
model_fixed = model.bind(temperature=0.0, max_tokens=200)
chain = prompt | model_fixed | parser
```

### 误区2：以为 OutputParser 能替代业务契约校验

```python
# JsonOutputParser 只保证能 json.loads 成功
# 不保证字段完整、不保证字段非空、不保证字段类型正确

parser = JsonOutputParser()
result = parser.invoke(ai_response)   # 成功，但 result 可能是 {"a": ""}

# 业务校验必须另外做（用 Pydantic 或手写 validate 函数）
```

### 误区3：以为 LCEL 管道 `|` 是 Python 内置的 OR 运算符

Python 的 `|` 在 LangChain 里被**重载**了（`__or__` 方法）。两个 Runnable 之间的 `|` 等价于 `.pipe()`，和布尔 OR 毫无关系：

```python
# 这两个完全等价
chain1 = prompt | model | parser
chain2 = prompt.pipe(model).pipe(parser)
```

### 误区4：`ChatPromptTemplate` 和 `PromptTemplate` 混用

| 类型                 | 适合                           | 不适合       |
| -------------------- | ------------------------------ | ------------ |
| `PromptTemplate`     | 单字符串 prompt（旧接口）      | Chat 模型    |
| `ChatPromptTemplate` | System + Human + AI 多角色消息 | 单字符串场景 |

**Chat 模型（GPT-4o / Qwen / Claude 等）必须用 `ChatPromptTemplate`**，否则消息格式会出错。

---

## 7. 新手最容易踩的坑

### 坑1：`|` 调用时参数传了 str 而不是 dict

```python
# ❌ PromptTemplate 期望 dict（变量名 → 值）
result = chain.invoke("Python")          # TypeError!

# ✅ 正确
result = chain.invoke({"concept": "Python"})
```

### 坑2：模板里的变量名和 invoke() 里的 key 不匹配

```python
template = ChatPromptTemplate.from_template("解释 {concept}")
chain = template | model | parser

# ❌ 变量名写错了（concept vs topic）
chain.invoke({"topic": "Python"})   # KeyError: 变量 'concept' 未提供

# ✅ 必须和模板里的 {concept} 一致
chain.invoke({"concept": "Python"})
```

### 坑3：忘记 partial 填充，运行时才报"缺少变量"

当 prompt 有多个变量但有些是固定的时，用 `partial` 提前填充：

```python
# format_instructions 每次都一样，不需要每次 invoke 都传
prompt = ChatPromptTemplate.from_messages([
    ("system", "按格式输出。{format_instructions}"),
    ("human",  "{concept}"),
]).partial(format_instructions=parser.get_format_instructions())

# 现在只需要传 concept，不需要传 format_instructions
chain.invoke({"concept": "LCEL"})
```

### 坑4：LangChain 版本升级导致 API 变化

LangChain 历史上有过大幅 API 重构（0.1 → 0.2 → 0.3）。`from langchain.chat_models` 在 0.3 里变成了 `from langchain_openai`。遇到 `ImportError` 先查当前安装版本：

```powershell
pip show langchain langchain-openai langchain-core
```

---

## 8. Windows 学习时怎么理解/操作

```powershell
# 安装（项目根目录）
cd C:\path\to\agent-foundry
.\.venv-course\Scripts\Activate.ps1
python -m pip install -c requirements/course-constraints.txt -r requirements/phase2.txt

# 验证
python -c "from langchain_core.prompts import ChatPromptTemplate; print('OK')"
python -c "from langchain_openai import ChatOpenAI; print('OK')"
```

**Windows 特有注意：**

- `langchain-community` 里的部分工具依赖 Linux 系统调用（如 `BashTool`），在 Windows 上无法使用
- 长链路调试时 Windows 终端对 Unicode 的支持不如 Linux，建议在 PowerShell 里加 `[Console]::OutputEncoding = [System.Text.Encoding]::UTF8`

---

## 9. LCEL 链路调试技巧

调试 LCEL 链路比手写版更容易，因为每个阶段的输入输出都有类型化接口。

### 分步 invoke（最快的调试方式）

```python
# 不要一次 chain.invoke()，逐阶段拆开看
prompt_out = template.invoke({"concept": "LCEL"})
print(f"[prompt] {prompt_out.messages}")   # 看 SystemMessage + HumanMessage

model_out = model.invoke(prompt_out)
print(f"[model] {model_out.content[:100]}")  # 看 AIMessage 原始文本

parsed = parser.invoke(model_out)
print(f"[parsed] {parsed}")    # 看解析结果
```

分步 invoke 后，你能精确定位问题是在哪一层：

- prompt 渲染错了 → 模板变量问题
- model 输出不含 JSON → 需要调整 prompt 指令
- parser 失败 → JSON 语法或字段问题

### 用 `with_config` 给链路命名（生产追踪）

```python
chain = (template | model | parser).with_config({"run_name": "unit10_demo"})
```

配合 LangSmith 可以在 Web 界面看到完整链路的输入输出追踪。

---

## 10. RunnableParallel vs asyncio.gather 对比

Unit 10 的 `lcel_real_demo.py` Demo 3 演示了 `RunnableParallel`，这里给出完整对比。

### Phase 1 写法（asyncio.gather）

```python
import asyncio

async def call_definition(topic: str) -> str:
    return await async_call_llm(f"定义：{topic}")

async def call_benefits(topic: str) -> str:
    return await async_call_llm(f"优势：{topic}")

async def parallel_call(topic: str) -> dict:
    definition, benefits = await asyncio.gather(
        call_definition(topic),
        call_benefits(topic),
    )
    return {"definition": definition, "benefits": benefits}
```

### Phase 2 写法（RunnableParallel）

```python
from langchain_core.runnables import RunnableParallel

parallel_chain = RunnableParallel({
    "definition": definition_chain,  # 任意 Runnable 组合
    "benefits": benefits_chain,
})
result = parallel_chain.invoke({"topic": "LCEL"})
# result = {"definition": "...", "benefits": "..."}
```

### 关键对比

| 维度       | asyncio.gather          | RunnableParallel                          |
| ---------- | ----------------------- | ----------------------------------------- | ---------- |
| 子任务定义 | 手写 async def + gather | 声明式：dict of Runnables                 |
| 每个子任务 | 必须是 coroutine        | 任意 Runnable（同步/异步 LangChain 兼容） |
| 输入共享   | 每个子任务独立传参      | 所有子链共享同一个 input dict             |
| 输出格式   | tuple，手工组装成 dict  | 自动返回 dict，key 与声明时一致           |
| 可组合性   | 手写额外胶水代码        | 可以直接接 `                              | next_step` |
| 适合场景   | 通用并发，不限框架      | LangChain 链路内的并行                    |

**何时用哪种**：

- 纯 Python 并发（不涉及 LangChain 链路）→ `asyncio.gather`
- LangChain 链路内的并行 LLM 调用 → `RunnableParallel`
- 混合（一部分是 LangChain，一部分是自己的 IO）→ 可以在 `RunnableLambda` 里包装 asyncio

---

## 9. Linux 生产环境下要注意什么

```bash
# 安装
python -m pip install -c requirements/course-constraints.txt -r requirements.txt

# 环境变量用系统级管理，不依赖 .env 文件
export DASHSCOPE_API_KEY="sk-..."
export DEFAULT_MODEL="qwen-plus"
```

**生产场景关键实践：**

```python
# 1. 重试机制（网络抖动时自动重试）
from langchain_core.runnables import RunnableWithFallbacks

reliable_model = model.with_retry(stop_after_attempt=3)
chain = prompt | reliable_model | parser

# 2. 超时控制
result = chain.invoke({"concept": "LCEL"}, config={"timeout": 10.0})

# 3. 并行批处理（比循环快 N 倍）
results = chain.batch([{"concept": c} for c in concept_list], config={"max_concurrency": 5})

# 4. 流式输出（用于 Web API）
async for chunk in chain.astream({"concept": "LCEL"}):
    print(chunk, end="", flush=True)
```

---

## 10. 与其他相关概念的关系

```
Phase 1 手写代码
        │
        │ "把手写逻辑标准化"
        ▼
LangChain Core（Runnable / LCEL / PromptTemplate / OutputParser）
        │                     │
        │                     │ "结构化输出校验"
        │                     ▼
        │             json-output-patterns.md
        │             （JsonOutputParser + Pydantic）
        │
        │ "加状态、加分支、加循环"
        ▼
  LangGraph（Unit 11）
  ─ 把线性 LCEL 链升级为有向图
  ─ 可以表示条件分支 / 循环 / 工具调用 / 人工审核
        │
        │ "加检索能力"
        ▼
    RAG 链（Unit 12）
    ─ Retriever | PromptTemplate | ChatModel | OutputParser
    ─ Retriever 也是 Runnable，直接插入管道
```

---

## 11. 学完后应该记住什么

### 三个核心心智模型

**1. Runnable 是通用接口，`|` 是组合工具**

```
任何实现了 .invoke() 的对象 → Runnable
任何两个 Runnable 都可以用 | 连接
chain = A | B | C  ==  c_out = C.invoke(B.invoke(A.invoke(input)))
```

**2. 三层各管一种错误**

```
PromptTemplate 层 → "变量没填 / 顺序错了"
ChatModel 层      → "API 401 / 超时 / rate limit"
OutputParser 层   → "格式错（代码块 / 前缀文字）" + "业务字段校验"
                      ↑ 后者必须自己写或用 Pydantic，Parser 不管业务含义
```

**3. bind() vs invoke() 传参有本质区别**

```
bind()   → 绑定给模型的 API 参数（temperature / max_tokens），永久有效
invoke() → 每次调用注入的 prompt 变量，每次可以不同
```

### 高频错误速查

| 错误                                 | 原因                                     | 解决                                           |
| ------------------------------------ | ---------------------------------------- | ---------------------------------------------- |
| `KeyError: 'xxx'`（invoke 时）       | 模板变量名和 dict key 不匹配             | 检查 template 里 `{xxx}` 和 invoke 的 dict     |
| `TypeError: invoke() got str`        | `chain.invoke("xxx")` 而非 dict          | 改为 `chain.invoke({"key": "xxx"})`            |
| `ImportError: langchain.chat_models` | 版本 ≥0.2 后路径变了                     | 改为 `from langchain_openai import ChatOpenAI` |
| OutputParser 成功但字段缺失          | Parser 只管格式，不管内容                | 加 Pydantic 或手写 validate 函数               |
| `bind(topic="x")` 不起作用           | bind 注入的是 API 参数，不是 prompt 变量 | 改用 `chain.invoke({"topic": "x"})`            |

---

> **关联单元**：  
> [Phase 2 / Unit 10 — LangChain LCEL 教程](../phase2/unit10-langchain.md)  
> [Phase 2 / Unit 11 — LangGraph 教程](../phase2/unit11-langgraph.md)  
> **相关知识文档**：[JSON 输出模式](json-output-patterns.md) | [Prompt Engineering](prompt-engineering.md)
