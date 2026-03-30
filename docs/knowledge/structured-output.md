# 结构化输出与状态契约

> **对应课程**：Phase 1 / Unit 7  
> **知识层级**：原理性知识（不绑定具体实现，可迁移到 LangChain / LangGraph / LlamaIndex）

---

## 1. 问题的起点：为什么 AI 输出不能直接驱动程序状态

LLM 的自然语言输出是为人类设计的——它表达清楚了，但程序不知道该怎么用它。

考虑这样的场景：

```python
answer = llm.chat("帮我制定一个任务计划")
# answer = "好的，我建议先查询一下相关资料，然后整理成笔记，最后..."

if "查询" in answer:
    call_search_tool()      # 匹配了，但也许模型在说别的"查询"
elif "需要确认" in answer:
    ask_user()              # 万一模型用了"澄清"这个词？
```

这种字符串匹配的问题：

- **不稳定**：模型换种说法就会断
- **不精确**：一个词在不同上下文里意思不同
- **不可测**：没有固定格式，单元测试几乎无法写
- **不可组合**：无法把输出传给另一个期待固定格式的模块

结构化输出解决的是：**让 AI 产出程序可以直接消费的状态，而不是需要程序再"猜"的文字**。

---

## 2. 结构化输出的四个层次

"要求模型输出 JSON"只是最外层的约束，完整的结构化输出管线有四层：

```
┌─────────────────────────────────────────────────────┐
│  约束层  Schema + System Prompt                       │
│  告诉模型"应该"输出什么格式                            │
├─────────────────────────────────────────────────────┤
│  提取层  extract_json_object()                       │
│  从原始文本里定位 JSON 主体（去掉噪音包装）              │
├─────────────────────────────────────────────────────┤
│  解析层  parse_json_payload() = json.loads          │
│  把 JSON 字符串转成 Python dict（验证语法）            │
├─────────────────────────────────────────────────────┤
│  校验层  validate_task_plan()                        │
│  字段存在性 + 枚举合法性 + 业务约束                     │
│  越过这道门的对象才是"业务上可信的程序状态"              │
└─────────────────────────────────────────────────────┘
```

每一层的失败类型不同：

| 层次           | 失败类型       | 典型原因                         |
| -------------- | -------------- | -------------------------------- |
| 约束层         | 格式完全不对   | Schema 太模糊，模型没理解        |
| 提取层         | 找不到 JSON    | 模型加了 Markdown 包装或前缀说明 |
| 解析层         | 语法错误       | 漏逗号、引号用错、键名拼写错误   |
| 校验层（枚举） | 值不在允许列表 | 模型创造了自己的枚举             |
| 校验层（约束） | 字段组合非法   | `run_tool` 但没有 `tool_name`    |

分层的核心价值：**失败类型精确，才能给修复模型发送精确的反馈**。

---

## 3. Schema 不等于业务合法性

这是最重要的认知区别：

```json
{
  "intent": "tool",
  "response_mode": "run_tool",
  "tool_name": null
}
```

这段 JSON：

- **语法合法** ✓（`json.loads` 成功）
- **Schema 合法** ✓（字段存在，类型正确）
- **业务非法** ✗（`run_tool` 模式必须提供 `tool_name`）

"格式正确"和"业务正确"是两个正交的维度。JSON Schema 只管前者，你必须显式写业务校验层管后者。

业务约束的例子：

- `response_mode=run_tool` → `tool_name` 必须非空
- `response_mode=ask_user` → `ask_back` 必须非空
- `confidence` 必须在 [0, 1] 之间
- `steps` 必须有 2-5 条

这些约束在 JSON Schema 里可以部分表达（`required`、`minimum`、`maximum`），但字段间的组合约束（`if A then B`）通常需要代码实现。

---

## 4. 为什么 Parser 和 Validator 必须分层

一个常见的错误是把提取、解析、校验写成一个大函数：

````python
# 反模式：一个函数全部处理
def process_llm_output(text):
    try:
        payload = json.loads(text.strip().strip("```json").strip("```"))
        assert "intent" in payload
        assert payload["intent"] in ["answer", "tool"]
        # ...
        return TaskPlan(**payload)
    except Exception as e:
        return None  # 什么信息都丢了
````

问题在于：失败时你只知道"出错了"，不知道"哪种错"，也无法给修复模型发送有意义的提示。

正确的分层：

```python
# 第 2 层：提取
json_text = extract_json_object(raw)        # 失败 -> "找不到 JSON 对象"

# 第 3 层：解析
payload = parse_json_payload(json_text)     # 失败 -> "JSON 语法错误，位置 xxx"

# 第 4 层：校验（三步）
validate_required_fields(payload)           # 失败 -> "缺少字段：['tool_name']"
validate_enum_fields(payload)               # 失败 -> "intent 值 'do_magic' 不合法"
validate_field_constraints(payload)         # 失败 -> "run_tool 模式必须提供 tool_name"
```

每个函数只做一件事，失败信息有一个具体的原因——这个原因可以直接放进修复 prompt。

---

## 5. Repair Retry 是工程防线的一部分

修复重试（repair retry）不是"模型不行，试两次"，而是"主动把错误信息回灌给模型"：

