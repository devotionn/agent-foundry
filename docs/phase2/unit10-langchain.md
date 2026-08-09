# Unit 10 — LangChain 抽象与 LCEL 管道

> **阶段**：Phase 2 / Unit 10（Phase 2 开局）  
> **项目目录**：`projects/phase2-agent-core/unit10-langchain/`  
> **核心技术**：LCEL 管道（`|`）、PromptTemplate、OutputParser、契约校验  
> **前置**：Phase 1（Unit 1～9）全部完成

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

Phase 1 你手写了所有东西：拼 prompt 字符串、调 API、清洗 JSON、写工具循环。

Phase 2 的第一课不是说"丢掉那些手写代码去学 LangChain API"——正好相反：

> **先建立映射关系**：你手写的每一层，LangChain 里都有一个名字。

这节课做两件事：

1. **`lcel_migration.py`** — 把 Phase 1 的手写逻辑和 LangChain 框架概念一一对照，让你看清楚"我已经会的东西，在框架里叫什么"
2. **`structured_chain_lab.py`** — 把结构化输出的核心防御层（JSON 提取 + 契约校验）独立出来演示，让你真正理解为什么 Parser 之后还需要字段验证

**重要提醒：这两个脚本没有 `import langchain`。**

这是有意为之的设计——先把概念搞清楚，不让框架安装问题干扰学习。本单元现在额外提供 `langchain_runtime_demo.py` 作为真实框架最小实验；Unit 14 再把这些能力收束成综合项目。

---

## 2. 先建立整体认知

### LangChain 是什么

一句大白话：**LangChain 是专门为 LLM 应用设计的"积木套件"**。它把你已经手写过的三个动作，变成了**可以用管道符 `|` 串联的标准零件**：

```
你手写的：拼字符串 → 调模型 → 清洗 JSON
LangChain：PromptTemplate | ChatModel | OutputParser
```

它不是替你发明新东西，而是给已有的东西一个**统一接口**（叫做 `Runnable`），让所有零件都能用 `|` 连起来。

### 核心概念三兄弟

```
PromptTemplate         ← 模板化的 prompt，变量用 {variable} 占位
ChatModel              ← 模型调用层，invoke() / stream() / batch()
OutputParser           ← 把模型原始文本转成 Python 对象（字符串/JSON/Pydantic）
```

用管道符 `|` 把它们串起来，就叫做 **LCEL（LangChain Expression Language）链**：

```python
chain = prompt_template | chat_model | output_parser
result = chain.invoke({"topic": "Python"})
```

### 最关键的比较

| Phase 1 你手写的                      | LangChain 框架版                                     |
| ------------------------------------- | ---------------------------------------------------- |
| `f"你是{role}，请解释{topic}"`        | `PromptTemplate.from_template(...)`                  |
| `client.chat.completions.create(...)` | `ChatOpenAI.invoke(messages)`                        |
| `json.loads(result.strip())`          | `JsonOutputParser()`                                 |
| 手写 for 循环决定调用顺序             | `component_a \| component_b \| component_c`          |
| `print(f"[DEBUG] step={i}")`          | Runnable 链路分段观察（`.with_config(callbacks=...)` |

---

## 3. 数据是怎么流动的

### LCEL 完整数据流

```
输入字典 {"topic": "Python", "task": "解释 GIL"}
         │
         ▼
  PromptTemplate.invoke(variables)
         │ 渲染成 ChatMessage 列表
         │ [SystemMessage("你是导师"), HumanMessage("请解释 GIL")]
         ▼
  ChatModel.invoke(messages)
         │ HTTP 请求 → DashScope API → 流式/同步响应
         │ AIMessage(content="GIL 是...")
         ▼
  OutputParser.invoke(ai_message)
         │
         ├─ StrOutputParser  → 直接拿文本：    "GIL 是..."
         ├─ JsonOutputParser → json.loads：     {"concept": "...", ...}
         └─ PydanticOutputParser → 字段校验：  StudyCard(concept="...")
         │
         ▼
  Python 对象，可以直接用
```

### 本节代码的数据流（没有真实 LLM 调用，但数据流程完全一样）

````
prompt_cases.json  ────► render_handwritten_prompt()  ────► 控制台打印
                                                              LCEL 阶段列表

parser_cases.json  ────► extract_json_object()         ────► 干净 JSON 字符串
                         （清洗 ``` 代码块）                    │
                                         ────► json.loads() ──► dict
                                                              │
                                         ────► validate_study_card() ──► ✓/✗
````

---

## 4. Windows 环境准备

```powershell
# 进入项目根目录
cd C:\path\to\agent-foundry

