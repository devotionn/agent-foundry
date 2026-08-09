# Prompt Engineering — 提示词工程完全指南

> **关联单元**：[Unit 2 - Prompt Engineering 实战](../phase1/unit2-prompt-engineering.md)  
> **关联项目**：[phase1-foundations/unit2-prompt-engineering](../../projects/phase1-foundations/unit2-prompt-engineering/)  
> **前置知识**：[LLM 基础](llm-basics.md)、[Messages 格式](api-messages-format.md)

---

## 1. 这个概念是什么

**一句话**：Prompt Engineering 是设计你发给 LLM 的输入（messages 列表），让它更稳定、更准确地产生你想要的输出。

它不是"跟 AI 说话的技巧"，而是一套有方法论的工程实践——可测试、可迭代、可版本管理。

**三大核心策略**：

| 策略 | 一句话 | 适用场景 |
|------|--------|---------|
| **Zero-shot** | 只告诉 AI 做什么，不给示例 | 简单、常见任务 |
| **Few-shot** | 给 2~5 个示例，让 AI 模仿格式 | 需要固定格式、AI 不熟悉的任务 |
| **Chain-of-Thought** | 让 AI 先写推理步骤，再给结论 | 数学计算、逻辑推理 |

---

## 2. 为什么会有这个概念

LLM 是"续写机器"：它根据输入 tokens 预测后续 tokens 的概率分布。它不"理解"你的意思，而是在预测"接下来最可能出现什么"。

这意味着：
- **你的 Prompt 就是它"续写"的起点**——起点设计好了，后续就对
- **格式示例 = 格式约束**——给 AI 看"→ 正面"这样的示例，它会模仿输出相同格式
- **推理步骤 = 中间 token**——让 AI 写出推理，相当于把"草稿纸"变成输入，后续结论 token 更准确

Prompt Engineering 就是利用 LLM 工作原理，设计最有效的输入上下文。

---

## 3. 它解决什么问题

| 没有 PE 的痛苦 | 有了 PE 之后 |
|--------------|------------|
| AI 回答忽长忽短，格式随机 | Few-shot 示例锁定格式 |
| 同样的问题每次答案结构不同 | System Prompt + 格式约束，结构稳定 |
| 复杂推理题 AI 经常算错 | CoT 让 AI 写出计算过程，准确率提升 |
| JSON 提取字段命名不一致 | Prompt 里内嵌 schema，字段固定 |
| AI 聊着聊着跑题了 | 约束规则（System Prompt 第四要素）拉回来 |

---

## 4. 在 Unit 2 中如何体现

**`build_sentiment_messages()`** — 把 Zero-shot / Few-shot 的差异明确落在 `messages` 构造层，而不是“凭感觉改 Prompt”

**`normalize_sentiment_label()`** — 区分“语义答对了”和“输出格式稳定了”，这是 Prompt 调优时非常重要的两个维度

**`demo_chain_of_thought()`** — 相同问题，有无 CoT 的结果差异

**`parse_json_response()`** — Prompt 内嵌 JSON schema 之后，还要有统一的解析入口把模型字符串安全转成 Python 对象

**`demo_task_prompts()`** — 字典驱动的多任务 Prompt，体现 Prompt 模板化

**`CAREER_ADVISOR_PROMPT`** — System Prompt 四要素实战

**`build_analysis_prompt()` / `analyze_conversation()`** — Meta-prompt：把已有对话再转换成一份“分析型输入”发给模型

---

## 5. 最小示例

### Zero-shot

```python
messages = [
    {"role": "system", "content": "判断文本情感：正面/负面/中性。只输出标签。"},
    {"role": "user",   "content": "这款手机真的太棒了！"},
]
# → "正面"（有时会是"情感：正面"，格式不稳定）
```

### Few-shot

```python
messages = [
    {"role": "system", "content": """情感分析。示例：
太好吃了！→ 正面
等了一个月 → 负面
一般般吧  → 中性"""},
    {"role": "user",   "content": "这款手机真的太棒了！"},
]
# → "正面"（稳定，因为 AI 会模仿"→ 正面"格式）
```

### Chain-of-Thought

```python
messages = [
    {"role": "system", "content": "一步步思考，写出计算过程，最后给答案。"},
    {"role": "user",   "content": "3人×800元/天 + 2人×700元/天，工作10天，总费用？"},
]
# AI 先输出：
# 后端：3×800×10 = 24000
# 前端：2×700×10 = 14000
# 合计：38000元
```