```
第一次调用：
  messages = [system: schema] + [user: 请求]
  模型输出: {"intent": "do_magic", ...}   <- 枚举非法
  校验失败: "intent 值 'do_magic' 不合法，必须是 answer/tool/write_note/clarify 之一"

修复调用：
  messages = [system: schema]
           + [user: 原始请求]
           + [assistant: {"intent": "do_magic", ...}]   <- 上次输出
           + [user: "错误原因：intent 值 'do_magic' 不合法 ... 请只输出修正后的 JSON"]

模型现在知道：我上次输出了什么 + 哪里错了 + 正确的枚举是什么
成功率实质提升。
```

**盲目重试 vs 信息化重试的对比**：

|            | 盲目重试           | 信息化重试（repair）        |
| ---------- | ------------------ | --------------------------- |
| 重发的内容 | 和初始请求完全一样 | 包含上次输出 + 具体错误原因 |
| 模型的视角 | "再答一次"         | "我上次犯了这个错，改掉它"  |
| 成功率提升 | 接近随机           | 针对该类错误的针对性修复    |

**合理的 repair_attempts 设置**：

- `0`：评测模型首次成功率（禁用修复）
- `1`：生产默认（一次修复机会）
- `2+`：处理复杂结构时可以设置，但要注意延迟和费用增加

---

## 6. 状态契约与 LangGraph / 工作流的关系

Unit 7 手写的 `TaskPlan` 和后续的框架概念是直接对应的：

| 本文概念                    | LangGraph                      | LangChain                              | 其他           |
| --------------------------- | ------------------------------ | -------------------------------------- | -------------- |
| `TaskPlan dataclass`        | `AgentState (TypedDict)`       | `SystemMessage + structured parser`    | Pydantic model |
| `PLAN_SCHEMA`               | `State schema`                 | `PydanticOutputParser.pydantic_object` | 无             |
| `validate_task_plan()`      | `input_schema / output_schema` | `OutputParser.parse()`                 | 无             |
| `build_repair_messages()`   | 无内置，自定义 repair node     | `OutputFixingParser`                   | 无             |
| `intent/response_mode` 路由 | `conditional_edges` 路由函数   | Router chain                           | 无             |

**在 LangGraph 里**，你会这样写：

```python
class AgentState(TypedDict):
    user_goal: str
    intent: str          # 对应 Unit 7 的 intent
    response_mode: str   # 对应 Unit 7 的 response_mode
    tool_name: str | None

def route(state: AgentState) -> str:
    if state["response_mode"] == "run_tool":
        return "tool_node"
    elif state["response_mode"] == "ask_user":
        return "clarify_node"
    return "answer_node"
```

这和 Unit 7 里 `TaskPlan` 驱动路由的逻辑完全一致。**Unit 7 的 `TaskPlan` 就是最简单的 LangGraph State**。

---

## 7. dataclass / schema / validator 三者的组合

使用结构化输出的成熟模式由三个元素组成：

```
Schema           (定义应该有什么)
    ↓
Validator        (确认实际有什么 + 是否合法)
    ↓
Dataclass/Model  (生成可信任的程序对象)
```

只有三者配合，才叫"可消费的程序状态"：

- 只有 Schema，没有 Validator：格式约束了，但业务非法的数据会通过
- 只有 Validator，没有 Dataclass：每个接收方都要单独访问 dict，容易拼写错误
- 只有 Dataclass，没有 Schema+Validator：不知道 AI 输出什么，直接构造会崩

这个三件套在 Pydantic、LangChain OutputParser、LlamaIndex StructuredLLM 里都有体现——框架封装了这些细节，Unit 7 手写一遍是为了让你在用框架时知道每一层在做什么。

---

## 8. 手写实现与框架的对应关系

| 手写实现                      | LangChain 等价                                    | 说明         |
| ----------------------------- | ------------------------------------------------- | ------------ |
| `PLAN_SCHEMA + SYSTEM_PROMPT` | `PydanticOutputParser` + schema 注入              | 约束层       |
| `extract_json_object()`       | `OutputParser.get_format_instructions()` 输出处理 | 提取层       |
| `validate_task_plan()`        | `PydanticOutputParser.parse()`                    | 解析+校验层  |
| `build_repair_messages()`     | `OutputFixingParser(llm, parser)`                 | 修复层       |
| `TaskPlan dataclass`          | `Pydantic BaseModel`                              | 程序状态对象 |

手写版的优势：每一步的错误信息完全由你控制，可以设计最适合修复的提示语。

---

## 9. 延伸方向

- **结构化路由**（Phase 2 / Unit 11）：`TaskPlan.intent + response_mode` 直接映射到 LangGraph 的 conditional_edges，`TaskPlan` 就是 Graph 的 State
- **Schema 进化**：随着系统复杂度提高，添加更多字段（优先级、超时、重试策略），每次扩展都只需要更新 schema + validator
- **多轮规划**：把多次 `TaskPlan` 串联起来，每次的输出作为下次的计划上下文——这是 Multi-Agent 编排的基础
- **评测集成**：`success_signal` 字段可以直接用于 Unit 8 的自动评测，检查最终答案是否满足预设条件
- **Pydantic 迁移**：把 `TaskPlan dataclass` 换成 `Pydantic BaseModel`，可以直接 `.model_validate(dict)` 并获得更强的类型推断