# 激活虚拟环境
.\.venv-course\Scripts\Activate.ps1

# 安装 Phase 2 所需包（如果还没装）
python -m pip install -c requirements/course-constraints.txt -r requirements/phase2.txt

# 或者直接安装全量依赖
python -m pip install -c requirements/course-constraints.txt -r requirements.txt

# 验证安装
python -c "import langchain; print(langchain.__version__)"
python -c "from langchain_core.prompts import ChatPromptTemplate; print('OK')"
```

**注意**：本节的两个脚本本身不需要 LangChain，`pip install` 是为后面的单元准备的。

`.env` 配置（继续沿用 Phase 1 的）：

```
DASHSCOPE_API_KEY=sk-xxxxxxxxxxxxxxxxxxxxxxxx
BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
DEFAULT_MODEL=qwen-plus
```

---

## 5. Linux 生产认知

```bash
# 激活虚拟环境
source .venv-course/bin/activate

# 安装
python -m pip install -c requirements/course-constraints.txt -r requirements.txt

# 验证
python -c "import langchain; print(langchain.__version__)"
```

**生产环境与本地的关键差异：**

| 维度         | 本节教学写法                 | 生产实践                                      |
| ------------ | ---------------------------- | --------------------------------------------- |
| 模型调用     | 无真实调用（教学脚本）       | `langchain-openai` 对接真实 API               |
| 重试机制     | 无                           | `ChatOpenAI(max_retries=3)`                   |
| 回调追踪     | 无                           | LangSmith / 自定义 CallbackHandler            |
| OutputParser | 自己手写提取函数             | `JsonOutputParser` / `PydanticOutputParser`   |
| 契约校验     | 手写 `validate_study_card()` | `Pydantic BaseModel` + `PydanticOutputParser` |
| 链路观察     | `print()`                    | `.with_config(run_name=...)` + 日志           |

> 本节手写的 `extract_json_object()` + `validate_study_card()` 在生产里由 `JsonOutputParser` + Pydantic 替代，但**逻辑完全一样**——先提取 JSON，再验证字段。理解了手写版，框架版一眼就懂。

---

## 6. 项目文件说明

```
unit10-langchain/
├── unit10_shared.py           ← ★ 共享纯逻辑层（所有可测函数的唯一来源）
├── lcel_migration.py          ← 概念映射演示（uses unit10_shared）
├── structured_chain_lab.py    ← JSON 提取 + 契约校验演示（uses unit10_shared）
├── langchain_runtime_demo.py  ← 使用 langchain_core 的真实 LCEL 链路（离线）
├── lcel_real_demo.py          ← 4 个真实 API 调用演示（需要 API Key）
└── data/
    ├── prompt_cases.json    ← 5 个 Prompt 演示案例（LCEL / OutputParser / ChatPromptTemplate / RunnableParallel / stream）
    ├── parser_cases.json    ← 6 个解析案例（有效 / 缺字段 / 无代码围栏 / 无JSON边界 / 语法错误 / 额外字段）
    └── runtime_cases.json   ← 3 个离线框架 demo 案例
```

**三轨架构（Unit 10 的设计核心）：**

| 轨道                  | 文件                        | 依赖 LangChain？     | 依赖 API Key？ |
| --------------------- | --------------------------- | -------------------- | -------------- |
| 概念轨（Track 1）     | `lcel_migration.py`         | 否                   | 否             |
| 离线框架轨（Track 2） | `langchain_runtime_demo.py` | 是（langchain_core） | 否             |
| 真实链路轨（Track 3） | `lcel_real_demo.py`         | 是                   | 是             |

所有三个轨道的业务逻辑都来自 `unit10_shared.py`，保证概念一致性。

**学习路线建议：**

| 阶段  | 运行哪个文件                | 目标                                             |
| ----- | --------------------------- | ------------------------------------------------ |
| 第1步 | `lcel_migration.py`         | 建立 Phase1 到框架的概念映射                     |
| 第2步 | `structured_chain_lab.py`   | 理解 JSON 两层防御                               |
| 第3步 | `langchain_runtime_demo.py` | 看真实 LangChain 组件拼起来的效果（无 API Key）  |
| 第4步 | `lcel_real_demo.py`         | 端到端调用真实 API，感受框架价值（需要 API Key） |

**共享工具（`projects/phase2-agent-core/shared/`）：**

| 文件                  | 作用                                                                              |
| --------------------- | --------------------------------------------------------------------------------- |
| `data_utils.py`       | `load_json()` — 加载 JSON 数组文件；`read_source_documents()` — 读取 .md 文件目录 |
| `local_embeddings.py` | `LocalEmbeddings` — 基于词频的离线相似度（Unit 12/13 RAG 用），本节不涉及         |

**为什么这两个脚本没有 `import langchain`？**

故意的。如果脚本直接跑真实 LangChain 链路，初学者会盯着"为什么输出这个"而不是理解概念映射。先理解数据流和概念，下一步才能正确使用框架。第 14 节给出真实 LangChain 代码。

---

## 7. 先跑最小结果

**先跑，再理解代码。**

```powershell
cd C:\path\to\agent-foundry
.\.venv-course\Scripts\Activate.ps1

