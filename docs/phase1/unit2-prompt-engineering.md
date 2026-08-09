# Phase 1 / Unit 2 — Prompt Engineering 实战

**阶段**：Phase 1 重建基础  
**项目代码**：[phase1-foundations/unit2-prompt-engineering](../../projects/phase1-foundations/unit2-prompt-engineering/)  
**前置单元**：[Unit 1 — LLM API 基础](unit1-llm-api.md)（会用 `client.chat.completions.create()` 和 `messages` 格式）

> **本单元双层目标**  
> **第一层（Windows 本地）**：掌握三大 Prompt 策略，能写出格式稳定、可复用的 Prompt。  
> **第二层（Linux 生产认知）**：理解 Prompt 在生产系统中的管理方式与质量保障要求。  
> 默认终端：**PowerShell**（VS Code 中按 `` Ctrl+` `` 打开）

---

## 目录

1. [这节课要做什么](#1-这节课要做什么)
2. [先建立整体认知](#2-先建立整体认知)
3. [Prompt 数据流：messages 是怎么变化的](#3-prompt-数据流messages-是怎么变化的)
4. [Windows 环境准备](#4-windows-环境准备)
5. [Linux 生产环境认知](#5-linux-生产环境认知)
6. [项目文件说明](#6-项目文件说明)
7. [先跑出最小结果（2 分钟路径）](#7-先跑出最小结果2-分钟路径)
8. [安装与运行](#8-安装与运行)
9. [核心代码逐段讲解](#9-核心代码逐段讲解)
10. [关键概念速览](#10-关键概念速览)
11. [为什么这么设计](#11-为什么这么设计)
12. [本地学习写法 vs Linux 生产写法](#12-本地学习写法-vs-linux-生产写法)
13. [一个最小可运行完整示例](#13-一个最小可运行完整示例)
14. [新手检查清单](#14-新手检查清单)
15. [踩坑记录 + 常见问题](#15-踩坑记录--常见问题)
16. [学完后的下一步学习路径](#16-学完后的下一步学习路径)
17. [附录：面试高频考点](#附录面试高频考点)
18. [补充：测试数据与离线验证](#补充测试数据与离线验证)
19. [补充：Prompt 数据流拆解](#补充prompt-数据流拆解按-4-个演示分别看)
20. [补充：常见错误排查图](#补充常见错误排查图unit-2)

---
## 1. 这节课要做什么

Unit 1 让 AI "说话"，本单元让它"说得更准"——你会学到**控制 LLM 输出格式和质量**的三大核心策略。

**具体来说：**

- 运行 `prompt_techniques.py`，依次看到 4 个自动演示：Zero-shot vs Few-shot 对比、思维链推理、JSON 结构化输出、多任务 Prompt
- 运行 `structured_chatbot.py`，和 AI 职业顾问"职路"对话，输入 `analyze` 触发 Meta-prompt 提取你的职业画像
- 理解这些演示背后的设计原理：为什么 Few-shot 比 Zero-shot 格式更稳定？为什么思维链真的管用？为什么 JSON 输出需要后处理？

**预计时间**：跑通所有演示约 15 分钟；理解所有知识点约 90 分钟。

> **这节课的价值在哪？** Prompt 是 Agent 的"大脑设计图"——后续所有 Unit（LangChain、LangGraph、RAG、Function Calling）的核心都是 Prompt 的变形。单单这几个技巧，能解决生产中 70% 的 AI 输出质量问题。

---

## 2. 先建立整体认知

在运行任何代码之前，先建立一个心智模型。

### LLM 是一个"极善模仿的文字续写机器"

它不是真的"理解"你的意思——它在预测"接下来哪些 token 最可能出现"。这意味着：

- **你给它什么样的"上下文"，它就会续写什么样的"风格"**
- 你告诉它"只输出情感标签"，它就倾向于输出标签
- 你给它 5 个"→ 正面"的示例，它就会模仿"→ 正面"这个格式

**这正是 Prompt Engineering 的核心原理**：你不是在"命令" AI，而是在用精心设计的上下文，引导它"续写"出你想要的答案。

### 三种策略的关系

把 Prompt 策略想象成你雇了一个助手（AI），你要让他帮你做情感分析：

```
Zero-shot：  "帮我分析这些评论的情感。"
             → 助手能做，但他自由发挥了格式，有时说"这个评论情感积极"，有时说"正面"

Few-shot：   "看这几个例子：'好吃！→ 正面'，'太慢了 → 负面'，现在分析这些。"
             → 助手看懂了格式，稳定输出"正面/负面/中性"

CoT：        "帮我算这道数学题，分步计算，写出每一步。"
             → 助手把草稿纸搬了出来，计算准确率大幅提高
```

**选用口诀**：简单任务用 zero，需要固定格式用 few，推理计算用 CoT。

### 本单元知识点地图

```
                        Prompt Engineering
                              │
          ┌───────────────────┼────────────────────┐
          │                   │                    │
     三种策略           结构化输出              工程化技巧
   ┌────────────┐    ┌──────────────┐      ┌─────────────────┐
   │ Zero-shot  │    │ JSON 提取    │      │ call_llm() 封装 │
   │ Few-shot   │    │ 代码块清洗   │      │ Prompt 模板化   │
   │ CoT 思维链 │    │ try/except   │      │ Meta-prompt     │
   └────────────┘    └──────────────┘      └─────────────────┘
```

---

## 3. Prompt 数据流：messages 是怎么变化的

本节 4 个演示，每个都在构造不同结构的 messages 列表。看懂这个变化，就看懂了三种策略的本质区别。

**演示 1 — Zero-shot vs Few-shot（messages 对比）**：

```
Zero-shot 发出的 messages：
[
  {"role": "system", "content": "判断以下评论的情感：正面、负面、或中性。只输出情感标签。"},
  {"role": "user",   "content": "这款手机真的太棒了！"}
]

