# JSON 结构化输出模式

> **关联单元**：[Unit 2 - Prompt Engineering](../phase1/unit2-prompt-engineering.md) | [Unit 4 - Function Calling](../phase1/unit4-function-calling.md)  
> **前置知识**：[Prompt Engineering](prompt-engineering.md)

---

## 1. 这个概念是什么

**一句话**：让 LLM 输出你能直接用 `json.loads()` 解析的合法 JSON 字符串，而不是自由发挥的自然语言——这样你的程序才能可靠地处理 AI 的回复。

**三种方法（从简单到严格）**：

| 方法                                      | 稳定度 | 适用场景         |
| ----------------------------------------- | ------ | ---------------- |
| Prompt 约束 + 后处理清洗                  | 中等   | 学习、简单项目   |
| `response_format={"type": "json_object"}` | 高     | 支持该参数的服务 |
| Pydantic + `instructor` 库                | 极高   | 生产级字段校验   |

---

## 2. 为什么会有这个概念

LLM 训练在大量对话和 Markdown 文档上，它天然地倾向于把 JSON 放在代码块里、加解释文字、用不一致的 null 表示方式（null / "无" / "N/A" / 空字符串）。

如果不做约束，你想要的：

```json
{ "name": "张明", "age": 28, "skills": ["Python"] }
```

AI 可能给你：

````
以下是提取的结构化信息：

```json
{
  "name": "张明",
  "age": "28岁",
  "skills": "Python"
}
```
````

至少 3 个问题：外面有代码块、age 是字符串不是数字、skills 是字符串不是列表。

---

## 3. 它解决什么问题

| 问题                           | 解法                                             |
| ------------------------------ | ------------------------------------------------ |
| JSON 被代码块包裹              | 代码块清洗函数                                   |
| JSON 前后有多余文字            | 正则提取 `{...}` 或清洗头尾                      |
| 字段类型不一致（age 是字符串） | Prompt 里指定类型 + Pydantic 校验                |
| null 被写成 "无" / "N/A"       | Prompt 明确 `缺失用 null（JSON null，非字符串）` |
| 解析失败导致程序崩溃           | try/except + 重试 + 兜底默认值                   |

---

## 4. 在 Unit 2 中如何体现

`demo_structured_output()` 中的简历信息提取是本知识点的完整演示。现在 Unit 2 已经把“模型输出字符串 → 程序可消费对象”拆成了两个明确步骤：

````python
raw_result = call_llm(build_structured_output_messages(raw_text), temperature=0.0)
cleaned = extract_json_text(raw_result)     # 先清洗 Markdown 围栏 / 说明文字
profile = parse_json_response(raw_result)   # 再统一做 json.loads
````

这次优化后的重点不是“多写了一个工具函数”，而是把结构化输出里最容易出错的解析层显式暴露出来。这样学生能真正看清：

1. 模型先返回的是字符串，不是 dict
2. `extract_json_text()` 负责清洗
3. `parse_json_response()` 负责把清洗后的文本转成 Python 对象
4. `structured_chatbot.py` 的画像分析也复用了同一层解析思路

Unit 2 的实现仍然是“最小可工作版本”，生产使用请参考本文档第 5 节的健壮版本。

---

## 5. 最小示例（由简到健壮）

### 基础版（学习用）

```python
import json
from openai import OpenAI

def extract_info_basic(text: str) -> dict:
    system = """只返回JSON，格式：
{"name": "姓名", "age": 数字或null, "skills": ["技能列表"]}"""

    raw = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": system},
            {"role": "user",   "content": text},
        ],
        temperature=0.0,
        extra_body={"enable_thinking": False},
    ).choices[0].message.content.strip()

    return json.loads(raw)  # ← 没有错误处理，演示用
```

### 健壮版（生产推荐）

````python
import json
import re
import logging

def parse_json_response(raw: str) -> dict:
    """
    健壮的 JSON 解析，处理 LLM 常见的格式问题。
    按顺序尝试多种清洗策略。
    """
    text = raw.strip()

    # 策略1：去掉 ``` 代码块包裹（最常见）
    if "```" in text:
        parts = text.split("```")
        for part in parts[1::2]:            # 奇数索引是代码块内容
            part = part.lstrip("json\n").strip()
            if part:
                text = part
                break

    # 策略2：提取第一个 {...} 块（AI 在 JSON 前后加了说明文字）
    if not text.startswith("{") and not text.startswith("["):
        match = re.search(r'\{.*\}|\[.*\]', text, re.DOTALL)
        if match:
            text = match.group()

    return json.loads(text)