# 脚本1：LCEL 映射演示
python projects/phase2-agent-core/unit10-langchain/lcel_migration.py
```

**预期输出：**

```
Unit 10 / LCEL 迁移示例
====================================================
【Phase 1 手写版 → LangChain 框架版 映射表】

  手写：手写字符串拼接
   框架：PromptTemplate / ChatPromptTemplate

  手写：自己决定下一步调用谁
   框架：Runnable 管道

  手写：手写 JSON 清洗
   框架：OutputParser

  手写：自己记日志看中间态
   框架：Runnable 链路分段观察

【Prompt 案例演示】
----------------------------------------------------
主题：LangChain LCEL
手写 Prompt 渲染结果：
系统：你是一位刚学完 Phase 1 的学习者导师，...
对应 LCEL 链路：PromptTemplate | ChatModel | OutputParser | Structured Object
说明：Phase 1 已经会手写这些步骤，Phase 2 需要建立手写版到框架版的映射。
...
```

```powershell
# 脚本2：结构化契约演示
python projects/phase2-agent-core/unit10-langchain/structured_chain_lab.py
```

**预期输出：**

````
Unit 10 / 结构化链路示例
====================================================
契约 Prompt（LLM 必须输出这 5 个字段）：
  你必须输出一个 JSON 对象，字段包括：...

----------------------------------------------------
案例：study_card_valid
原始输出（前100字）：```json...
✓ JSON 提取成功：{"concept":"LCEL",...
✓ 契约校验通过 — 字段完整，可安全使用

----------------------------------------------------
案例：study_card_invalid
原始输出（前100字）：{"concept":"LCEL","why_it_exists":"只有两个字段"}...
✓ JSON 提取成功：{"concept":"LCEL",...
✗ 契约校验失败：缺少字段: ['langchain_version', 'phase1_handwritten_version', 'pitfall']
````

两个脚本都正常运行，没有报错（`study_card_invalid` 案例的契约校验失败是**预期行为**，不是 bug），说明环境正常。

---

## 8. 安装与运行

```powershell
# 完整流程
cd C:\path\to\agent-foundry
.\.venv-course\Scripts\Activate.ps1

# 安装所有依赖（包括 LangChain 系列）
python -m pip install -c requirements/course-constraints.txt -r requirements.txt

# 运行两个教学脚本
python projects/phase2-agent-core/unit10-langchain/lcel_migration.py
python projects/phase2-agent-core/unit10-langchain/structured_chain_lab.py
```

如果 `pip install` 很慢，可以换国内镜像：

```powershell
python -m pip install -c requirements/course-constraints.txt -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
```

---

## 9. 核心代码讲解

### 9.1 lcel_migration.py

**整体结构：**

```python
load_prompt_cases()           # 从 data/prompt_cases.json 加载案例
render_handwritten_prompt()   # 模拟"Phase 1 手写拼接 prompt"的方式
lcel_mapping_table()          # 返回静态映射表（手写版 → 框架版）
build_chain_debug_view()      # 组合以上，返回"链路视图"字典
run_demo()                    # 主函数：打印映射表 + 每个案例的视图
```

**`render_handwritten_prompt()` — 这其实就是 `PromptTemplate`**

```python
def render_handwritten_prompt(case: dict[str, str]) -> str:
    return (
        f"系统：你是一位{case['audience']}导师，回答风格要求：{case['style']}。\n"
        f"用户：请围绕"{case['topic']}"完成任务：{case['goal']}。"
    )
```

这个函数在手动做 `PromptTemplate` 的事：把 `{audience}`、`{style}`、`{topic}`、`{goal}` 四个变量填入模板字符串。

LangChain 里的等价写法：

```python
from langchain_core.prompts import ChatPromptTemplate

template = ChatPromptTemplate.from_messages([
    ("system", "你是一位{audience}导师，回答风格要求：{style}。"),
    ("human", "请围绕"{topic}"完成任务：{goal}。"),
])
rendered = template.invoke(case)   # 传入 dict，同样的效果
```

区别：LangChain 版给你类型安全、可检查缺少哪些变量、可序列化。

**`build_chain_debug_view()` — 链路可视化**

```python
def build_chain_debug_view(case: dict[str, str]) -> dict[str, object]:
    prompt = render_handwritten_prompt(case)
    return {
        "input": case,
        "prompt": prompt,
        "stages": ["PromptTemplate", "ChatModel", "OutputParser", "Structured Object"],
        "why_now": "Phase 1 已经会手写这些步骤...",
    }
```

这里的 `stages` 列表就是一条 LCEL 链的阶段名。真实 LCEL 是：

```python
chain = prompt_template | chat_model | output_parser
# chain 内部的执行阶段就是这里的 stages 列表
```

### 9.2 structured_chain_lab.py

**整体结构：**

```python
REQUIRED_KEYS                   # 契约要求的 5 个字段名（常量集合）
load_parser_cases()             # 从 data/parser_cases.json 加载案例
extract_json_object()           # 第一层防御：strip Markdown，提取 {…}
validate_study_card()           # 第二层防御：检查字段是否完整且非空
build_contract_prompt()         # 生成"要求 LLM 输出 5 个字段"的 prompt
run_demo()                      # 主函数：演示两层防御的通过/失败
```

**`extract_json_object()` — 为什么 LLM 输出需要清洗**

LLM 非常喜欢把 JSON 包在 Markdown 代码块里：

````
原始输出：
```json
{"concept": "LCEL", ...}
````

但你需要的是：
{"concept": "LCEL", ...}

````

这个函数就是做清洗：

```python
def extract_json_object(raw_text: str) -> str:
    text = raw_text.strip()

    # 1. 去掉 ```json ... ``` 包裹
    if text.startswith("```"):
        lines = text.splitlines()
        if lines[0].startswith("```"):
            lines = lines[1:]       # 去掉第一行 ```json
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]      # 去掉最后一行 ```
        text = "\n".join(lines).strip()

    # 2. 定位 { 和最后一个 }
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise ValueError("未找到合法 JSON 对象边界")
    return text[start : end + 1]   # 只返回 {…} 范围
````

**为什么 `rfind("}")`（从后往前找）而不是 `find("}")`？**
LLM 有时候在 JSON 尾部加一句解释文字，最后一个 `}` 才是 JSON 的真正结尾。用 `rfind` 更健壮。

**`REQUIRED_KEYS` — 契约的核心**

```python
REQUIRED_KEYS = {
    "concept",
    "why_it_exists",
    "phase1_handwritten_version",
    "langchain_version",
    "pitfall",
}
```

这 5 个字段是这节课的"知识卡片"模板——每个 LangChain 概念都必须能填出这 5 个字段，你才算真正理解了它。

`validate_study_card()` 检查两件事：

1. **字段是否都存在**（`missing = REQUIRED_KEYS - payload.keys()`）
2. **字段值是否是非空字符串**（非空 str，不能是 `""` 也不能是 `None`）

**两层防御的意义：**

```
LLM 原始输出
    │
    ▼  ← 第一层：extract_json_object()
    │    问题：格式乱（有代码块 / 有前缀文字 / JSON 不完整）
    │    后果：json.loads 抛 JSONDecodeError
    │
    ▼  ← 第二层：validate_study_card()
    │    问题：JSON 合法，但字段缺失 / 为空字符串
    │    后果：你的代码读 payload["pitfall"] 抛 KeyError
    │
    ▼
  安全可用的 Python dict
```

用一个生活化类比：第一层是看快递外包装有没有破损，第二层是打开包装检查货物是否齐全。两层都要做，缺一不可。

---

## 10. 关键数据 / 配置讲解

### 10.1 `data/prompt_cases.json`

现有 5 个案例，覆盖本节所有核心概念：

| case 主题          | 目标受众                             | 教学点             |
| ------------------ | ------------------------------------ | ------------------ |
| LangChain LCEL     | 刚学完 Phase 1 的学习者              | 迁移动机           |
| OutputParser       | 初学者                               | 解析层责任分离     |
| ChatPromptTemplate | 用过 f-string 的 Python 开发者       | 模板 vs 字符串拼接 |
| RunnableParallel   | 学过 asyncio.gather 的 Python 开发者 | 并行声明式写法     |
| stream() 流式输出  | 用过 SDK stream=True 的学习者        | 流式一致性         |

每个案例包含 4 个字段：`topic`、`audience`、`style`、`goal`，对应 `ChatPromptTemplate` 的 4 个模板变量。

### 10.2 `data/parser_cases.json`

现有 6 个案例，覆盖解析层的所有失败模式：

| case_id                             | expect_valid | 教学点                                            |
| ----------------------------------- | ------------ | ------------------------------------------------- |
| `study_card_valid`                  | ✅ true      | Markdown 围栏 → extract → validate 成功           |
| `study_card_invalid_missing_fields` | ❌ false     | JSON 合法但字段缺失 → validate 失败               |
| `study_card_markdown_no_fence`      | ✅ true      | 无围栏的 JSON 被正确定位                          |
| `study_card_no_json_boundary`       | ❌ false     | 纯文字，`extract_json_object` 抛 ValueError       |
| `study_card_json_syntax_error`      | ❌ false     | JSON 语法错误，`parse_json_payload` 抛 ValueError |
| `study_card_extra_fields_valid`     | ✅ true      | 额外字段不影响校验，只检查必填字段                |

这些案例直接对应 `test_phase2_offline.py` 的 Unit10Tests 测试。

### 10.3 环境变量（沿用 Phase 1 配置）

| 变量                | 作用               | 本节是否必须              |
| ------------------- | ------------------ | ------------------------- |
| `DASHSCOPE_API_KEY` | DashScope API 密钥 | 否（本节无实际 API 调用） |
| `BASE_URL`          | API 端点           | 否                        |
| `DEFAULT_MODEL`     | 模型名称           | 否                        |

本节两个脚本完全离线运行，不需要网络和 API Key。

---

## 11. 关键概念速览

| 概念                   | 一句话                                              | 对应 Phase 1 手写版                                |
| ---------------------- | --------------------------------------------------- | -------------------------------------------------- |
| **LCEL**               | 用 `\|` 把 Runnable 组件串成管道                    | 你手写的 `f() → g() → h()` 调用链                  |
| **Runnable**           | 凡是实现了 `.invoke()/.stream()/.batch()` 的组件    | 你手写的每个函数                                   |
| **PromptTemplate**     | 带变量占位符的 prompt 模板                          | `f"你是{role}，执行{task}"`                        |
| **ChatPromptTemplate** | 多角色版 PromptTemplate（system + human + ai 消息） | `[{"role":"system",...},{"role":"user",...}]`      |
| **OutputParser**       | 把 AIMessage 转成 Python 对象                       | 你手写的 `json.loads()` + 后处理                   |
| **StrOutputParser**    | 只取文本内容（`.content`）                          | `response.choices[0].message.content`              |
| **JsonOutputParser**   | 解析 JSON，兼容代码块包裹                           | `extract_json_object()` + `json.loads()`           |
| **bind()**             | 给模型绑定固定参数（temperature、max_tokens…）      | `client.create(..., temperature=0.1)` 里的固定参数 |
| **契约校验**           | 业务字段检查，在 Parser 之后                        | `validate_study_card()`                            |

**bind() vs template 变量的区别（最容易踩的坑）：**

```python
# PromptTemplate 变量 → 每次调用可以不同，由输入 dict 决定
template = ChatPromptTemplate.from_template("请解释 {concept}")
chain = template | model
chain.invoke({"concept": "LCEL"})   # ← {concept} 从这里注入

# bind() → 绑定给模型本身的固定参数，和 prompt 变量无关
model_with_temp = model.bind(temperature=0.1, max_tokens=512)
chain = template | model_with_temp
# 调用时不需要传 temperature，它已经绑死了
```

新手常见误解：以为 `model.bind(topic="Python")` 能注入 prompt 变量。**不行**，`bind()` 只能给模型传 API 参数，prompt 变量只能通过 `invoke({"topic": "Python"})` 注入。

---

## 12. 为什么这么设计

**Q: 为什么两个脚本都没有 `import langchain`？**

A: 这是教学优先的设计决策。Unit 10 的目标是建立概念映射，不是跑通 LangChain 实例。如果脚本直接调用真实 LangChain API：

- 新手会被"安装报错 / 版本不匹配 / API Token 无效"等环境问题卡住
- 注意力会转移到"为什么 API 不通"而不是"LCEL 是什么"
- 概念和环境问题混在一起更难排查

做法：用 Python 手写函数演示**等价逻辑**，让新手先理解数据流，然后在第 14 节看真实 LangChain 代码时能够一下子认出来："哦！这就是那个映射表说的那一层！"

**Q: 为什么 `extract_json_object()` 和 `validate_study_card()` 要分成两个函数？**

A: 两个函数对应两种不同的失败原因：

- `extract_json_object` 失败 = **format 格式问题**（LLM 加了代码块/加了多余文字）
- `validate_study_card` 失败 = **content 内容问题**（字段缺失/字段为空字符串）

分开的好处：出错时一眼知道是哪一层出问题，排查更清晰。如果合并成一个函数，format 错误和 content 错误的报错信息会混在一起。

**Q: 为什么 `REQUIRED_KEYS` 用 `set` 而不是 `list`？**

A: `missing = REQUIRED_KEYS - payload.keys()` 这个集合差运算是核心操作。用 `set` 时可以直接用 `-` 运算符求差集，用 `list` 的话要写 `[k for k in REQUIRED_KEYS if k not in payload]`，啰嗦且慢。`frozenset` 则更进一步：不可变，表达"这是一个固定契约，不该被随意改动"的语义。

---

## 13. 本地学习写法 vs Linux 生产写法

| 场景        | 本地学习（本节）                            | 生产推荐                                               |
| ----------- | ------------------------------------------- | ------------------------------------------------------ |
| Prompt 模板 | `render_handwritten_prompt()` 手写 f-string | `ChatPromptTemplate.from_messages(...)`                |
| 模型调用    | 无（教学演示）                              | `ChatOpenAI(model=..., base_url=..., api_key=...)`     |
| JSON 提取   | 手写 `extract_json_object()`                | `JsonOutputParser()`                                   |
| 字段校验    | 手写 `validate_study_card()`                | `pydantic.BaseModel` + `PydanticOutputParser`          |
| 整体链路    | 独立函数调用                                | `chain = prompt \| model \| parser; chain.invoke(...)` |
| 错误处理    | `try/except` 打印                           | `chain.with_fallbacks([fallback_chain])`               |
| 日志追踪    | `print()`                                   | LangSmith / `callbacks=[LoggingCallbackHandler()]`     |

---

## 14. 最小可运行完整示例

这是一段**真实的 LangChain LCEL 代码**，可以单独放到 unit10 目录下运行（需要 `.env` 配置好）：

```python
# test_real_chain.py（放在 unit10-langchain/ 目录下运行）
from __future__ import annotations

import json
import os
from pathlib import Path

from dotenv import load_dotenv
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI

load_dotenv(dotenv_path=Path(__file__).parents[3] / ".env")

# 1. PromptTemplate：模板化 prompt，{concept} 是变量
prompt = ChatPromptTemplate.from_messages([
    ("system", "你是一位 AI Agent 导师，回答简洁清晰，不超过 3 句话。"),
    ("human",  "用一句话解释：{concept} 是什么，以及它解决了什么问题。"),
])

# 2. ChatModel：调用 DashScope
model = ChatOpenAI(
    model=os.getenv("DEFAULT_MODEL", "qwen-plus"),
    base_url=os.getenv("BASE_URL") or "https://dashscope.aliyuncs.com/compatible-mode/v1",
    api_key=os.getenv("DASHSCOPE_API_KEY"),
    temperature=0.1,
)

# 3. OutputParser：只取文本
parser = StrOutputParser()

# 4. LCEL 链：三个组件用 | 串联
chain = prompt | model | parser

# 5. 调用
for concept in ["LCEL", "PromptTemplate", "OutputParser"]:
    result = chain.invoke({"concept": concept})
    print(f"{concept}：{result}\n")
```

```powershell
cd projects\phase2-agent-core\unit10-langchain
python test_real_chain.py
```

**预期输出（流式文字，内容因模型而异）：**

```
LCEL：LCEL 是 LangChain Expression Language 的缩写，用 | 管道符把
      PromptTemplate、ChatModel、OutputParser 串联成链，解决了手写调用链
      代码重复且难以扩展的问题。

PromptTemplate：...

OutputParser：...
```

---

## 15. 新手检查清单

完成本节后，确认以下所有项：

- [ ] `python lcel_migration.py` 能看到映射表和 Prompt 案例输出
- [ ] `python structured_chain_lab.py` 能看到 `study_card_valid` 通过 + `study_card_invalid` 失败
- [ ] 能解释 PromptTemplate / ChatModel / OutputParser 对应 Phase 1 的哪一行代码
- [ ] 知道 `bind()` 只能给模型传 API 参数，不能注入 prompt 变量
- [ ] 知道 `extract_json_object()` 和 `validate_study_card()` 是两层独立防御，各管一种错误
- [ ] 知道 `study_card_invalid` 校验失败是预期行为，不是 bug
- [ ] 能解释为什么这两个脚本没有 `import langchain`（教学设计）
- [ ] 看完第 14 节的真实 LCEL 代码，能在脑海里匹配到本节映射表的每一行

---

## 16. 常见问题与排错

### 问题1：运行报 `ModuleNotFoundError: No module named 'shared'`

```powershell
# 必须从项目根目录运行，不能 cd 进 unit10 目录再跑
cd C:\path\to\agent-foundry
python projects/phase2-agent-core/unit10-langchain/lcel_migration.py
```

原因：`lcel_migration.py` 里有 `sys.path.insert(0, str(PHASE2_ROOT))` 把 `phase2-agent-core/` 加入 Python 路径，但这依赖相对路径计算正确，必须从项目根运行。

### 问题2：`pip install langchain` 安装了但 `import langchain_openai` 还是失败

LangChain 0.3.x 把包拆分了，`langchain` 本体不包含 OpenAI 集成：

```powershell
pip install langchain-openai   # OpenAI / DashScope 集成包
pip install langchain-core     # 核心抽象（Runnable 等），通常会作为依赖自动装
pip install langchain-community # 社区工具集成（Unit 12+ 用到）
```

### 问题3：`study_card_invalid` 案例没有看到 `✗ 契约校验失败`，而是直接 crash

检查 `structured_chain_lab.py` 的 `run_demo()` 是否正确调用了 `validate_study_card()`。旧版代码只调用了 `extract_json_object()` 而没有调用 `validate_study_card()`——这是已修复的 bug，请确认你用的是最新版代码。

### 问题4：安装 `langchain>=0.3.0` 很慢，或者有版本冲突

```powershell
# 换清华镜像源
python -m pip install -c requirements/course-constraints.txt -r requirements/phase2.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

# 如果版本冲突，先看冲突详情
pip check
```

### 问题5：`extract_json_object` 正确提取了 JSON，但 `json.loads` 失败

LLM 有时会输出"伪 JSON"（key 没加引号、用单引号、中文引号等）：

```
# LLM 输出了这样的东西（Python dict 字面量，不是标准 JSON）
{concept: "LCEL", why_it_exists: "..."}
```

当前 `extract_json_object()` 不处理此情况，会导致 `json.JSONDecodeError`。生产里用 `JsonOutputParser` 或 `json5` 库可以处理这种情况。

### 常见报错速查

| 报错                                   | 原因                             | 解决                                 |
| -------------------------------------- | -------------------------------- | ------------------------------------ |
| `ModuleNotFoundError: shared`          | 不在项目根目录运行               | `cd C:\path\to\agent-foundry` 再运行   |
| `ValueError: 未找到合法 JSON 对象边界` | 输入既没有代码块也没有 `{`       | 检查 parser_cases.json 的 raw_output |
| `ValueError: 缺少字段:`                | LLM 输出字段不足                 | 预期行为（invalid 案例），不是 bug   |
| `ImportError: langchain_openai`        | langchain-openai 没装            | `pip install langchain-openai`       |
| `AuthenticationError: 401`             | base_url 指向 OpenAI 或 key 错误 | 检查 .env                            |

---

## 17. 下一步学习路径

Unit 10 学完后，你应该能回答：

- LCEL 的 `|` 管道符等价于什么手写代码？
- `bind()` 和 prompt 模板变量哪里不同？
- 为什么 OutputParser 不能替代契约校验（字段校验）？
- 哪三个组件合在一起构成最小 LCEL 链？

**Unit 11（LangGraph）预览：**

Unit 10 解决的是"线性链路的抽象"：A → B → C。但真实 Agent 需要：

- **条件分支**：根据工具结果决定下一步
- **循环**：Tool 调用多轮直到满足条件
- **状态管理**：在多个节点间共享和更新状态

这些 Unit 10 的线性管道搞不定，需要 **LangGraph**——把链路从"管道"升级为"有向图"。

```
Unit 10：A | B | C              ← 线性管道，简单任务
Unit 11：A → (条件) → B 或 C   ← 有向图，有分支/循环/状态的 Agent
```

## 18. 真实框架最小实验

### 18.1 `langchain_runtime_demo.py` — 离线 LCEL 组件实验（无需 API Key）

这个脚本直接使用 `langchain_core` 里的 `ChatPromptTemplate`、`RunnableLambda` 和 `JsonOutputParser` 组成一条真实 LCEL 链，验证你的 LangChain 包安装是否正确。

```powershell
cd C:\path\to\agent-foundry
python projects/phase2-agent-core/unit10-langchain/langchain_runtime_demo.py
```

**预期输出（节选）：**

```
Unit10 LangChain Runtime Demo
====================================================
[Demo 1] PromptTemplate 渲染
  输入变量：{'concept': 'LangChain LCEL', 'audience': '初学者'}
  渲染结果：请你用初学者能理解的语言解释：LangChain LCEL 是什么...

[Demo 2] LCEL 管道：template | fake_model | parser
  输出结果（Python dict）：{'concept': 'LCEL', 'answer': '...', ...}
```

这份脚本保持离线可运行，不依赖真实模型 API，但你看到的已经是标准 LangChain 组件如何被拼起来，而不再只是手写映射表。

---

### 18.2 `lcel_real_demo.py` — 4 个真实 API 调用演示（需要 API Key）★ 强烈推荐

**这是本节最重要的实战脚本。** 把前几步的概念落地成可调用 DashScope API 的 LCEL 链，每个 Demo 都包含 Phase1 手写版对比，帮你感受框架的真实价值。

**重要设计保证：`import lcel_real_demo` 不会因为缺少 API Key 报错。** 环境检查在 `main()` 里，不在模块级。这意味着可以在没有 API Key 的环境里对 `build_*` 函数做离线测试。

```powershell
cd C:\path\to\agent-foundry
# 确保 .env 里有 DASHSCOPE_API_KEY
python projects/phase2-agent-core/unit10-langchain/lcel_real_demo.py
```

**4 个演示内容：**

| Demo   | 演示什么               | 核心用法                                              |
| ------ | ---------------------- | ----------------------------------------------------- |
| Demo 1 | 最小 LCEL 链（invoke） | `ChatPromptTemplate \| ChatOpenAI \| StrOutputParser` |
| Demo 2 | 流式输出               | `chain.stream({...})` 逐 token 打印                   |
| Demo 3 | 并行链                 | `RunnableParallel` 同时执行两条子链                   |
| Demo 4 | 结构化输出 + 业务校验  | `JsonOutputParser` + `validate_study_card()`          |

每个 Demo 在输出后都会打印 Phase1 手写版对比，帮你建立认知迁移。

**预期输出（节选，内容因模型而异）：**

```
====================================================
Unit 10 / 真实 LCEL 链演示
（需要 DASHSCOPE_API_KEY，模型：qwen-plus）
====================================================

--- Demo 1: 最小 LCEL 链 ---
Phase1 手写版：手写 format_prompt() -> call_llm() -> response.content
LangChain版： ChatPromptTemplate | ChatOpenAI | StrOutputParser
[API 调用中...]
LangChain LCEL：LCEL 是 LangChain Expression Language 的缩写，
用 | 管道符把提示词模板、模型、输出解析器串联成链...

--- Demo 2: 流式输出 ---
[逐 token 打印]
L-A-N-G-C-H-A-I-N ...

--- Demo 3: 并行链 RunnableParallel ---
结论摘要：...
要点列表：...

--- Demo 4: 结构化输出 JsonOutputParser ---
{'concept': 'LangChain LCEL', 'one_line': '...', 'phase1_equivalent': '...'}

--- Demo 5: 分步调试 ---
Step 1 prompt: ...
Step 2 llm_output: ...
Step 3 parsed: ...
```

**Demo 5 解答了最常见的疑惑：**

> "Phase1 里 `call_llm()` + `json.loads()` 我已经会了，LCEL 到底好在哪？"

运行 Demo 5 逐步 invoke 时，你会清楚看到 LCEL 每个阶段的输入和输出是什么，这对 debug 和扩展链路至关重要。Phase1 手写版无法如此清晰地分层观察中间态。