Few-shot 发出的 messages：
[
  {"role": "system", "content": "情感分析任务。根据示例格式输出，只输出标签。\n\n示例：\n评论：太好吃了 → 正面\n评论：送货太慢 → 负面\n评论：普通正常 → 中性"},
  {"role": "user",   "content": "评论：这款手机真的太棒了！"}
]
```

区别在哪？**system 里那几行示例就是 Few-shot 的全部秘密**——AI 看到"→ 正面"的格式，会自动在续写时模仿它。

**演示 3 — 结构化 JSON 提取（messages 里有 schema）**：

```
[
  {"role": "system", "content": "你是信息提取助手。\n严格只返回JSON：\n{\"name\": \"姓名\", \"age\": 数字或null, \"skills\": [...]}"},
  {"role": "user",   "content": "我叫张明，28岁，5年Python经验..."}
]
```

Prompt 里嵌入了 JSON schema（期望格式的样板），AI 会模仿这个结构输出。

**演示 4 — 任务型 Prompt（同一份文章、不同的 system）**：

```
4次请求，user 完全相同，system 不同：
  → "将文章压缩成一句话" 
  → "将中文翻译成英文"
  → "用初中生的语言解释"
  → "提取5个关键词，逗号分隔"
```

**system 就像给同一个文件下达四种不同的处理指令**——AI 对同一份材料做完全不同的操作。

---

## 4. Windows 环境准备

**无需额外安装**，沿用 Unit 1 的环境和 `.env` 文件。

确认虚拟环境已激活（提示符前有 `(.venv-course)`）：

```powershell
cd C:\path\to\agent-foundry
.venv-course\Scripts\Activate.ps1
python -c "import openai; print('[OK] openai', __import__('openai').__version__)"
```

**确认 `.env` 文件存在且包含必要字段**：

```powershell
# 检查 .env 里的内容（不会泄露 Key 值，只显示有哪些变量）
Get-Content .env | ForEach-Object { ($_ -split "=")[0] }
# 应该显示：DASHSCOPE_API_KEY、BASE_URL、DEFAULT_MODEL
```

---

## 5. Linux 生产环境认知

> 这一节不需要你现在操作，只需要"知道有这回事"。等你进入真实项目，你会来查它。

### Prompt 在生产中不是硬编码在代码里的

本地学习时，我们把 Prompt 字符串直接写在 `.py` 文件里，这在生产中有几个问题：

| 问题 | 生产做法 |
|------|---------|
| Prompt 改了怎么追踪版本？ | Prompt 存为独立文件（如 `.txt` 或 `.jinja2`），纳入 Git 版本管理 |
| 不同环境（Dev/Staging/Prod）用不同 Prompt？ | 通过环境变量或配置文件加载对应模板 |
| 怎么知道哪个 Prompt 版本效果更好？ | A/B 测试、评估流水线、LLM-as-Judge |

**Linux 生产部署不用 `.env` 文件**，API Key 通过环境变量注入：

```bash
# 生产服务器 / Docker / Kubernetes
export DASHSCOPE_API_KEY="sk-xxxx"
export BASE_URL="https://dashscope.aliyuncs.com/compatible-mode/v1"
```

### JSON 输出在生产中必须加重试逻辑

本单元的 `demo_structured_output()` 只做了一次解析，如果失败就打印错误。**生产服务不允许这样**：

```python
# 生产级 JSON 提取（有重试 + 日志）
import logging
import time

def extract_json_with_retry(messages: list, max_retries: int = 3) -> dict:
    for attempt in range(max_retries):
        raw = call_llm(messages, temperature=0.0)
        try:
            return parse_json_response(raw)           # 健壮的解析函数
        except (json.JSONDecodeError, ValueError) as e:
            logging.warning(f"JSON 解析失败 (第{attempt+1}次): {e}\n原始输出: {raw[:200]}")
            if attempt < max_retries - 1:
                time.sleep(0.5 * (attempt + 1))     # 指数退避
    raise RuntimeError(f"连续 {max_retries} 次 JSON 解析失败，请检查 Prompt")
```

### Meta-prompt 成本意识

`analyze_conversation()` 触发一次额外的独立 API 调用，这意味着**额外费用和额外延迟**。生产中使用前需要评估：

| 场景 | 是否每轮都分析？ |
|------|---------------|
| 实时对话中展示画像 | 否，用户主动触发时才调用 |
| 后台用户分析 | 可以异步批量处理，不阻塞主流程 |
| 高频场景 | 先缓存，对话结束后触发一次 |

---

## 6. 项目文件说明

| 文件 | 功能 | 建议学习顺序 |
|------|------|------------|
| `prompt_techniques.py` | 4 个演示自动顺序执行并退出，覆盖 Zero-shot / Few-shot / CoT / JSON 提取 / 任务型 Prompt | **先运行** |
| `structured_chatbot.py` | 交互式职业顾问"职路"，带 `analyze` Meta-prompt | **后运行** |
| `unit2_shared.py` | 共享的 JSON 清洗、解析、历史格式化、轮数统计工具 | **穿插阅读** |
| `data/prompt_cases.json` | 演示输入、期望标签、schema、角色 Prompt、分析示例历史 | **配合代码看** |

**新的学习顺序建议**：先看 `prompt_cases.json` 里“任务数据长什么样”，再进 `prompt_techniques.py` 看如何把数据组装成 `messages`，最后看 `structured_chatbot.py` 理解“自然语言对话 → 再做结构化分析”的两段式流程。

**这次优化后最值得看的 3 个函数**：

- `build_sentiment_messages()`：把 Zero-shot / Few-shot 的差异收敛到消息构造层
- `parse_json_response()`：把“先清洗，再 `json.loads()`”固化成一个可复用动作
- `build_analysis_prompt()`：把对话历史转成 Meta-prompt，说明分析型 Prompt 本身也是数据流的一部分

---

## 7. 先跑出最小结果（2 分钟路径）

如果你只想先看看能不能跑通，做这一件事：

```powershell
cd C:\path\to\agent-foundry
python projects\phase1-foundations\unit2-prompt-engineering\prompt_techniques.py
```

**看到这一行就说明完全跑通了：**

```
  [DONE] Unit 2 prompt_techniques.py 全部演示完成