### System Prompt 四要素

```python
system = """你是"产品助手"，专注于帮用户了解本公司产品。  ← 角色定义

擅长解答：
- 产品功能和使用方法                           ← 任务范围
- 价格和促销信息
- 售后和退换货政策

回复风格：
- 简洁友好，每次不超过 100 字                  ← 输出格式
- 不确定的信息主动提示用户联系客服

限制：不讨论竞品，不谈论公司内部事务。           ← 约束规则"""
```

---

## 6. 常见误区

**误区1：Prompt Engineering 是"玄学"，靠感觉**

❌ 不是。有方法论：明确需求 → 写 Prompt → 测试输出 → 量化评估（格式合规率/准确率）→ 迭代。这是工程，不是魔法。

**误区2：Prompt 越长越好**

❌ 不对。Prompt 过长会：① 消耗更多 token（成本上升）；② 重要信息被"稀释"（AI 注意力有限）。每个字都要有价值。

**误区3：一个 Prompt 搞定所有任务**

❌ 不现实。不同任务特性不同——推理题要 CoT、格式要求高的要 Few-shot、简单问答用 Zero-shot。应该针对任务定制。

**误区4：Few-shot 示例越多越好**

❌ 2~5 个通常足够。太多的示例会把你想要预测的内容的 context 变成大量历史对话，反而增加噪音。

**误区5：把 System Prompt 硬编码在代码里，不管不问**

❌ 生产系统中 Prompt 需要版本管理、A/B 测试、监控——应该当成"软件配置"来管理。

---

## 7. 新手最容易踩的坑

**坑1：不做 try/except，JSON 解析失败直接崩溃**

```python
# ❌ 危险：一旦 AI 在 JSON 外加了多余文字，程序崩溃
data = json.loads(ai_output)

# ✅ 正确
try:
    data = json.loads(cleaned_output)
except json.JSONDecodeError as e:
    logging.error(f"JSON 解析失败: {e}, 原始输出: {ai_output[:200]}")
    data = {}  # 兜底，不崩溃
```

**坑2：对话任务和提取任务用了相同的 temperature**

```python
# ❌ 提取任务用了 0.7，AI 开始"发挥"
result = call_llm(extraction_messages, temperature=0.7)

# ✅
result = call_llm(extraction_messages, temperature=0.0)  # 提取/分类：要确定性
answer = call_llm(dialog_messages, temperature=0.7)      # 对话/创作：要灵活性
```

**坑3：Zero-shot 对下游有格式要求时不做后处理**

Zero-shot 的"正面"/"这条评论是正面的"/"positive" 都是可能的输出。如果你要把结果跟 `"正面"` 做字符串比对，必须加归一化处理：

```python
# 简单归一化
result = result.strip().replace("情感：", "").replace("情感:", "")
# 或者用 Few-shot 从源头锁定格式（更推荐）
```

**坑4：把示例放到 user 消息里而不是 system**

```python
# ⚠️ 可以但非最优：示例在 user 里
messages = [
    {"role": "user", "content": "示例：太好了→正面\n太差了→负面\n现在分析：这手机真好！"},
]

# ✅ 更清晰：示例在 system 里（优先级更高）
messages = [
    {"role": "system", "content": "情感分析。示例：\n太好了→正面\n太差了→负面"},
    {"role": "user",   "content": "这手机真好！"},
]
```

---

## 8. Windows 学习时怎么理解 / 操作

Prompt Engineering 本身与操作系统无关——它是纯 Python 逻辑。Windows 下需要注意的是：

**运行时中文输出显示正常**：VS Code 内置终端默认 UTF-8，中文示例输出没问题。如果用旧版 cmd.exe，可能乱码，改用 PowerShell。

**调试 Prompt 的有效方式**：直接改 `-c` 中的内容交互式测试，不用每次写文件：

```powershell
cd C:\path\to\agent-foundry
.venv-course\Scripts\Activate.ps1
python -c "
from openai import OpenAI
import os
from dotenv import load_dotenv
load_dotenv()
client = OpenAI(api_key=os.getenv('DASHSCOPE_API_KEY'), base_url=os.getenv('BASE_URL', 'https://dashscope.aliyuncs.com/compatible-mode/v1'))
r = client.chat.completions.create(model='qwen-plus', messages=[{'role':'user','content':'你好'}], max_tokens=50, extra_body={'enable_thinking':False})
print(r.choices[0].message.content)
"
```