def extract_json_with_retry(
    messages: list,
    max_retries: int = 3,
    fallback: dict = None
) -> dict:
    """
    带重试的 JSON 提取。失败时返回 fallback（默认空字典）。
    """
    for attempt in range(max_retries):
        raw = call_llm(messages, temperature=0.0)
        try:
            return parse_json_response(raw)
        except (json.JSONDecodeError, ValueError) as e:
            logging.warning(
                f"JSON 解析失败 (第{attempt+1}/{max_retries}次): {e}\n"
                f"原始输出（前200字）: {raw[:200]}"
            )
            if attempt < max_retries - 1:
                import time
                time.sleep(0.5 * (2 ** attempt))   # 指数退避：0.5s, 1s, 2s
    logging.error(f"连续 {max_retries} 次 JSON 解析均失败")
    return fallback if fallback is not None else {}
````

---

## 6. 常见误区

**误区1：`response_format={"type": "json_object"}` 会保证字段结构正确**

❌ 不对。它只保证输出是合法 JSON，不保证你的 `name`、`age`、`skills` 字段都存在且类型正确。仍需要在 Prompt 里嵌入 schema，并在代码里做字段校验。

```python
# response_format 只保证合法 JSON
response = client.chat.completions.create(
    model=MODEL,
    messages=messages,
    response_format={"type": "json_object"},  # 要求 prompt 里含 "JSON" 字样
)
data = json.loads(response.choices[0].message.content)
# 但 data["age"] 可能不存在，或是字符串而非数字！
```

**误区2：JSON schema 越复杂，AI 越能严格遵守**

❌ 反向效果。Schema 越嵌套复杂，AI 失败率越高。生产建议：扁平结构，层级不超过 2 层。

**误区3：Prompt 里写了"只返回JSON"就万无一失**

❌ AI 不是 100% 服从。约束能大幅降低失败率（从 30% 降到 5%），但不能降到 0%。try/except 是必须的。

---

## 7. 新手最容易踩的坑

**坑1：在 Prompt 里用 `None` 而不是 `null`**

```python
# ❌ Python 的 None 是 JSON 里的 null，别搞混
system = '{"age": None 或数字}'     # AI 可能输出 None（Python 语法），json.loads 会报错

# ✅ 明确写 JSON 的 null
system = '{"age": null 或数字}'     # AI 输出 null，json.loads 正确解析为 None
```

**坑2：用 `split("```")[1]` 取代码块内容，但实际只有一个 ` ``` ` 导致 IndexError**

````python
# ❌ 危险：如果 raw 里只有一个 ``` (开始没结束)，split 结果只有 2 个元素
#    split("```")[1] 可能是 "json\n{...}" 也可能是空字符串
cleaned = raw.split("```")[1]

# ✅ 用上面的健壮版 parse_json_response，通过 parts[1::2] 安全遍历
````

**坑3：不加 `temperature=0.0` 做信息提取**

信息提取的"答案"已经在原文本里，高 temperature 会让 AI 在空字段"补充猜测值"，破坏结果可靠性。

```python
# ❌
result = extract_json("...", temperature=0.7)    # AI 可能"发挥"

# ✅
result = extract_json("...", temperature=0.0)    # 确定性输出
```

**坑4：没为 `expected_salary` 这类字段处理多格式**

AI 可能返回 `"25k-30k"` 或 `"25000-30000"` 或 `"月薪25k"`——调用者需要自己归一化或在 Prompt 里指定格式：

```python
system = """JSON格式：
{
  "expected_salary_min": 数字（月薪，单位元）或null,
  "expected_salary_max": 数字（月薪，单位元）或null
}"""
```

---

## 8. Windows 学习时怎么理解 / 操作

JSON 解析本身跨平台一致，Windows 下无特殊操作。调试技巧：

```powershell
# 快速测试 JSON 提取效果
python -c "
import json
raw = '{\"name\": \"张明\", \"age\": 28}'
data = json.loads(raw)
print(data['name'], data['age'])
"
```