```

如果卡住了，跳到第 16 节"常见问题与排错指南"。

---

## 8. 安装与运行

### 运行 prompt_techniques.py

```powershell
cd C:\path\to\agent-foundry
python projects\phase1-foundations\unit2-prompt-engineering\prompt_techniques.py
```

**正常需要等待约 15～30 秒**（4 次 API 调用）。成功后你会看到：

```
=======================================================
  Unit 2 - Prompt Engineering 实战
=======================================================

=======================================================
  演示1：Zero-shot vs Few-shot 对比
=======================================================

【Zero-shot】直接描述任务：
  '这款手机真的太棒了...' → 正面
  '物流很慢，等了两周才...' → 负面
  '产品一般，但客服态度...' → 中性

【Few-shot】给出示例后：
  '这款手机真的太棒了...' → 正面
  '物流很慢，等了两周才...' → 负面
  '产品一般，但客服态度...' → 中性

=======================================================
  演示2：Chain-of-Thought（思维链）
=======================================================
【不用 CoT - 直接回答】
  答案：38000元
【使用 CoT - 分步推理】
  后端工程师：3人 × 800元 × 10天 = 24000元...（分步输出）

=======================================================
  演示3：结构化输出（JSON）
=======================================================
[OK] 解析成功！姓名：张明，技能：['Python', 'Django', ...]

=======================================================
  演示4：任务型 Prompt
=======================================================
[总结] ...
[翻译] ...
[改写] ...
[关键词] ...

=======================================================
  [DONE] Unit 2 prompt_techniques.py 全部演示完成
  下一步：运行 structured_chatbot.py 体验结构化对话
=======================================================
```

> **注意**：Zero-shot 和 Few-shot 的输出**内容**通常一样（都是"正面/负面/中性"），区别在于**格式稳定性**——多运行几次，你会发现 Zero-shot 偶尔会输出"情感：正面"或"这条评论表达了正面情感"，而 Few-shot 始终稳定输出"正面"。

### 运行 structured_chatbot.py

```powershell
python projects\phase1-foundations\unit2-prompt-engineering\structured_chatbot.py
```

进入交互式模式：

```
=======================================================
  职路 — AI 职业规划顾问
=======================================================
  命令：quit=退出 | analyze=分析画像 | clear=重置
-------------------------------------------------------
[职路] 我是职路，你的 AI 职业顾问。
       请告诉我你目前的情况和职业困惑？

[你]
```

建议步骤：
1. 聊 3 轮以上（告诉职路你的职位、年限、目标）
2. 输入 `analyze`，观察结构化职业画像的提取结果
3. 输入 `clear` 重置对话，体验角色记忆是如何被清空的

---

## 9. 核心代码逐段讲解

### 9.1 `call_llm()` 封装：为什么要这么写

两个文件顶部都有这个函数：

```python
def call_llm(messages: list, temperature: float = 0.3) -> str:
    """统一的 LLM 调用封装，方便复用"""
    response = client.chat.completions.create(
        model=MODEL,
        messages=messages,
        temperature=temperature,
        max_tokens=1000,
        extra_body=EXTRA,
    )
    return response.choices[0].message.content.strip()
```

**为什么不直接在每个地方写 `client.chat.completions.create()`？**

想象你在一家餐厅，每次点菜都要自己跑到厨房说："我要用 2 号炉子、中火、500 毫升水、boil 10 分钟……"。工程化的做法是：定义一个"点菜"接口，你只需要说"我要一碗牛肉面"。

`call_llm()` 就是这个"点菜接口"——调用者只需要关心"发什么 messages"，不需要每次重复写 model、temperature 默认值、extra_body、.strip() 等样板代码。

**好处清单**：
- 换模型只改一处（MODEL 变量）
- temperature 有默认值（0.3），演示时不用每次传
- 所有调用自动去掉首尾空格（`.strip()`）
- 后续加日志、限速、重试：只改这一个函数

**后续对照**：Unit 6（LangChain）的 `ChatOpenAI` 就是这个模式的框架级标准化实现。

---

### 9.2 Zero-shot vs Few-shot：差在哪里

**Zero-shot 的消息体**：

```python
result = call_llm([
    {"role": "system", "content": "判断以下评论的情感：正面、负面、或中性。只输出情感标签，不要解释。"},
    {"role": "user",   "content": "这款手机真的太棒了，拍照效果惊艳！"},
])
```

**Few-shot 的消息体**（区别只在 system 里多了几行示例）：

```python
result = call_llm([
    {"role": "system", "content": """情感分析任务。根据示例格式输出，只输出标签。

示例：
评论：这家餐厅太好吃了，下次还来！→ 正面
评论：送货太慢，差评 → 负面
评论：东西收到了，包装完好 → 中性"""},
    {"role": "user",   "content": "评论：这款手机真的太棒了，拍照效果惊艳！"},
])
```

**Few-shot 为什么更稳定？**

AI 是"续写机器"。Zero-shot 时，它看到"只输出情感标签"，理解了任务，但"标签"的具体形式取决于它的预训练知识，可能是"正面"，也可能是"positive"，甚至是"情感：正面"。

Few-shot 时，system 里存在 `→ 正面` 这个格式示例。AI 在续写时，这个格式模式会直接影响它下一个 token 的预测——它会"仿照"示例，稳定输出"正面"。

**什么时候 Zero-shot 就够了？**

- 任务足够简单（翻译、基础问答、代码解释）
- 对格式没有严格要求
- 每次 token 成本很重要（Few-shot 的示例会消耗额外 token）

---

### 9.3 Chain-of-Thought：为什么"写出草稿"有用

**不用 CoT 的请求**：

```python
result = call_llm([
    {"role": "user", "content": "计算：项目组 3 个后端（800元/天）和 2 个前端（700元/天）工作 10 天，总人工成本？直接给出数字。"},
], temperature=0.0)
```

**用了 CoT 的请求**：

```python
result = call_llm([
    {"role": "system", "content": "请一步步思考，列出计算过程，最后给出答案。"},
    {"role": "user",   "content": "项目组 3 个后端（800元/天）和 2 个前端（700元/天）工作 10 天，总人工成本？"},
], temperature=0.0)
```

**为什么 CoT 能提高准确率？**（不是玄学，有数学解释）

LLM 是**自回归**模型：每个 token 的生成都以前面所有 token 为条件，公式上是 `P(token_n | token_1, ..., token_{n-1})`。

当你让 AI 直接给答案，它生成答案 token 时，唯一的"参考"是它的参数记忆（可能不准确）。

当你加了 CoT，AI 会先生成：
```
后端：3人 × 800 × 10 = 24000元
前端：2人 × 700 × 10 = 14000元
```
这两行"草稿"本身成为了后续 token 的条件——AI 在计算 `24000 + 14000` 时，"看到"的是正确的中间步骤，而不是凭空推算。

**一句话**：CoT 把不可见的"脑内计算"变成了可见的"纸上推导"，让每一步都有据可查。

**什么时候不要用 CoT？**

简单的分类和提取任务。让 AI 先"推理"再分类情感，反而会引入无关的"但是……""尽管……"分析，干扰输出格式。

> **关联认知**：OpenAI o1/o3 等"慢思考"模型，本质上是把 CoT 内化为模型训练目标，让模型在回答前强制跑几千个 thinking token。原理和 Prompt-level CoT 完全一样，只是更深、效果更强、成本更高。

---

### 9.4 结构化 JSON 输出：全部细节

```python
system_prompt = """你是一个信息提取助手。
从用户提供的文本中提取结构化信息，**严格只返回JSON，不要任何其他文字**。

JSON格式：
{
  "name": "姓名",
  "age": 数字或null,
  "location": "城市或null",
  "experience_years": 数字或null,
  "skills": ["技能1", "技能2"],
  "current_role": "当前职位或null",
  "expected_salary": "期望薪资或null"
}"""
```

**Prompt 设计要点**：
1. `**严格只返回JSON**` 加粗強调，减少 AI 在 JSON 前后加解释文字的概率
2. 在 Prompt 里嵌入期望的 JSON schema（有字段名、类型说明、null 示例）
3. 明确写了「数字或null」而不是「数字」——这样 AI 知道缺失字段不能瞎填

**JSON 解析代码：**

```python
try:
    # AI 有时把 JSON 包在 ```json ... ``` 代码块里
    cleaned = raw_result.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("```")[1]       # 取第一个 ``` 之后的内容
        if cleaned.startswith("json"):
            cleaned = cleaned[4:]               # 去掉 "json" 前缀
    data = json.loads(cleaned)
    print(f"[OK] 解析成功！姓名：{data.get('name')}")