---

## 9. Linux 生产环境下要注意什么

### Prompt 版本管理

生产环境中 Prompt 不能硬编码在代码里：

```
项目结构（生产推荐）：
  prompts/
    career_advisor_v1.txt
    career_advisor_v2.txt       ← 新版本 A/B 对比
    json_extractor.txt
  src/
    chatbot.py                  ← 从文件加载 Prompt
```

```python
# 生产中动态加载 Prompt
import pathlib

def load_prompt(name: str, version: str = "v1") -> str:
    path = pathlib.Path(f"prompts/{name}_{version}.txt")
    return path.read_text(encoding="utf-8")

CAREER_PROMPT = load_prompt("career_advisor", version=os.getenv("PROMPT_VERSION", "v1"))
```

### JSON 提取必须加重试

```python
def extract_json_robust(messages: list, max_retries: int = 3) -> dict:
    for attempt in range(max_retries):
        raw = call_llm(messages, temperature=0.0)
        try:
            return parse_json_response(raw)
        except (json.JSONDecodeError, ValueError) as e:
            logging.warning(f"JSON 解析失败 (第{attempt+1}/{max_retries}次): {e}")
            if attempt < max_retries - 1:
                time.sleep(0.5 * (2 ** attempt))  # 指数退避
    raise RuntimeError(f"连续 {max_retries} 次 JSON 解析失败")
```

### Prompt 评估流水线

生产级 Prompt 优化不靠"感觉"，需要：

```python
def evaluate_prompt(prompt: str, test_cases: list) -> dict:
    """
    test_cases: [{"input": "...", "expected": "正面"}, ...]
    """
    results = [
        call_llm([{"role": "system", "content": prompt},
                  {"role": "user",   "content": case["input"]}])
        for case in test_cases
    ]
    accuracy = sum(r == c["expected"] for r, c in zip(results, test_cases)) / len(test_cases)
    return {"accuracy": accuracy, "results": results}
```

### Prompt Injection 防御（生产必须）

```python
# ❌ 危险：用户输入直接进入 system
system = f"你是助手。用户的信息是：{user_input}"  # 可被注入

# ✅ 安全：user 内容通过 role 隔离
messages = [
    {"role": "system", "content": "你是助手。分析用户提交的信息。"},
    {"role": "user",   "content": user_input},  # 保持隔离
]
```

---

## 10. 与其他相关概念的关系

| 相关概念 | 关系 |
|---------|------|
| `messages` 格式 | Prompt 策略的实现载体，所有策略都在 messages 里体现 |
| `temperature` | 控制输出随机性，提取任务用 0.0，对话任务用 0.7 |
| System Prompt | `system` role 的内容 = 角色定义+任务范围+格式+约束 |
| Function Calling | 在 Prompt 中描述工具的结构化接口（Unit 4）|
| LangChain | 对 `call_llm()` 模式的框架级标准化，内置 Prompt 模板管理 |
| RAG | 把检索到的相关文档注入到 messages 中，是 Prompt Engineering 的延伸 |
| Agent | System Prompt 定义 Agent 的推理方式和工具使用规范 |
| Meta-prompt | 用 LLM 生成或优化其他 LLM 的 Prompt，或分析 LLM 的输出 |

---

## 11. 学完后应该记住什么

1. **选策略口诀**：简单用 zero，格式用 few，推理用 CoT
2. **Few-shot 的秘密**：示例放在 system 里，AI 会"续写"相同格式
3. **CoT 原理**：把草稿纸变成输入——中间步骤成为结论 token 的条件
4. **System Prompt 四要素**：角色 + 任务范围 + 输出格式 + 约束规则，缺一行为不可控
5. **JSON 输出三件套**：① Prompt 强约束 + schema；② 代码块清洗；③ try/except 兜底
6. **temperature 规则**：提取/分类 → `0.0`；对话/创作 → `0.5~0.7`
7. **Meta-prompt**：一个 API 调用的输出，可以作为另一个 API 调用的输入
8. **Prompt 是代码**：应版本管理、A/B 测试、量化评估，不是随手写的字符串
9. **一次只改一个变量**：改 Prompt 时优先控制变量，否则你无法判断究竟是哪一处改动起作用
10. **语义正确 ≠ 格式正确**：分类、标签、JSON 提取都要把“模型理解对了”与“程序可直接消费”分开看