如果想查看 AI 返回的原始文本（方便调试清洗逻辑）：

````python
print(f"=== 原始输出 ===\n{repr(raw_result)}\n================")
# repr() 会显示 \n 和 ``` 这些特殊字符，方便判断清洗逻辑是否覆盖了
````

---

## 9. Linux 生产环境下要注意什么

### 必须有结构化日志

生产中 JSON 解析失败需要留下可以排查的日志：

```python
import logging
import json

logger = logging.getLogger(__name__)

def extract_safe(messages: list) -> dict:
    raw = call_llm(messages, temperature=0.0)
    try:
        return parse_json_response(raw)
    except (json.JSONDecodeError, ValueError) as e:
        logger.error(
            "json_parse_failed",
            extra={
                "error": str(e),
                "raw_length": len(raw),
                "raw_preview": raw[:500],
                "messages_count": len(messages),
            }
        )
        return {}
```

### 生产级方案：`instructor` + Pydantic

当 JSON 提取是核心业务逻辑时（不能容错），用 Pydantic 做字段级类型检验：

```python
from pydantic import BaseModel, Field
from typing import Optional, List
import instructor

# 用 instructor 给 openai 客户端打补丁
client = instructor.patch(OpenAI(...))

class ResumeInfo(BaseModel):
    name: str
    age: Optional[int] = Field(default=None, ge=0, le=120)
    skills: List[str] = Field(default_factory=list)
    expected_salary: Optional[str] = None

# 一行替代 Prompt + 解析 + 校验
info, _ = client.chat.completions.create_with_completion(
    model=MODEL,
    response_model=ResumeInfo,        # ← 直接指定 Pydantic 模型
    messages=[...],
)
# info.name, info.age, info.skills 保证是正确类型
```

### 异步批量提取（高吞吐场景）

```python
import asyncio
from openai import AsyncOpenAI

async_client = AsyncOpenAI(...)

async def extract_batch(texts: list) -> list:
    tasks = [
        async_client.chat.completions.create(
            model=MODEL, messages=make_extract_messages(text),
            temperature=0.0, extra_body={"enable_thinking": False},
        )
        for text in texts
    ]
    responses = await asyncio.gather(*tasks, return_exceptions=True)
    results = []
    for r in responses:
        if isinstance(r, Exception):
            results.append({})
        else:
            try:
                results.append(parse_json_response(r.choices[0].message.content))
            except Exception:
                results.append({})
    return results
```

---

## 10. 与其他相关概念的关系

| 相关概念               | 关系                                                              |
| ---------------------- | ----------------------------------------------------------------- |
| Few-shot               | 在 Prompt 里给 JSON 输出示例，是 Few-shot 的一种应用              |
| `temperature`          | JSON 提取固定用 0.0，减少 AI "发挥"                               |
| `response_format`      | API 层面的 JSON 强制，与 Prompt 约束互补                          |
| Pydantic               | 字段级类型校验，是 Prompt 约束之后的第二道防线                    |
| `instructor` 库        | 把 Pydantic 与 OpenAI API 整合，做结构化输出的最健壮方案          |
| LangChain OutputParser | 对 parse_json_response() 的框架封装，同等原理                     |
| Function Calling       | 另一种获取结构化输出的方式，AI 以调用函数的形式返回参数（Unit 4） |

---

## 11. 学完后应该记住什么

1. **AI 不会 100% 返回合法 JSON**——try/except 是必须的，不是可选的
2. **三种清洗场景**：① 代码块包裹；② JSON 前后有文字；③ 字段类型/格式不一致
3. **`parse_json_response()` 两步策略**：先去掉 ` ``` ` 代码块，再正则提取 `{...}`
4. **JSON 提取必须用 `temperature=0.0`**
5. **Prompt 里写 `null` 不是 `None`**（JSON vs Python）
6. **嵌套越深失败率越高**——keep it flat（保持扁平结构）
7. **生产三件套**：① Prompt 约束+schema ② try/except+重试 ③ Pydantic 字段校验
8. **`response_format`** 只保证合法 JSON，不保证字段正确——两者需要配合使用
9. **能 `json.loads()` 成功不等于字段可用**：程序还要继续检查字段是否缺失、类型是否符合预期