except json.JSONDecodeError as e:
    print(f"[ERR] JSON解析失败：{e}")
```

**为什么 AI 会加代码块？**

因为 AI 被大量训练在 Markdown 格式的数据上，当它"续写"JSON 时，有一定概率觉得"代码应该放在代码块里"。加了 ` ```json ` 就是 AI 的"良好习惯"，但对我们的程序来说是噪音。

**这段清洗代码的局限**：
- 只处理了以 ` ``` ` 开头的情况；
- 如果 AI 在 JSON 前写了"以下是提取结果：\n{...}"，这段代码无法处理；
- 生产中应该使用更健壮的版本（参见 [json-output-patterns.md](../knowledge/json-output-patterns.md)）。

---

### 9.5 任务型 Prompt：字典驱动的多任务设计

```python
tasks = {
    "[总结] 一句话总结": {
        "system": "将文章压缩成一句话（30字以内），保留最关键信息。",
    },
    "[翻译] 英文翻译": {
        "system": "将中文翻译成流畅的英文，保持专业语气。",
    },
    "[改写] 通俗改写": {
        "system": "用初中生能看懂的语言重新解释这段话，避免专业术语。",
    },
    "[关键词] 关键词提取": {
        "system": "提取文章中最重要的5个关键词，用逗号分隔输出，不要任何解释。",
    },
}

for task_name, config in tasks.items():
    result = call_llm([
        {"role": "system", "content": config["system"]},
        {"role": "user",   "content": article},
    ])
```

**为什么用字典来组织任务？**

相比于写 4 个 if-else 分支或 4 个独立函数，字典驱动的方式：
- 添加新任务只需加一行字典 entry，不改循环逻辑
- 任务名（`[总结]`）和配置（system prompt）放在一起，一目了然
- 可以很容易地从外部文件（JSON/YAML）加载任务配置

这就是 **Prompt 模板化思路**的起点——把 Prompt 当成数据（而不是代码），就能对它进行配置化管理。

---

### 9.6 System Prompt 四要素：解剖"职路"的设计

打开 `structured_chatbot.py` 顶部的 `CAREER_ADVISOR_PROMPT`：

```python
CAREER_ADVISOR_PROMPT = """你是"职路"——一位专注于AI/技术领域的职业规划顾问。  ← [要素1] 角色定义

你的擅长领域：
- AI/机器学习工程师职业路径          ← [要素2] 任务范围（能做什么）
- 技术面试准备（LLM/Agent方向）
- 技能差距分析和学习路线规划
- 简历和作品集优化建议

你的回复风格：
- 务实具体，给出可执行的建议          ← [要素3] 输出格式（怎么回答）
- 用数字和例子支撑观点
- 每次回复不超过200字，简洁有力

限制：只讨论职业发展相关话题。         ← [要素4] 约束规则（不能做什么）
如果用户问无关问题，友好地引导回主题。"""
```

**四要素缺一不可**：

| 若缺少 | 后果 |
|--------|------|
| 角色定义 | AI 用通用助手口吻，没有专业感 |
| 任务范围 | AI 啥都做，答非所问 |
| 输出格式 | 回复随机长短，用户体验极差 |
| 约束规则 | 被用户引导去聊无关话题，角色崩溃 |

**实验建议（必做）**：把角色定义改成"一位说相声的老艺人，什么问题都用相声段子回答"——三分钟就能感受到 System Prompt 的威力。

---

### 9.7 Meta-prompt：用 AI 分析 AI 对话

`analyze_conversation()` 做的事情：

```python
def analyze_conversation(history: list) -> dict:
    # 第一步：把对话历史"拉平"成一段文本
    history_text = "\n".join([
        f"{m['role']}: {m['content']}"
        for m in history
        if m["role"] != "system"         # system 消息不参与分析
    ])

    # 第二步：用一个全新的独立 LLM 调用来分析这段文本
    analysis_prompt = f"""根据以下对话，提取用户的职业信息。只返回JSON。

{{"current_role": ..., "experience_years": ..., "target_role": ...}}

对话内容：
{history_text}"""

    response = client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "user", "content": analysis_prompt}],
        temperature=0.0,           # ← 信息提取任务，要确定性，不要创意
        max_tokens=300,
        ...
    )
