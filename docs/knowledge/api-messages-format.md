# Messages 消息格式与多轮对话原理

> **关联单元**：[Unit 1 - LLM API 基础](../phase1/unit1-llm-api.md) | [Unit 6 - 记忆与上下文](../phase1/unit6-memory-context.md)  
> **前置知识**：[LLM 基础](llm-basics.md)

---

## 1. 这个概念是什么

**一句话**：`messages` 是你每次请求时递给 LLM 的"完整对话记录本"——一个 JSON 列表，每条记录说明"谁（`role`）说了什么（`content`）"。

```python
messages = [
    {"role": "system",    "content": "你是一个严谨的代码审查员"},
    {"role": "user",      "content": "帮我检查这段代码"},
    {"role": "assistant", "content": "我看了，有3个问题..."},
    {"role": "user",      "content": "第二个问题怎么修？"},
]
```

---

## 2. 为什么会有这个概念

**根本原因：LLM 是无状态的（stateless）。**

每次 API 调用都是独立的 HTTP 请求，服务端不保存任何会话状态。从服务器的视角看，每次请求都是"陌生人第一次来访"——它不认识你，不记得你们上次聊了什么。

**工程上为什么要设计成无状态**：

想象你开了一家 AI 服务公司，有 1 亿用户。如果每个用户的对话历史都存在服务器上，你需要多大的内存？而且用户下次请求可能随机落到 1000 台服务器中的任意一台——那台服务器没有他的历史，怎么办？

无状态设计解决了这个问题：**历史由客户端携带**，任何一台服务器都能处理任何一个请求，系统可以无限横向扩展。这就是为什么 ChatGPT 能支撑亿级用户并发。

---

## 3. 它解决什么问题

| 问题                             | 解法                          |
| -------------------------------- | ----------------------------- |
| LLM 每次调用"失忆"，无法多轮对话 | 每次请求携带完整历史列表      |
| 需要给 AI 设定角色和行为规则     | 列表首部放 `system` 消息      |
| 需要让 AI 知道它上一轮说了什么   | 把 `assistant` 消息追加进列表 |

**如果没有 `messages` 这层抽象**：你只能每次发一段拼接好的纯文本，模型无法区分"哪句是规则""哪句是用户说的""哪句是 AI 之前说的"，输出质量大幅下降。

---

## 4. 在 Unit 1 中如何体现

**`hello_llm.py`（单轮）**：每次只发 2 条消息，收 1 条回复：

```python
messages=[
    {"role": "system", "content": "你是一个友好的 AI 助手。回答不超过 80 字。"},
    {"role": "user",   "content": "介绍一下 LLM 是什么。"}
]
```

**`chatbot.py`（多轮）**：`conversation_history` 列表随每轮增长：

```
初始：      [system]                                          → 1 条
第1轮结束：  [system, user1, assistant1]                       → 3 条
第2轮结束：  [system, user1, ast1, user2, assistant2]          → 5 条
第 N 轮：    前面所有记录都带上                                → 2N+1 条
```

**每轮必须做这两步（缺一不可）**：

```python
# 开始前：加入用户的话
conversation_history.append({"role": "user", "content": user_input})

# 结束后：加入 AI 的回复（这一步最容易被漏掉！）
conversation_history.append({"role": "assistant", "content": full_reply})
```

---

## 5. 最小示例

**单轮调用（最简）**：

```python
from openai import OpenAI

client = OpenAI(...)

response = client.chat.completions.create(
    model="qwen3.5-plus",
    messages=[
        {"role": "user", "content": "天空是什么颜色？"}
    ],
    max_tokens=20,
)
print(response.choices[0].message.content)  # → "蓝色。"
```

**多轮对话（手动维护历史）**：

```python
history = []

# 第1轮
history.append({"role": "user", "content": "天空是什么颜色？"})
r1 = client.chat.completions.create(model=..., messages=history, max_tokens=20)
history.append({"role": "assistant", "content": r1.choices[0].message.content})

# 第2轮（AI 能参考第1轮语境）
history.append({"role": "user", "content": "那海洋呢？"})
r2 = client.chat.completions.create(model=..., messages=history, max_tokens=20)
# ← 此时发出去的 messages 有 3 条：user1 + assistant1 + user2
```

---

## 6. 常见误区

**误区1：以为 LLM 自动记住上轮对话**

❌ 绝对不会。不带历史 = 每次重置，AI 完全不知道你们之前说过什么。

```python
# ❌ 这样每次 AI 都不记得上轮
response = client.chat.completions.create(
    messages=[{"role": "user", "content": user_input}]  # 每次都只发这一条
)
```

**误区2：只在第一轮发 system，后续省略**

❌ 每次都要发完整列表（含 system）。`system` 不是"初始化配置"，是每次请求的一部分，省掉了 AI 就不知道自己的行为规则是什么。

