# Unit 7: 结构化输出与状态契约

> 目录：`projects/phase1-foundations/unit7-structured-output/`
>
> **一句话定位**：这一课把模型输出从"程序勉强能看懂的一段话"升级成"代码可以稳定消费、系统可以稳定编排"的结构化程序状态。

---

## 目录

1. [这节课要做什么](#1-这节课要做什么)
2. [先建立整体认知](#2-先建立整体认知)
3. [数据是怎么流动的](#3-数据是怎么流动的)
4. [项目文件说明](#4-项目文件说明)
5. [先跑最小结构](#5-先跑最小结构)
6. [核心代码讲解](#6-核心代码讲解)
7. [关键配置项怎么起作用](#7-关键配置项怎么起作用)
8. [为什么这么设计](#8-为什么这么设计)
9. [新手最容易踩的坑](#9-新手最容易踩的坑)
10. [学完这一课后你应该能回答](#10-学完这一课后你应该能回答)
11. [下一步学什么](#11-下一步学什么)
12. [测试数据与离线验证](#12-测试数据与离线验证)

---

## 1. 这节课要做什么

Unit 1 到 Unit 6 你已经会：

- 调 LLM API，拼多轮对话
- 设计 Prompt，优化表达
- 异步并发、Function Calling、工具调用
- 记忆机制、持久化会话

但你可能注意到一个隐患：**AI 的回答是自然语言，程序不能直接用它做路由决策**。

如果你写了这样的代码：

```python
if "查询天气" in answer:
    call_weather_tool()
elif "需要澄清" in answer:
    ask_user()
```

- 模型换种说法？逻辑断
- 模型在回答里夹了解释文字？匹配失败
- 你要给这段逻辑写测试？几乎不可能

Unit 7 解决这个问题，核心是**让 AI 产出可消费的程序状态**，而不只是"好看的文字"。

---

## 2. 先建立整体认知

### 2.1 为什么"要求输出 JSON"只是第一步

```
Prompt 要求 -> 模型输出 JSON -> json.loads() 成功 -> ✓ ???
```

很多新手以为这就完了，实际上只走完了两步，还差两步：

```
要求输出 JSON          [第 1 步：约束层]
  ↓
模型输出包含 JSON 的文本 [可能有 Markdown 包装、前缀文字]
  ↓
提取 JSON 主体          [第 2 步：提取层]
  ↓
json.loads() 解析       [第 3 步：解析层]  <- json.loads 成功 != 业务正确
  ↓
业务规则校验            [第 4 步：校验层]  <- 这才是"状态可信"的边界
  ↓
TaskPlan（程序状态）
```

每一步都有独立的失败模式：

| 步骤 | 可能失败的原因 |
|------|----------------|
| 约束层 | Schema 写得太模糊，模型没理解要求 |
| 提取层 | 模型加了 Markdown 代码块或前缀说明 |
| 解析层 | JSON 语法错误（漏 `,`、引号不对等） |
| 校验层 | 格式正确但业务非法（`run_tool` 没有 `tool_name`） |

### 2.2 什么是状态契约

`TaskPlan` 是这节课的核心概念：

```python
@dataclass
class TaskPlan:
    user_goal: str        # 用户目标（保留原始意图，用于调试和评测）
    intent: str           # 路由 key：answer / tool / write_note / clarify
    response_mode: str    # 执行方式：direct / run_tool / ask_user
    tool_name: str | None # 工具名（run_tool 模式必填）
    ask_back: str | None  # 追问内容（ask_user 模式必填）
    steps: list[str]      # 2-5 条执行步骤
    success_signal: str   # 成功判断依据（可用于自动评测）
    confidence: float     # 置信度 0-1（可触发人工干预阈值）
```

它不是"对话历史"，而是**一次任务规划的稳定程序状态**。

越过校验门槛的 `TaskPlan`，后续代码可以直接消费它的字段做路由，不需要再加防御判断：

```python
if plan.response_mode == "run_tool":
    result = call_tool(plan.tool_name, ...)
elif plan.response_mode == "ask_user":
    return ask(plan.ask_back)
elif plan.response_mode == "direct":
    return generate_answer(plan.user_goal, plan.steps)
```

这就是为什么叫"状态契约"——代码和 AI 共同遵守的约定。

---

## 3. 数据是怎么流动的

一次完整的规划调用（以第一次成功为例）：

```
用户输入："帮我查询北京今天的时间..."
    ↓
build_plan_messages(user_request, SYSTEM_PROMPT)
    -> [system: schema 约束] + [user: 请求]
    ↓
LLM API 调用
    ↓
raw_output = '{"user_goal": "...", "intent": "tool", ...}'
    ↓
extract_json_object(raw_output)
    -> 去掉 Markdown 包装，定位 {...}
    ↓
parse_json_payload(json_text)
    -> json.loads() -> Python dict
    ↓
validate_task_plan(payload)
    -> 存在性校验 + 枚举校验 + 业务约束校验
    -> 构造 TaskPlan dataclass
    ↓
返回 (plan, raw_output, repair_count=0)
```

如果校验失败，触发修复流程：

```
[校验失败，error="run_tool 模式必须提供 tool_name"]
    ↓
build_repair_messages(
    user_request=原始请求,
    previous_output=上次模型输出,
    error_message="run_tool 模式必须提供 tool_name",
    system_prompt=schema 约束
)
-> [system] + [user: 原始请求] + [assistant: 上次输出] + [user: 错误原因 + 修复指令]
    ↓
LLM API 调用（知道错在哪儿的修复请求）
    ↓
再次解析 -> validate_task_plan()
    ↓
返回 (plan, repaired_output, repair_count=1)
```

---

## 4. 项目文件说明

```
unit7-structured-output/
├── unit7_shared.py       # 纯函数层（无 API 调用，离线可测）
│                         #   TaskPlan dataclass、PLAN_SCHEMA、VALID_INTENTS
│                         #   clean_model_output、extract_json_object
│                         #   parse_json_payload
│                         #   validate_required_fields、validate_enum_fields
│                         #   validate_field_constraints、validate_task_plan
│                         #   build_plan_messages、build_repair_messages
│                         #   render_task_plan、build_validation_report
│                         #   task_plan_stats、task_plan_to_dict、task_plan_from_dict
├── structured_output.py  # 运行时层（LLM 调用）
│                         #   StructuredPlanner（generate、_call_llm、_parse）
│                         #   PLAN_SYSTEM_PROMPT
├── demo.py               # 教学演示：逐层展示每一步的处理结果
└── data/
    └── planner_cases.json  # demo 用例 + valid/invalid payloads + repair cases
```

**分层设计原因**：`unit7_shared.py` 里没有任何 `import openai`，所有测试不需要真实密钥。

---

## 5. 先跑最小结构

### 5.1 语法验证（无需 API Key）

```powershell
cd C:\path\to\agent-foundry
.venv-course\Scripts\python.exe -m py_compile projects/phase1-foundations/unit7-structured-output/unit7_shared.py
.venv-course\Scripts\python.exe -m py_compile projects/phase1-foundations/unit7-structured-output/structured_output.py
```

### 5.2 离线测试（验证核心逻辑，无需 API Key）

```bash
.venv-course\Scripts\python.exe -m pytest tests/phase1/test_phase1_foundations_offline.py::Unit7Tests -v
```

### 5.3 运行 demo（需要 API Key）

```bash
$env:DASHSCOPE_API_KEY = "你的密钥"
cd projects/phase1-foundations/unit7-structured-output
..\..\..\..\.venv-course\Scripts\python.exe demo.py
```

你会看到四层输出：

```
== Case 1 ===========
用户请求：帮我查询北京今天的时间...
[教学] 典型 run_tool 场景：需要实时数据...

-- 第1层：raw output (repairs=0) --
{"user_goal": "查询北京当前时间...", "intent": "tool", ...}

-- 第2-3层：extract + parse --
提取到的 JSON 字段数：8
intent='tool'  response_mode='run_tool'

-- 第4层：validated TaskPlan --
── 路由信息 ────────────────────────────
  intent        : tool
  response_mode : run_tool
  tool_name     : get_datetime
  ...

摘要: intent=tool | mode=run_tool | confidence=0.92 | steps=3
```

---

## 6. 核心代码讲解

### 6.1 clean_model_output()：清洗层

```python
def clean_model_output(text: str) -> str:
    text = text.strip()
    text = text.replace("\u201c", '"').replace("\u201d", '"')  # 全角引号
    text = text.replace("\uff1a", ":").replace("\uff0c", ",")  # 全角冒号逗号
    return text
```

**防御的问题**：中文输入法下，模型偶尔会输出全角引号（`"`）包裹 JSON key，导致 `json.loads` 失败。清洗层把这类噪音去掉，让后续层专注于核心问题。

### 6.2 extract_json_object()：提取层

```python
def extract_json_object(text: str) -> str:
    cleaned = clean_model_output(text)
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned).strip()
        cleaned = re.sub(r"\s*```$", "", cleaned).strip()
    match = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if not match:
        raise ValueError(f"在模型输出中找不到 JSON 对象。原始文本：{text[:200]!r}")
    return match.group(0)
```

**防御的两种情况**：
1. Markdown 代码块包装（` ```json ... ``` `）
2. JSON 前后有解释文字

**为什么不直接 `json.loads(answer)`**：`json.loads` 的报错是 `JSONDecodeError`，掩盖了"根本没有找到 JSON"和"找到了但语法错"这两种完全不同的原因。分开之后，可以给修复模型更精确的反馈。

### 6.3 validate_required_fields() + validate_enum_fields() + validate_field_constraints()

校验层分三个独立函数的原因：

```
validate_required_fields()  <- "有没有这个字段"
        ↓
validate_enum_fields()      <- "字段的值在不在允许范围"
        ↓
validate_field_constraints() <- "字段组合是否业务上成立"
```

**关键约束**（`validate_field_constraints`）：

```python
if mode == "run_tool" and not payload.get("tool_name"):
    raise ValueError("response_mode=run_tool 时必须提供非空的 tool_name")

if mode == "ask_user" and not payload.get("ask_back"):
    raise ValueError("response_mode=ask_user 时必须提供非空的 ask_back")
```

这类错误不是"JSON 格式坏了"，而是"字段组合不成立"。只有业务校验层才能发现它，`json.loads` 完全不知道。

### 6.4 build_repair_messages()：修复重试

```python
def build_repair_messages(user_request, previous_output, error_message, system_prompt):
    return [
        {"role": "system",    "content": system_prompt},
        {"role": "user",      "content": f"用户请求：{user_request}"},
        {"role": "assistant", "content": previous_output},     # 上次输出
        {"role": "user",      "content":
            "你上一次输出的 JSON 不符合要求，需要修复。\n"
            f"错误原因：{error_message}\n\n"
            "请仔细阅读上面的 schema 约束，只输出修正后的 JSON，不要解释。"
        },
    ]
```

**为什么不直接重发初始请求**：  
把错误原因（`error_message`）和上次输出（`previous_output`）一起发给模型，模型才能"知道自己哪里错了"，针对性修复。盲目重试相当于对着模型大喊"再来一次"，不告诉它犯了什么错——成功率没有实质提升。

---

## 7. 关键配置项怎么起作用

| 配置项 | 默认值 | 作用 |
|--------|--------|------|
| `VALID_INTENTS` | `{answer, tool, write_note, clarify}` | intent 字段的合法枚举，路由判断依赖这个集合 |
| `VALID_RESPONSE_MODES` | `{direct, run_tool, ask_user}` | response_mode 的合法枚举 |
| `repair_attempts` | `1` | 允许修复重试的次数（`0` 表示不修复直接报错） |
| `confidence` 范围 | `0.0 - 1.0` | 低于某个阈值可触发人工确认（外层逻辑决定）|
| `steps` 范围 | `2-5 条` | 太少说明没有实质规划；太多说明粒度过细 |

**调整 `repair_attempts=0`**：关闭修复，每次失败直接抛异常——适合用于评测模型的首次成功率。

**调整 `confidence` 阈值**：在 `StructuredPlanner.generate()` 的调用方做判断，`plan.confidence < 0.7` 时触发人工确认或追问。

---

## 8. 为什么这么设计

### 8.1 为什么四层不能合并

提取层、解析层、校验层分开的核心原因：**每层的失败需要不同的修复策略**。

- 提取层失败 → 模型可能没遵守"只输出 JSON"的指令，修复提示应强调格式
- 解析层失败 → 模型输出了语法错误的 JSON，修复提示应指向具体位置
- 校验层（枚举）失败 → 模型用了不在允许列表的值，修复提示应列出合法选项
- 校验层（约束）失败 → 字段组合不成立，修复提示应说明哪两个字段冲突

如果混在一起，捕获到异常只知道"出错了"，不知道"哪种错"，修复提示会很模糊。

### 8.2 为什么 TaskPlan 用 dataclass 而不是 dict

| 特性 | dict | TaskPlan dataclass |
|------|------|--------------------|
| 字段是否固定 | 任意增减 | 固定，接收方可以信任 |
| 类型提示 | 无 | 有（IDE 自动补全） |
| 防止拼写错误 | 无 | `plan.tool_naem` 直接报错 |
| 后续路由代码 | 需要 `.get("field")` 防御 | 直接 `plan.field` |

`TaskPlan` 是"从 AI 到程序"的边界。越过这个边界，程序可以完全信任字段存在且合法，不需要再加防御。

### 8.3 为什么这节课是 LangGraph 的前置课

LangGraph 里你会写：

```python
class AgentState(TypedDict):
    user_goal: str
    intent: str
    response_mode: str
    ...
```

这和 `TaskPlan` 是同一件事：**定义状态 schema，让每个节点只处理它关心的字段**。

Unit 7 手写一遍，是为了让你在用 LangGraph 时真正理解这套机制在干什么，而不只是复制粘贴框架代码。

---

## 9. 新手最容易踩的坑

### 坑 1：以为"要求输出 JSON"就够了

```python
response = client.chat.completions.create(...)
plan_dict = json.loads(response.choices[0].message.content)  # 直接 loads
```

这会因为模型加了 Markdown 包装、前缀文字而频繁 `JSONDecodeError`。

正确做法：先调 `extract_json_object()`，再 `json.loads()`。

### 坑 2：`json.loads` 成功就认为系统状态可信

```python
payload = json.loads(json_text)
plan = TaskPlan(**payload)  # 直接构造，不校验
```

`json.loads` 只保证 JSON 语法正确，不保证字段齐全、枚举合法、业务约束成立。这样构造出来的 `TaskPlan` 可能 `tool_name=None` 但 `response_mode="run_tool"`，后续代码读取时静默失败。

### 坑 3：修复重试只是盲目重发

```python
# 错误做法
try:
    return parse(raw)
except ValueError:
    raw = call_llm(messages)  # 再发一次初始请求
    return parse(raw)
```

这相当于没有给模型任何反馈就让它再试一次，成功率不会实质提升。

正确做法：把具体错误原因传给 `build_repair_messages()`，让模型知道错在哪里。

### 坑 4：把 schema 写得太宽泛

```python
# 错误做法：只规定 intent 是 string
"intent": {"type": "string"}

# 正确做法：明确枚举合法值
"intent": {"type": "string", "enum": ["answer", "tool", "write_note", "clarify"]}
```

宽泛的 schema 让模型可以输出任何东西，校验层放行之后程序路由会静默失败。

---

## 10. 学完这一课后你应该能回答

1. 为什么"要求模型输出 JSON"只完成了四步里的第一步？
2. 提取层、解析层、校验层各防御什么类型的错误？
3. `json.loads` 成功之后还需要做什么才能信任这个 payload？
4. `build_repair_messages` 和直接重发请求的区别是什么？
5. `TaskPlan` dataclass 和普通 dict 的区别，在后续代码里体现在哪里？
6. `VALID_INTENTS` 是 frozenset 而不是 list，为什么？

---

## 11. 下一步学什么

- **Unit 8**（日志、评测）：有了稳定的 `TaskPlan`，才能系统地评测"规划准确率"——哪些请求触发了修复，修复后是否成功，哪类请求最容易失败
- **Phase 2 / Unit 11**（LangGraph）：`TaskPlan` 的字段就是最简单的 `AgentState`，`intent` 和 `response_mode` 对应 conditional edge 的路由 key
- **Phase 2 / Unit 14**（RAG Agent）：结构化输出在 RAG 场景里用于决定"检索还是直接回答"，是 retrieval router 的核心

---

## 12. 测试数据与离线验证

### 离线验证（不需要 API Key）

```powershell
cd C:\path\to\agent-foundry
.venv-course\Scripts\python.exe -m pytest tests/phase1/test_phase1_foundations_offline.py::Unit7Tests -v
```

覆盖的行为：

| 测试名 | 验证内容 |
|--------|----------|
| `test_planner_cases_loading` | planner_cases.json 结构完整性 |
| `test_planner_cases_missing_keys` | 缺字段时抛 ValueError |
| `test_clean_model_output` | 全角引号/冒号替换 |
| `test_extract_json_from_markdown` | 去掉 Markdown 包装 |
| `test_extract_json_with_prefix` | 跳过前缀文字 |
| `test_extract_no_json_raises` | 无 JSON 时报错 |
| `test_parse_json_payload_valid` | 正常解析 |
| `test_parse_json_payload_invalid_syntax` | JSON 语法错误报错 |
| `test_validate_valid_payloads` | 所有合法 payload 通过 |
| `test_validate_invalid_payloads` | 每种非法 payload 按预期失败 |
| `test_validate_run_tool_without_tool_name` | 业务约束：run_tool 无工具名 |
| `test_validate_ask_user_without_ask_back` | 业务约束：ask_user 无追问 |
| `test_build_plan_messages_structure` | 规划请求 messages 结构 |
| `test_build_repair_messages_structure` | 修复请求包含 4 条消息且含错误原因 |
| `test_render_task_plan` | 渲染输出包含关键字段 |
| `test_task_plan_roundtrip` | to_dict → from_dict 内容不变 |
| `test_schema_enum_consistency` | schema enum 与 VALID_INTENTS 一致 |

### 数据文件（planner_cases.json）

- `cases[0-3]`：4 个 demo 场景（run_tool / ask_user / write_note / direct）
- `valid_payloads[0-2]`：3 个合法 payload（正向测试）
- `invalid_payloads[0-5]`：6 个非法 payload，覆盖所有业务约束
- `repair_cases[0-2]`：3 种 repair 场景（Markdown / 前缀 / 无 JSON）
- `teaching_notes`：4 条原理说明