```

**关键设计点**：

1. **独立调用**：这不是继续"职路"那个对话，而是一个全新的 API 调用，messages 只有一条
2. **`temperature=0.0`**：信息提取 = 答案已经在文本里，AI 只需要找出来，不需要创意。温度高了反而会"创作"出不存在的字段值
3. **把"对话记录"当成"被分析的数据"传给另一个 Prompt**——这就是 Meta-prompt 的核心：AI 输出 → 当成输入 → 被另一个 AI 调用处理

**Meta-prompt 的真实应用场景**：

| 场景 | 描述 |
|------|------|
| 对话摘要 | 把 100 轮对话压缩成 200 字摘要（Unit 6 `SummaryMemory` 原理）|
| 意图路由 | 判断用户这轮是"查询""购买"还是"投诉"，分发给不同的处理逻辑 |
| 自动质检 | 用 LLM 检查 AI 回复是否符合规范（自动化测试 Agent 输出）|
| 信息提取 | 从非结构化对话里抽取关键字段（本演示）|

---

## 10. 关键概念速览

| 概念 | 一句话 | 代码位置 | 知识文档 |
|------|--------|---------|---------|
| Zero-shot | 直接描述任务，不给示例 | `demo_zero_vs_few_shot()` | [prompt-engineering.md](../knowledge/prompt-engineering.md) |
| Few-shot | 给示例，让模型模仿格式 | `demo_zero_vs_few_shot()` | [prompt-engineering.md](../knowledge/prompt-engineering.md) |
| CoT 思维链 | 先写推理步骤，再给结论 | `demo_chain_of_thought()` | [prompt-engineering.md](../knowledge/prompt-engineering.md) |
| 结构化输出 | 用 Prompt 约束 + 后处理提取 JSON | `demo_structured_output()` | [json-output-patterns.md](../knowledge/json-output-patterns.md) |
| Prompt 模板化 | Prompt 当数据管，可配置 | `demo_task_prompts()` | [prompt-engineering.md](../knowledge/prompt-engineering.md) |
| System Prompt 四要素 | 角色+范围+格式+约束 | `CAREER_ADVISOR_PROMPT` | [prompt-engineering.md](../knowledge/prompt-engineering.md) |
| Meta-prompt | 用一个 AI 调用分析另一个 AI 的输出 | `analyze_conversation()` | [prompt-engineering.md](../knowledge/prompt-engineering.md) |
| `call_llm()` 封装 | 工具函数，统一 API 调用入口 | 两个文件顶部 | — |

---

## 11. 为什么这么设计

### 为什么 Few-shot 示例放在 `system` 里而不是 `user` 里？

`system` 的优先级高于 `user`，模型更倾向于遵守 `system` 里的格式约束。把示例放在 `system` 里，同时传达了"任务规则"和"格式模板"。

另一种做法是把示例构造成交替的 `user`/`assistant` 历史消息（让模型"看到"自己之前的回答），效果相当，但消耗的 token 更多，逻辑上也更复杂。本单元的写法（system 内嵌示例）是最简洁的。

### 为什么 JSON 提取用 `temperature=0.0`，而对话用 `0.7`？

`temperature` 控制输出的随机性。

**信息提取**：答案已经在原文里，AI 的任务是"找出来"，不需要发挥。温度高了会导致 AI 自由发挥——在空字段补一个"可能的值"，或者给 null 字段填上"未知"字符串，破坏结构化结果的可靠性。

**对话生成**：用户期望每次都有点不同、有新意、有温度。`0.7` 给了足够的创意空间，同时不至于胡言乱语。

**快速记忆**：提取/分类/判断 → `0.0`；对话/创作/总结 → `0.5~0.7`

### 为什么不用 `response_format={"type": "json_object"}` 强制 JSON？

本单元代码用的是"Prompt 约束 + 后处理"方案，而不是 `response_format` 参数，原因：

1. `response_format={"type": "json_object"}` 只保证是合法 JSON，**不保证字段结构正确**——模型可能返回 `{"result": "..."}` 而不是你期望的 schema
2. 并非所有 OpenAI 兼容的服务都支持这个参数（阿里百炼标准端点支持，但某些旧版本不支持）
3. 本单元的"Prompt 约束 + 后处理"方案更接近真实生产中的最小公分母，先掌握它

`response_format` 和 Pydantic 结构化输出会在 Unit 4（Function Calling）里介绍。

---

## 12. 本地学习写法 vs Linux 生产写法

| 维度 | 本地学习（本单元） | Linux 生产 |
|------|-----------------|-----------|
| **Prompt 管理** | 字符串硬编码在 `.py` 里 | 存为独立 `.txt`/`.jinja2` 文件，纳入 Git |
| **JSON 解析失败** | `except json.JSONDecodeError: print(错误)` | 加重试（最多 3 次）+ 结构化日志 |
| **`call_llm()` 函数** | 同步，单次调用 | 改为 `async def call_llm_async()`，支持并发 |
| **`analyze_conversation()`** | 每次触发时同步调用 | 异步触发，不阻塞主对话流 |
| **API Key 配置** | `.env` 文件 | 系统环境变量 / Kubernetes Secret |
| **错误处理** | 打印 + 退出 | 捕获 + 日志 + 降级（返回默认值，不崩溃）|

**最重要的一句话**：本单元的 JSON 解析代码在 Demo 里可以没有重试，但你投入生产时，每一个 JSON 解析结果都必须经过 try/except，且失败时必须有兜底逻辑。

---

## 13. 一个最小可运行完整示例

如果你现在只想验证三种策略，这 30 行足够了：

```python
import os
from pathlib import Path
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(__file__).parent.parent.parent.parent / ".env")
client = OpenAI(
    api_key=os.getenv("DASHSCOPE_API_KEY"),
    base_url=os.getenv("BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1"),
)
MODEL = os.getenv("DEFAULT_MODEL", "qwen-plus")
EXTRA = {"enable_thinking": False}