**误区3：以为 messages 顺序不重要**

⚠️ 有讲究：`system` 通常放第一位；`user` 和 `assistant` 应交替出现；最后一条应该是 `user`（你当前的请求）。顺序混乱会让模型理解出错。

---

## 7. 新手最容易踩的坑

**坑1：漏掉追加 AI 的回复**

```python
# ❌ 只加了用户消息，忘了加 AI 回复
history.append({"role": "user", "content": user_input})
response = client.chat.completions.create(messages=history, ...)
# ← 这里漏了！history.append({"role": "assistant", "content": reply})

# 下一轮后果：AI 不知道自己上轮说了什么，对话出现逻辑断裂
# 而且这个 bug 非常隐蔽——程序不报错，只是对话质量变差
```

**坑2：流式输出时 full_reply 为空字符串**

```python
# ❌ 流式有 bug 时 full_reply 可能是 ""，不应该追加进历史
conversation_history.append({"role": "assistant", "content": full_reply})

# ✅ 加一个保护
if full_reply:
    conversation_history.append({"role": "assistant", "content": full_reply})
```

**坑3：历史无限增长，token 费用/上下文溢出**

每轮请求携带完整历史，`prompt_tokens` 每轮递增。聊 100 轮，第 100 轮的费用可能是第 1 轮的 100 倍，还会达到模型的上下文窗口上限（qwen3.5-plus 约 32K tokens）。

```python
# 滑动窗口：只保留最近 N 轮（system 消息必须保留）
MAX_TURNS = 10
if len(conversation_history) > MAX_TURNS * 2 + 1:
    conversation_history = (
        [conversation_history[0]]         # 保留 system
        + conversation_history[-(MAX_TURNS * 2):]  # 保留最近 N 轮
    )
```

---

## 8. Windows 学习时怎么理解 / 操作

Windows 和 Linux 在 `messages` 格式上完全无差异——它是纯粹的 Python 数据结构，跨平台一致。

Windows 下需要注意的一点：如果 `content` 里包含中文，在旧版终端（cmd.exe）中可能显示为乱码。

**解法**：用 PowerShell 或 VS Code 内置终端（默认 UTF-8）。或在脚本开头加：

```python
import sys
sys.stdout.reconfigure(encoding='utf-8')
```

---

## 9. Linux 生产环境下要注意什么

**上下文窗口管理是生产必须处理的问题**：

单次请求里 `messages` 的总 token 数不能超过模型上下文窗口限制。超出时 API 报错，整个对话终止。

生产策略（从简到复杂）：

| 策略         | 原理                           | 适用场景                       |
| ------------ | ------------------------------ | ------------------------------ |
| 滑动窗口     | 只保留最近 N 轮                | 一般对话，可接受丢失早期上下文 |
| 摘要压缩     | 把旧历史用 LLM 压缩成摘要      | 需要保留早期关键信息           |
| RAG 检索注入 | 不塞全量历史，只注入最相关片段 | 知识密集型场景（Unit 8）       |

**对话状态持久化**：

生产系统中 `conversation_history` 不能只存在 Python 进程内存里——进程重启就全丢了。应序列化到 Redis 或数据库，按 `session_id` 存取。

**无状态设计的分布式价值**：

LLM API 的无状态性使服务天然可水平扩展。你的每个请求可以落到不同的服务器节点上，因为所有"状态"（历史）都是你自己带过来的。

---

## 10. 与其他相关概念的关系

| 相关概念                           | 关系                                                           |
| ---------------------------------- | -------------------------------------------------------------- |
| `temperature` / `max_tokens`       | 控制 AI 基于 messages 生成回复时的行为参数                     |
| System Prompt / Prompt Engineering | `system` role 的 `content` 就是 system prompt                  |
| Function Calling / Tool Use        | 在 messages 里加入 `tool_calls` 和 `tool` role 消息            |
| RAG                                | 把检索到的相关文档注入到 messages 的 `user` 或 `system` 中     |
| LangChain Memory                   | 自动管理 messages 列表的框架级封装，底层逻辑与手动维护完全相同 |
| LangGraph 状态流转                 | 把 messages 作为图状态的一部分传递和更新                       |

---

## 11. 学完后应该记住什么

1. **`messages` 是列表，不是字符串**——每条有 `role`（角色）和 `content`（内容）
2. **LLM 是无状态的**——不带历史 = 失忆，每次 API 调用完全独立
3. **三种 role**：`system`（行为规则）/ `user`（你发的）/ `assistant`（AI 之前回的）
4. **多轮对话每轮必须追加两条**：用户消息 + AI 回复，一条都不能漏
5. **`system` 消息每次请求都要带上**，不是只发一次的"配置"
6. **历史越长 token 越多**——生产必须有截断策略
7. **对话状态存进程内存不可靠**——生产应序列化到持久存储（Redis/DB）