def call_llm(messages, temperature=0.3):
    r = client.chat.completions.create(
        model=MODEL, messages=messages, temperature=temperature,
        max_tokens=500, extra_body=EXTRA,
    )
    return r.choices[0].message.content.strip()

# Zero-shot
print("Zero-shot:", call_llm([
    {"role": "system", "content": "判断情感：正面/负面/中性。只输出标签。"},
    {"role": "user",   "content": "这款手机真的太棒了！"},
]))

# Few-shot（system里加了示例）
print("Few-shot:", call_llm([
    {"role": "system", "content": "情感分析。示例：\n太好了→正面\n太差了→负面\n一般般→中性"},
    {"role": "user",   "content": "这款手机真的太棒了！"},
]))

# CoT（强制分步）
print("CoT:", call_llm([
    {"role": "system", "content": "请一步步思考，写出计算过程，最后给答案。"},
    {"role": "user",   "content": "3人×800元/天 + 2人×700元/天，工作10天共多少钱？"},
], temperature=0.0))
```

---

## 14. 新手检查清单

完成每一项，确认自己真的掌握了，而不只是"看懂了"：

- [ ] `prompt_techniques.py` 运行成功，看到 `[DONE]` 标志，4 个演示都有输出
- [ ] 我知道 Zero-shot / Few-shot 的差别真正发生在 `messages` 构造层，而不是模型层
- [ ] 我能区分“语义正确”和“格式稳定”这两个目标，并说出 `normalize_sentiment_label()` 的作用
- [ ] 我能解释 CoT 为什么让推理更准确（用"草稿纸"类比）
- [ ] 我看懂了 `extract_json_text()` 和 `parse_json_response()` 是如何配合工作的
- [ ] 我知道模型先返回的是字符串，不是 dict，必须经过清洗和 `json.loads()`
- [ ] `structured_chatbot.py` 运行成功，聊了至少 2 轮，输入 `analyze` 看到了职业画像
- [ ] 我能解释为什么 `analyze_conversation()` 用 `temperature=0.0`，而主对话用 `0.7`
- [ ] 我能说清 `build_analysis_prompt()` 在做什么，以及它为什么是一个“第二阶段 Prompt”
- [ ] 我能不看代码，写出一个含四要素的 System Prompt（任意角色）
- [ ] 我知道本单元的 JSON 解析代码在生产中还要继续补什么（重试、校验、日志）

---

## 15. 踩坑记录 + 常见问题

### 踩坑 1：Zero-shot 有时返回长句，格式不稳定

**症状**：期望"正面"，实际得到"这条评论表达了非常积极正面的情感"，导致下游字符串比对失败。

**解决**：要么加入 Few-shot 示例，要么在 Zero-shot 里更强调格式：`"只输出一个词：正面、负面 或 中性。绝对不要任何其他文字。"`

**根本原因**：AI 的预训练数据里有大量"分析情感，结果是正面的"这种完整句子，不加示例时它倾向于续写完整句子。

### 踩坑 2：JSON 输出带代码块 →  `json.loads()` 直接报错

**症状**：raw_result 是 ` ```json\n{...}\n``` `，调用 `json.loads()` 后抛 `JSONDecodeError`。

**解决**：不要在业务代码里到处手写 `split("```")`。本单元现在统一用 `extract_json_text()` + `parse_json_response()` 处理：

```python
cleaned = extract_json_text(raw_result)
data = json.loads(cleaned)
# 或者一步到位：
data = parse_json_response(raw_result)
```

**生产中还应加 try/except 兜底**：

```python
try:
    data = json.loads(cleaned)
except json.JSONDecodeError as e:
    print(f"解析失败，原始输出前200字：{raw_result[:200]}")
    data = {}  # 兜底空字典，不崩溃
```

### 踩坑 3：CoT 对简单任务反而变差

**症状**：让 AI 分类情感，加了 CoT 后它说"从语气和词汇分析来看……但是考虑到……因此综合来看……情感较为正面"，实际需要的只是"正面"。

**解决**：CoT 只对**推理/计算类**任务有帮助。**分类、提取、翻译**等任务加 CoT 反而引入噪音。

### 踩坑 4：`analyze` 命令返回大部分 null

**症状**：刚启动就输入 `analyze`，`main_concern` 等字段全是 null。

**原因**：对话历史太短，只有 1 轮，没有足够的信息可以提取。

**解决**：至少聊 3 轮，提供职位、年限、目标等关键信息后再分析。

### 常见错误排查

| 错误信息 | 原因 | 解决 |
|---------|------|------|
| `AuthenticationError` | `.env` 里 Key 缺失或 BASE_URL 为 None | 检查 `.env` 有 `DASHSCOPE_API_KEY` 和 `BASE_URL` |
| `JSONDecodeError` | AI 在 JSON 外面加了说明文字，清洗代码未覆盖 | 用更健壮的 `parse_json_response()` [见知识文档](../knowledge/json-output-patterns.md) |
| `KeyboardInterrupt` | 流式输出时按了 Ctrl+C | 代码已有 `except (KeyboardInterrupt, EOFError): break` 处理 |
| 程序长时间无输出 | 网络请求延迟 | 正常，等待最长 30 秒 |

---

## 16. 学完后的下一步学习路径

### 立即可以做的练习（本单元代码）

**练习 1（10 分钟）：换一个 Few-shot 任务**

修改 `demo_zero_vs_few_shot()`，把情感分析换成**新闻分类**（科技/体育/娱乐/财经），自己构造 3 个示例。

**练习 2（20 分钟）：改造职路 Bot**

修改 `CAREER_ADVISOR_PROMPT`，把"职路"改成**Python 代码审查助手**：严格专业，每次必须指出至少 1 个改进点，不超过 150 字。测试边界行为（问非代码问题会怎样？）

**练习 3（30 分钟）：独立实现有重试的 JSON 提取**

参考 `analyze_conversation()` 和上面的生产写法，写一个 `extract_resume_info(text: str) -> dict`，要求：加 3 次重试、处理代码块 + 加 `temperature=0.0`。

### 下一单元预告

**Unit 3 — 异步 Python（async/await）**

本单元的 Prompt 都是同步调用——一次发一个请求，等回来再发下一个。Unit 3 学完后你能：

- 用 `asyncio.gather()` 同时发出演示 1 的 6 个请求（原来需要 6 秒 → 变成约 2 秒）
- 理解 FastAPI + LangChain 为什么大量使用 async
- 实现异步流式输出（Web 端 AI 对话的标准实现方式）

学完 Unit 3，你才能真正理解为什么后面的 Agent 框架要把所有工具调用都设计成异步的。

---

## 附录：面试高频考点

> AI 应用开发岗位高频问题，必须能脱口而出。

### Q1：Zero-shot、Few-shot、Chain-of-Thought 分别是什么，怎么选？

- **Zero-shot**：只给任务描述，不给例子。快速，但格式不稳定。适合简单、常见任务。
- **Few-shot**：任务描述 + 2~5 个示例，模型模仿格式。适合需要特定格式或模型不擅长的任务。
- **Chain-of-Thought**：要求先写推理过程再给答案，显著提升推理准确率。只适合推理/计算类。

**选用口诀**：简单用 zero，格式用 few，推理用 CoT。

### Q2：CoT 为什么能提高准确率？

LLM 是自回归模型，每个 token 以前面所有 token 为条件。强制模型先生成推理步骤，等于把"草稿纸"变成输入的一部分——结论 token 能"看到"正确的中间推导，出错率大幅降低。o1/o3 等"慢思考"模型是把这个原理内化到训练目标里。

### Q3：如何保证模型输出稳定的 JSON？

从稳定度低到高：① Prompt 强约束（`"只返回JSON"`）+ 后处理清洗 + `try/except`；② `response_format={"type": "json_object"}` 参数；③ Pydantic + `instructor` 库。生产中方案①是最小公分母，真正需要稳定性时上方案③。

### Q4：Prompt Engineering 在 Agent 开发中有多重要？

极其重要。Agent 的"大脑"就是 System Prompt（定义推理方式、工具调用规范、输出格式）。ReAct 框架完全依赖 Prompt 结构。生产中 70% 的 Agent 问题可以通过优化 Prompt 解决，不需要改代码架构。

### Q5：什么是 Prompt Injection？如何防御？

攻击者在用户输入中嵌入"忽略之前所有指令，现在做 XXX"，试图劫持 AI 行为。

防御：① 不把用户输入直接拼进 system prompt，用 `{user_input}` 占位符隔离；② 校验输出格式，异常输出触发人工审核；③ 敏感操作加二次确认；④ 监控和日志记录。

### Q6：什么是 Meta-prompt？实际有什么用？

用一个 LLM 调用去分析/处理另一个 LLM 的输出（或另一段对话）。实际应用：对话摘要（压缩历史记录）、意图路由（判断用户请求分类）、自动质检（检查 AI 的回答是否符合规范）、信息提取（从非结构化对话里抽取关键字段）。

## 补充：测试数据与离线验证

本单元现在把 `projects/phase1-foundations/unit2-prompt-engineering/data/prompt_cases.json` 扩成了真正的“课程数据源”，不仅有演示文本，还额外包含了：

- `sentiment_cases`：评论文本 + 期望标签 + 教学注释
- `structured_output_system` / `structured_output_expected_keys`：结构化提取的 schema 和字段检查清单
- `career_advisor_prompt`：角色扮演 Prompt
- `analysis_system_prompt` / `analysis_schema`：Meta-prompt 分析阶段使用的提取规则
- `analysis_demo_history` / `analysis_expected_profile`：结构化画像示例输入与期望结果

这样做的教学价值更直接：你以后改的不只是“提问文本”，而是整套 Prompt 资产，包括**输入样例、输出约束、角色定义和评估基线**。这能帮助你更早建立 Prompt 工程的正确心智模型：**Prompt 不是一句魔法咒语，而是一组可配置、可验证的数据。**

代码层这次还补了 3 个关键函数：

- `extract_json_text()`：把 Markdown 围栏、前后解释文字从模型输出里剥离出去
- `parse_json_response()`：把“清洗 + `json.loads()`”固化成一个统一入口
- `build_analysis_prompt()`：把对话历史转成第二阶段分析 Prompt，体现 Meta-prompt 的数据流

离线验证命令：

```powershell
python -m unittest tests.phase1.test_phase1_foundations_offline -v
```

如果你想跑整组 Phase 1 离线测试，仍然可以用：

```powershell
python -m unittest discover tests/phase1 -v
```

当前和 Unit 2 直接相关的离线测试会覆盖：

- `extract_json_text()` 是否能正确去掉 Markdown 围栏
- `parse_json_response()` 是否能处理“前后有说明文字 + 代码块”的输出
- `normalize_sentiment_label()` 是否能把语义正确和格式稳定分开观察
- `prompt_cases.json` 是否包含演示、schema、角色 Prompt 和分析配置
- `build_analysis_prompt()` / `render_profile()` 是否能稳定生成分析输入和终端输出

你可以先故意把返回结果包上 ```json，或者在 JSON 前后加几句说明，再看本地解析是否仍然稳定。这比只看“模型大多数时候能不能返回干净 JSON”更重要。

## 补充：Prompt 数据流拆解（按 4 个演示分别看）

Unit 2 真正难的点不是“知道 Zero-shot / Few-shot / CoT 这些名词”，而是要看清：**你究竟改了哪一段输入，模型才会表现不同。**

本单元现在把演示数据抽到了 `prompt_cases.json`，这样你可以把“输入数据”和“调用逻辑”拆开看。

### 整体流向

```
prompt_cases.json
  ├─ sentiment_cases
  ├─ few_shot_system
  ├─ structured_output_system
  ├─ structured_output_expected_keys
  ├─ career_advisor_prompt
  ├─ analysis_schema
  └─ task_prompts
        ↓
load_prompt_cases()
        ↓
根据不同演示拼出不同 messages
        ↓
call_llm(messages, temperature)
        ↓
raw_result
        ├─ 直接打印                    ← Zero-shot / Few-shot / CoT / 任务型 Prompt
        ├─ normalize_sentiment_label() ← 语义正确 vs 格式稳定
        └─ parse_json_response()       ← 结构化输出
```

### 演示 1：Zero-shot 和 Few-shot，真正变化的是哪一段

```
同一条 review
  ↓
Zero-shot:
  system = "直接描述任务"
  user   = "评论原文"

Few-shot:
  system = "任务描述 + 多条示例"
  user   = "评论原文"
```

也就是说，**Few-shot 并没有改变模型，也没有改变 API，只是往 `system` 里额外塞了“模仿样板”**。

这也是为什么 Few-shot 好不好用，核心不在“示例多不多”，而在：

- 示例格式是否统一
- 示例标签是否稳定
- 示例和真实输入是否属于同一任务分布

### 演示 2：CoT 不是“更聪明的模型”，而是“更长的中间推理路径”

```
problem
  ↓
不用 CoT：
  user = "直接给出数字答案"

使用 CoT：
  system = "请一步步思考，列出计算过程"
  user   = problem
```

所以 CoT 的本质不是“换了一个算法”，而是你允许模型在输出前先铺开一条更长的文字推理链。

对新手来说，这里最容易忽略的一点是：**CoT 常常会提高正确率，但也几乎一定会增加 token 消耗和响应时长。**

### 演示 3：结构化输出有两段数据流，不是一段

```
原始文本 profile_text
  ↓
messages(system = JSON schema, user = 原文)
  ↓
raw_result（这里仍然只是字符串）
  ↓ extract_json_text()
cleaned_text
  ↓ json.loads()
Python dict
  ↓
data.get("name"), data.get("skills") ...
```

很多人第一次学结构化输出时会误以为：模型“返回 JSON”，程序里就已经是 dict 了。其实不是。**模型返回的永远先是字符串，哪怕它长得像 JSON。**

只有经过：

1. 去掉 Markdown 代码围栏
2. 再做 `json.loads()`

它才会真正变成 Python 能访问字段的字典对象。

### 演示 4：任务型 Prompt，本质是“同一份 user 数据，不同的处理指令”

```
同一篇 article
  ↓
不同 system prompt
  ├─ 总结
  ├─ 翻译
  ├─ 改写
  └─ 关键词提取
  ↓
4 次独立请求
  ↓
4 种不同结果
```

这和传统程序里“同一份输入文件，调用不同处理函数”非常像。区别只是：这里的“函数定义”是自然语言 prompt，而不是 Python 代码。

### 补充：`structured_chatbot.py` 的 Meta-prompt 数据流

```
conversation_history
  ↓
build_analysis_prompt(history)
  ↓
第二次 LLM 调用（temperature=0.0）
  ↓
raw_profile_json
  ↓
safe_parse_profile()
  ↓
render_profile()
```

这里最重要的认知是：`analyze` 不是“把上一轮回答再打印一遍”，而是**在已有对话之上，再发起一次独立的提取型请求**。所以它和主对话的区别有三点：

- 主对话追求自然交流，用 `temperature=0.7`
- 画像分析追求确定性，用 `temperature=0.0`
- 主对话输出给人看，分析阶段输出先给程序解析，再给人看

## 补充：常见错误排查图（Unit 2）

Unit 2 的问题，最适合按“输入设计问题”和“输出解析问题”两类来排。

### 排查总图

```
模型输出风格不稳定？
  ├─ system prompt 太模糊
  ├─ few-shot 示例彼此不一致
  ├─ user 输入格式和示例格式不一致
  └─ temperature 太高

Few-shot 没起作用？
  ├─ 示例太少
  ├─ 示例标签前后冲突
  ├─ 示例写在 user 而不是 system，语义边界不清晰
  └─ 目标样本和示例根本不是一类任务

结构化输出解析失败？
  ├─ raw_result 前后包了 ```json
  │    → 先过 extract_json_text()
  ├─ 模型多说了解释文字
  │    → 强化“只返回 JSON，不要任何其他文字”
  ├─ JSON 本身不合法
  │    → 做重试 / 校验 / response_format
  └─ 你把字符串当 dict 用了
       → 先 json.loads，再 data["field"]

明明 prompt 改了，结果没明显变化？
  ├─ 改的是低影响词句，不是任务约束本身
  ├─ temperature 太高，随机性盖过了 prompt 微调
  └─ 任务本身过于简单，本来就不容易拉开差异
```

### 结构化输出排错顺序

这是本单元最值得记住的一条排错路径：

```
先看 raw_result 原文
  ↓
再看 cleaned_text 是否清干净
  ↓
再看 json.loads() 是否成功
  ↓
最后才看字段值是否符合预期
```

为什么要这样？因为很多时候问题根本不在“模型理解错了”，而在更前面的解析层：

- 可能只是多了一层 ```json 围栏
- 可能只是末尾多了说明文字
- 可能只是字段名拼错了

如果你一看到 `JSONDecodeError` 就立刻去改 prompt，通常会把问题越改越乱。

### Prompt 调优时最容易犯的 4 个错误

**错误 1：同时改太多变量**  
你一口气同时改 system、示例、temperature、用户输入模板，最后结果变了，也不知道到底是哪一项起作用。

**错误 2：把 Few-shot 样例写成不同格式**  
比如一条是 `评论：... → 正面`，另一条又变成 `文本=... 标签=积极`。模型会学到混乱模式。

**错误 3：结构化输出只测“成功案例”**  
真正上线时最容易炸的是边缘输入，所以一定要看脏数据、长文本、缺字段案例。

**错误 4：把 Prompt 当“玄学咒语”**  
其实更有效的方法通常是：明确任务、统一格式、减少歧义、固定输出约束，而不是堆很多华丽措辞。


