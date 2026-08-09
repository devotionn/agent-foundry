# Phase 1 / Unit 1 — 第一次跟 AI 说话：LLM API 基础

**阶段**：Phase 1 重建基础  
**项目代码**：[phase1-foundations/unit1-llm-api](../../projects/phase1-foundations/unit1-llm-api/)  
**主动实验**：[先做 Unit 01 starter，再按步骤读取测试反馈](../../labs/unit01-llm-api/README.md)

**前置单元**：无（这是起点）

> **本教程双层目标**  
> **第一层（Windows 本地）**：带你在 Windows 上把代码跑起来，理解每行代码在干什么。  
> **第二层（Linux 生产认知）**：告诉你哪些写法是"本地学习方便"，哪些才是"进生产环境的正确姿势"。  
> 默认终端：**PowerShell**（VS Code 中按 `` Ctrl+` `` 打开）

---

## 目录

1. [这节课要做什么](#1-这节课要做什么)
2. [先建立整体认知](#2-先建立整体认知)
3. [环境准备](#3-环境准备)
4. [项目文件说明](#4-项目文件说明)
5. [安装与运行](#5-安装与运行)
6. [核心代码逐段讲解](#6-核心代码逐段讲解)
7. [一个最小可运行完整示例](#7-一个最小可运行完整示例)
8. [为什么这么设计](#8-为什么这么设计)
9. [新手检查清单](#9-新手检查清单)
10. [实战小贴士](#10-实战小贴士)
11. [常见问题与排错指南](#11-常见问题与排错指南)
12. [学完后的下一步学习路径](#12-学完后的下一步学习路径)
13. [附录：面试高频考点](#附录面试高频考点)
14. [补充：测试数据与离线验证](#补充测试数据与离线验证)
15. [补充：请求级数据流拆解](#补充请求级数据流拆解按一次真实请求看)
16. [补充：常见错误排查图](#补充常见错误排查图unit-1)

---
## 1. 这节课要做什么

你将在本节课结束时，拥有一个能真正运行的 AI 对话程序。

**具体来说：**

- 运行 `hello_llm.py`，让 AI 回答你的问题，亲眼看到"打字机效果"的流式输出
- 运行 `chatbot.py`，和"小智"——一位 AI 导师——进行真正的多轮对话
- 理解整个过程的底层逻辑：你发出的是什么，AI 收到的是什么，返回的又是什么

**预计时间**：第一次全部跑通约 20 分钟；理解所有知识点约 60 分钟。

> **如果你完全没接触过 AI 编程**：没关系，这节课不需要任何 AI 知识。你只需要会运行 Python 脚本。整个过程跟"调用任意第三方 API（比如天气查询 API）"一样，不神秘。

---

## 2. 先建立整体认知

在写任何代码前，先建立一个心智模型。**LLM API 的整个工作流程，本质上就是这样：**

```
你                    API 服务器              LLM 模型
 |                         |                      |
 |  ① 发送 HTTP POST 请求  |                      |
 |  （里面包含你的消息）   |                      |
 |------------------------>|                      |
 |                         |  ② 把消息交给模型   |
 |                         |--------------------> |
 |                         |                      |  ③ 计算"下一个词"
 |                         |                      |     再"下一个词"...
 |                         |  ④ 返回生成的文字   |
 |                         |<-------------------- |
 |  ⑤ 你收到 JSON 格式的回复|                    |
 |<------------------------|                      |
```

**三个关键类比：**

**类比1：LLM 是超级文字接龙机器**  
你给它一段话，它不断预测"下一个最可能的词"，一个字一个字地生成回复。它不理解意思，它只是非常擅长预测。

**类比2：API 是专属电话线**  
你不需要知道模型运行在哪台服务器上、用了多少 GPU。你只需要拨通这根"电话线"（API），说你要说的，等它回答。

**类比3：messages 列表是"对话记录本"**  
设想你和朋友在餐厅吃饭，服务员每次来都必须重新翻看这本记录本才知道你们聊过什么——因为服务员本身没有记忆。你每次说话，就往本子里加一条；AI 每次回答，也往本子里加一条。每次请求都要把整本本子一起发过去。

---

## 3. 环境准备

### Step 1：创建 .env 文件（存放你的 API 密钥）

**`.env` 文件**是一个纯文本配置文件，专门用来存放密钥等敏感信息，绝对不要写进代码里。

> **⚠️ Windows 陷阱**：用资源管理器"新建文本文档"会产生 `.env.txt`（Windows 默认隐藏扩展名）——`load_dotenv()` 找不到这个文件，程序静默失败，读到 `None`。必须用命令行创建：

```powershell
cd C:\path\to\agent-foundry
New-Item -Name ".env" -ItemType File

# 验证文件名（应显示 .env，不是 .env.txt）
Get-ChildItem -Name -Force
```

然后用 VS Code 打开 `.env`（左侧文件树可见），填入以下内容并保存：

```
DASHSCOPE_API_KEY=sk-xxxxxxxxxxxxxxxxxxxx
BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
DEFAULT_MODEL=qwen-plus
```

把 `sk-xxxxxxxxxxxxxxxxxxxx` 替换成你的真实 API Key。

> 💡 **`BASE_URL` 从哪里找？** 登录阿里云百炼控制台 → 「API-KEY 管理」页面 → 点击「调用示例」查看 endpoint 地址。

> **`.env` 永远不要提交 Git！** 一旦泄露，别人可以用你的账号刷 API 费用。项目已在 `.gitignore` 里配置了忽略规则。

### Step 2：激活虚拟环境并安装依赖

```powershell
cd C:\path\to\agent-foundry
.venv-course\Scripts\Activate.ps1
```

> **首次遇到「无法加载文件…因为在此系统上禁止运行脚本」？** 执行一次即可：
>
> ```powershell
> Set-ExecutionPolicy RemoteSigned -Scope CurrentUser
> ```
>
> 激活成功后，命令提示符前会出现 `(.venv-course)` 前缀。

安装本单元依赖：

```powershell
python -m pip install -c requirements/course-constraints.txt -r requirements/base.txt
```

### Step 3：项目目录结构确认

```
my-first-agent/               ← 项目根目录（.env 放这里）
├── .env                      ← API 密钥（你刚创建的）
└── projects/
    └── phase1-foundations/
        └── unit1-llm-api/
            ├── hello_llm.py  ← 先跑这个
            └── chatbot.py    ← 再跑这个
```

---

## 4. 项目文件说明

本单元共有两个代码文件，建议**按顺序学习**：

| 文件           | 功能                                              | 学习顺序 | 运行方式              |
| -------------- | ------------------------------------------------- | -------- | --------------------- |
| `hello_llm.py` | 基础 API 调用 + 参数实验，自动执行 3 个演示后退出 | **先学** | `python hello_llm.py` |
| `chatbot.py`   | 多轮对话机器人"小智"，交互式                      | **后学** | `python chatbot.py`   |

**两个文件的关系**：`hello_llm.py` 是"看实验"，帮你看懂 API 每个部分；`chatbot.py` 是"用起来"，把所有知识组合成一个真实的对话程序。

---

## 5. 安装与运行

### 第一次运行 hello_llm.py

确保终端在项目根目录且虚拟环境已激活（提示符前显示 `(.venv-course)`）：

```powershell
cd C:\path\to\agent-foundry
python projects\phase1-foundations\unit1-llm-api\hello_llm.py
```

**正常需要等待约 5～15 秒**（网络请求）。成功后你会看到：

```
====================================================
  演示 1：第一次调用 LLM API + 响应结构
====================================================

[问] 用一句话介绍你自己，然后简单说说 LLM 是什么。

[答]
我是一个友好的 AI 助手，LLM 是大语言模型...

--- response 对象关键字段 ---
  .model                             : qwen-plus
  .choices[0].finish_reason          : stop
    'stop'   = 正常结束
    'length' = 被 max_tokens 截断，需增大上限
  .usage.prompt_tokens               : 35
  .usage.completion_tokens           : 87
  .usage.total_tokens                : 122

====================================================
  演示 2：temperature 参数对比
====================================================
...（3 种 temperature 的输出对比）...

====================================================
  演示 3：流式输出（stream=True）
====================================================
[答（流式）] API 就是...（文字逐字打出）

====================================================
  [DONE] Unit 1 hello_llm.py 全部演示完成
  下一步：运行 chatbot.py 体验多轮对话
====================================================
```

看到 `[DONE]` → **第一个文件跑通了！** 🎉

### 第一次运行 chatbot.py

```powershell
python projects\phase1-foundations\unit1-llm-api\chatbot.py
```

你会看到：

```
=======================================================
  小智 AI 导师 — 多轮对话
=======================================================
  输入 'quit'    退出
  输入 'history' 查看当前对话历史条数和预览
  输入 'clear'   清空历史重新开始
-------------------------------------------------------

[你]
```

输入任意问题，AI 会实时流式回复。

---

## 6. 核心代码逐段讲解

### 6.1 客户端初始化（两个文件都有）

```python
import os
from pathlib import Path
from openai import OpenAI
from dotenv import load_dotenv

# 找到项目根目录，加载 .env 文件
ROOT_DIR = Path(__file__).parent.parent.parent.parent
load_dotenv(dotenv_path=ROOT_DIR / ".env")

# 创建"电话线"（客户端对象）
client = OpenAI(
    api_key=os.getenv("DASHSCOPE_API_KEY"),
    base_url=os.getenv("BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1"),
)
```

**这段代码做了什么？**

1. `Path(__file__).parent.parent.parent.parent` — 从当前文件出发，往上走4层目录，找到项目根目录（`.env` 就在那里）。层级关系是：
   ```
   hello_llm.py → unit1-llm-api/ → phase1-foundations/ → projects/ → my-first-agent/
   ```
2. `load_dotenv(...)` — 读取 `.env` 文件，把里面的变量塞进环境变量。这样之后 `os.getenv("DASHSCOPE_API_KEY")` 就能取到你的 Key。
3. `OpenAI(api_key=..., base_url=...)` — 创建客户端对象。`api_key` 是你的通行证，`base_url` 告诉程序把请求发到哪里。

**为什么要用 `os.getenv` 而不直接写 Key？**  
如果你直接在代码里写 `api_key="sk-xxxxx"`，一旦代码传给别人或者上传 GitHub，Key 就泄露了。`.env` 文件把它藏起来，只存在你本地。

**"阿里百炼"为什么可以用 OpenAI 的库？**  
阿里百炼兼容了 OpenAI 协议，所以你只需要把 `base_url` 换成它的服务器地址，其他代码一字不动。这就是"OpenAI 兼容协议"的价值。以后换任何厂商，只改这两行：

| 厂商               | 模型示例         | base_url                                            |
| ------------------ | ---------------- | --------------------------------------------------- |
| 阿里百炼（本项目） | `qwen-plus`      | `https://dashscope.aliyuncs.com/compatible-mode/v1` |
| DeepSeek           | `deepseek-chat`  | `https://api.deepseek.com`                          |
| 月之暗面（Kimi）   | `moonshot-v1-8k` | `https://api.moonshot.cn/v1`                        |
| OpenAI 官方        | `gpt-4o`         | `https://api.openai.com/v1`                         |

---

### 6.2 基础调用（demo_hello）

```python
response = client.chat.completions.create(
    model=MODEL,                              # 用哪个模型
    messages=[
        {
            "role": "system",
            "content": "你是一个友好的 AI 助手。回答要简洁清晰，不超过 80 字。"
        },
        {
            "role": "user",
            "content": "用一句话介绍你自己，然后简单说说 LLM 是什么。"
        }
    ],
    temperature=0.7,                          # 创意程度：0~1
    max_tokens=200,                           # 最多输出 200 个 token
    extra_body={"enable_thinking": False},    # 关闭思维链，节省 ~90% token
)

# 取出 AI 的回复文字（最常用的操作）
reply = response.choices[0].message.content
```

**`messages` 列表是什么？**

这是整个 LLM 对话的核心数据结构。它是一个列表，里面每个元素代表"一条消息"：

```python
messages = [
    {"role": "system",    "content": "你是一个专业助手"},        # 幕后规则（AI 优先遵守）
    {"role": "user",      "content": "你好"},                    # 用户说的话
    {"role": "assistant", "content": "你好！有什么能帮你？"},     # AI 之前说的话
    {"role": "user",      "content": "LLM 是什么？"},             # 用户最新的问题
]
```

三种角色：

- **`system`**（系统角色）：就是 AI 的"上岗说明书"，告诉它是谁、怎么回答。用户看不到这条，但 AI 会优先遵守。
- **`user`**（用户角色）：你说的话。
- **`assistant`**（助手角色）：AI 之前说的话，用来维持"记忆"（详见 6.4 节）。

**`extra_body={"enable_thinking": False}` 是做什么的？**

qwen3 系列模型默认会开启思维链（Chain-of-Thought），在内部做大量推理，产生隐藏的 `<think>...</think>` 内容。这部分内容也会消耗 token，导致费用暴增。关闭前后对比：

```
enable_thinking: True（默认）  → 968 tokens
enable_thinking: False（关闭） → 98 tokens
节省：约 90%！
```

建议始终加上这一行。

---

### 6.3 解析响应对象（response）

`demo_hello()` 会把响应对象的关键字段都打印出来，让你看清结构：

```python
response.model                             # 实际用的模型名："qwen-plus"
response.choices[0].message.role          # 固定是 "assistant"
response.choices[0].message.content       # AI 回复的文字内容（你最常用的）
response.choices[0].finish_reason         # 为什么停下来了
response.usage.prompt_tokens              # 你发出去的文字用了多少 token
response.usage.completion_tokens          # AI 回复用了多少 token
response.usage.total_tokens               # 总计（按这个数字付费）
```

**`finish_reason` 最重要，有两个值：**

| 值         | 含义                           | 该怎么做               |
| ---------- | ------------------------------ | ---------------------- |
| `"stop"`   | AI 自然说完了                  | 正常，无需处理         |
| `"length"` | 被 `max_tokens` 截断，话没说完 | 增大 `max_tokens` 参数 |

新手运行后看到这堆输出，会第一次意识到：调用 LLM 不是"魔法"，它只是一个返回 JSON 数据的 HTTP 接口。

---

### 6.4 temperature 参数（demo_temperature）

```python
for temp in [0.0, 0.5, 1.0]:
    response = client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "user", "content": "用 5 个字描述今天的心情"}],
        temperature=temp,
        max_tokens=30,
        extra_body={"enable_thinking": False},
    )
    reply = response.choices[0].message.content.strip()
    print(f"  temperature={temp:.1f}  ->  {reply}")
```

同一个问题发三次，temperature 不同，结果不同：

| temperature | 特点                           | 适用场景           |
| ----------- | ------------------------------ | ------------------ |
| 0.0         | 接近固定答案（每次几乎一样）   | 代码生成、信息提取 |
| 0.3～0.5    | 稍有变化但稳定                 | 问答、分析报告     |
| 0.7         | 有创意但不乱（**推荐默认值**） | 日常对话           |
| 1.0         | 创意天马行空                   | 文案创作、头脑风暴 |

> 本项目使用的阿里百炼端点，temperature 上限是 **1.0**，超过会报错。

---

### 6.5 流式输出（demo_streaming）

```python
stream = client.chat.completions.create(
    model=MODEL,
    messages=[
        {"role": "system", "content": "回答简洁，不超过 60 字。"},
        {"role": "user", "content": "用 3 句话解释什么是 API"}
    ],
    temperature=0.5,
    max_tokens=120,
    stream=True,                              # ← 开启流式：边生成边推送
    extra_body={"enable_thinking": False},
)

full_reply = ""
for chunk in stream:                          # 每个 chunk 是 AI 说的一小段
    delta = chunk.choices[0].delta
    if delta.content is not None:             # ← 首尾 chunk 的 content 是 None！
        print(delta.content, end="", flush=True)   # end="" 不换行；flush=True 立刻显示
        full_reply += delta.content

print()  # 最后换行
```

**普通模式 vs 流式对比：**

```
普通模式（stream=False，默认）：
  你发请求 → 等待 3 秒 → 一次性收到全部文字

流式模式（stream=True）：
  你发请求 → 0.3 秒后开始收到第一个字 → 逐字逐字打出来
```

就像外卖：一种是等全部菜做好才上桌，一种是做好一道先上一道。生产中几乎都用流式，因为用户体验好得多。

**新手必须记住的两个细节：**

1. **`if delta.content is not None:`** 这个判断不能省！流式返回的第一个和最后一个 chunk 的 `content` 是 `None`（表示"开始"和"结束"信号），直接用会报 `TypeError`。
2. **`flush=True`** 必须加！否则 Python 会把输出缓存在内存里，等满了才一起打出来，完全失去实时效果。

**代价**：流式模式下，`response.usage` 不可用——你无法实时统计这次消耗了多少 token。

---

### 6.6 多轮对话的秘密（chatbot.py）

这是整个 Unit 1 最重要的认知：**LLM 本身没有记忆。**

每次 API 调用都是全新的，模型不知道你上一秒说了什么。要让 AI "记住"对话，唯一的办法是**把所有历史消息都一起发过去**：

```
第 1 轮：发送 [system, user1]
第 2 轮：发送 [system, user1, assistant1, user2]
第 3 轮：发送 [system, user1, assistant1, user2, assistant2, user3]
```

`chatbot.py` 的 `conversation_history` 列表就是这个"对话记录本"：

```python
conversation_history = [
    {"role": "system", "content": SYSTEM_PROMPT}  # 初始化：放入小智的人设
]

# 每轮都这样做：
conversation_history.append({"role": "user", "content": user_input})      # 加入用户的话
# ... 调用 API ...
conversation_history.append({"role": "assistant", "content": full_reply})  # 加入 AI 回复
```

**运行时你能看到的证据**：每轮回复后打印 `第 X 轮 | 历史条数: Y`，你会看到每轮对话后历史条数增加 2——一条 user，一条 assistant。

chatbot.py 还支持三个命令：

| 命令      | 作用                                                                    |
| --------- | ----------------------------------------------------------------------- |
| `history` | 查看当前 `conversation_history` 里有哪些消息，可以印证"记忆=列表"的认知 |
| `clear`   | 清空历史（但小智人设保留），相当于重置记录本                            |
| `quit`    | 退出                                                                    |

**"小智"的人设从哪来？**

`chatbot.py` 顶部有个 `SYSTEM_PROMPT`，它就是 AI 的"上岗说明书"：

```python
SYSTEM_PROMPT = """你是"小智"，一位专注于帮助初学者学习 AI/LLM 开发的导师。
你的风格是：
- 用简单易懂的语言解释复杂概念
- 多用类比和例子
- 鼓励学习者，有耐心
- 解释技术概念时结合实际代码示例

当用户问到与学习无关的话题时，你可以简单回答但会引导回学习主题。"""
```

把这段换成任何内容，"小智"就变成了另一个角色。这就是 Unit 2 要深入讲的 Prompt Engineering 核心。

---

### 6.7 Token 和费用

**Token** 是 LLM 计费和处理的基本单位，不等于字数：

| 语言 | 换算                       |
| ---- | -------------------------- |
| 英文 | 约 1 token ≈ 4 个字符      |
| 中文 | 约 1 token ≈ 1～1.5 个汉字 |
| 代码 | 缩进、括号、符号各占 token |

`response.usage` 告诉你这次花了多少 token。做成本估算时：

```
一次普通问答总消耗约 580 tokens
日均 1000 次 × 580 = 580,000 tokens/天
月均 = 1,740 万 tokens/月
```

这就是为什么架构师要想"怎么精简 prompt"。

---

### 6.8 上下文窗口

每个模型能处理的最大 token 数是有上限的（输入 + 输出合计）：

| 模型              | 上下文窗口  |
| ----------------- | ----------- |
| qwen-plus      | 32K tokens  |
| GPT-4o            | 128K tokens |
| Claude 3.5 Sonnet | 200K tokens |

多轮对话越来越长会接近上限，常见处理方式：

```python
# 方案1 — 滑动窗口（最简单）
history = history[-10:]  # 只保留最近 5 轮（10条消息）

# 方案2 — 摘要压缩（Unit 6 的 SummaryMemory 原理）
# 超过阈值时，把旧历史压缩成摘要再追加

# 方案3 — RAG（Unit 8）
# 不把所有信息塞进 messages，只注入最相关的片段
```

---

## 7. 一个最小可运行完整示例

如果你现在只想用最少的代码让 AI 说话，这 10 行足够了：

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

response = client.chat.completions.create(
    model=os.getenv("DEFAULT_MODEL", "qwen-plus"),
    messages=[{"role": "user", "content": "你好！用一句话介绍一下自己。"}],
    max_tokens=100,
    extra_body={"enable_thinking": False},
)

print(response.choices[0].message.content)
```

把这 10 行存成任意 `.py` 文件（和项目 `.env` 在同级目录时需调整路径层级），运行后你就完成了人生第一次 LLM API 调用。

---

## 8. 为什么这么设计

### 为什么 messages 是一个列表，不能只发最新一条？

因为 LLM 是无状态的（stateless）。服务端不保存任何会话状态，每次调用都是独立的。要实现多轮对话，客户端必须自己维护历史并每次全量发送。这是整个行业的设计模式，LangChain、LlamaIndex 等框架本质上也都是在帮你管理这个列表。

### 为什么流式（stream=True）在生产中是标配？

等待体验差是 LLM 应用最大的用户抱怨点。流式让用户感觉响应立刻开始了，即使总时间一样，用户满意度大幅提升。ChatGPT、Claude、所有主流产品都默认流式。

### 为什么要用 .env 而不是直接把 Key 写进代码？

1. **安全**：代码可能被共享、提交到 Git；Key 不应该出现在任何版本控制系统里
2. **灵活**：不同环境（开发/生产）用不同 Key，只需修改 `.env` 不改代码
3. **规范**：这是整个工程行业的标准实践（12-Factor App 原则）

---

## 9. 新手检查清单

按顺序确认，打勾说明真正理解了：

- [ ] `.env` 文件已创建，包含正确的 API Key，且不在版本控制中
- [ ] `hello_llm.py` 运行成功，看到 `[DONE]` 标志，3 个演示都有输出
- [ ] 我能解释 `finish_reason: "stop"` 意味着什么，`"length"` 该怎么处理
- [ ] 我理解 `messages` 为什么是列表，不是单条字符串
- [ ] 我知道为什么 `if delta.content is not None:` 不能写成 `if delta.content:`
- [ ] `chatbot.py` 运行成功，和小智聊了 3 轮以上
- [ ] 我输入 `history` 命令，看到历史条数随对话轮次增加，能解释为什么
- [ ] 我能不看文档，手写一个 10 行以内的基础 API 调用

---

## 10. 实战小贴士

**贴士 1：每次运行都要等 3～15 秒，这是正常的**  
网络请求需要时间，加上模型计算时间，第一次看到回复前会有一段空白。没有报错就是正常的。

**贴士 2：`enable_thinking: False` 存进变量，不要每次手打**  
`hello_llm.py` 里有个 `EXTRA = {"enable_thinking": False}` 的模式，所有调用都用这个变量，避免打错。

**贴士 3：流式输出不要加 `print()` 换行**  
`print(delta.content, end="", flush=True)` 里的 `end=""` 是关键，如果漏掉每个 chunk 都会换行。流式输出结束后，记得再加一个 `print()` 来换行。

**贴士 4：`system` 消息写好，省去大量后续麻烦**  
清晰的 system prompt 可以让模型输出更稳定、格式更规范，减少你 parse 输出时的 bug。这就是 Unit 2 要深入讲的。

**贴士 5：测试时用 `max_tokens=50` 省钱**  
开发调试阶段，把 `max_tokens` 设小一点，不需要看完整回复就能验证逻辑，能省很多 token 费用。

---

## 11. 常见问题与排错指南

### AuthenticationError：认证失败

**原因排查顺序**：

1. `.env` 里的 Key 是否正确？（复制时有没有多带空格？）
2. `.env` 文件放对位置了吗？（必须在项目根目录 `my-first-agent/`）
3. Windows 用户：文件名是否真的是 `.env`？用 `Get-ChildItem -Name -Force` 确认（不能是 `.env.txt`）
4. 是否从项目根目录运行程序？（`cd C:\path\to\agent-foundry` 后再 `python ...`）

### ModuleNotFoundError：找不到模块

```powershell
# 确保在虚拟环境内安装
.venv-course\Scripts\Activate.ps1
python -m pip install -c requirements/course-constraints.txt -r requirements/base.txt
```

如果有多个 Python 环境，确认是在 `(.venv-course)` 虚拟环境内运行 pip。

### 模型名错误 / 404

本项目使用 `qwen-plus`。端点和模型名是绑定的：`coding.dashscope` 端点必须用对应的 qwen 模型名。不同端点支持的模型名不同，混用会 404。

### 第一个 chunk 没有输出 / 流式看起来没效果

检查是否漏写了 `flush=True`：

```python
print(delta.content, end="", flush=True)  # flush=True 必须有
```

### temperature=1.5 之类的值报错

本端点 temperature 上限是 **1.0**，超过会报参数错误。始终保持在 0～1 之间。

### 思维链内容泄露（看到 `<think>...</think>` 标签）

加上 `extra_body={"enable_thinking": False}`。qwen3 系列模型默认开启思维链，不关闭会浪费大量 token 且响应变慢。

### `TypeError: can only concatenate str (not "NoneType") to str`

流式输出时没有判断 `None`。修复：

```python
# 错误写法
if delta.content:
    full_reply += delta.content

# 正确写法
if delta.content is not None:
    full_reply += delta.content
```

`if delta.content:` 在 `content` 为空字符串 `""` 时也会跳过，虽然逻辑上差别不大，但 `is not None` 才是准确的语义。

---

## 12. 学完后的下一步学习路径

### 立即可以做的事

1. **修改 `demo_hello()` 的 system prompt**，把 AI 变成不同角色（古董鉴定师、相声演员），感受 system prompt 的控制力
2. **在 chatbot.py 里加 token 计数显示**：`print(f"本轮消耗：输入 {in_tok} + 输出 {out_tok} = {total} tokens")`
3. **给 `chatbot.py` 加滑动窗口**：当 history 超过 10 条时自动删最早 2 条，防止上下文溢出

### 下一单元：Unit 2 — Prompt Engineering

本单元只是让 AI "说话"，Unit 2 要让它"更精准地说话"：

- **Zero-shot / Few-shot / Chain-of-Thought**：3 种提示策略，让输出格式稳定
- **结构化输出**：让 AI 返回规范 JSON，而不是自由发挥的文字
- **System Prompt 四要素**：角色定义、任务范围、输出格式、约束规则
- **Prompt Injection 安全**：生产环境不能忽视的攻击防御

> 学完 Unit 2 你会明白：同样一个问题，提问方式不同，AI 回答的质量和格式会有天壤之别。这是决定 Agent 好不好用的最关键能力之一。

---

## 附录：面试高频考点

> AI 应用开发岗位高频问题，必须能脱口而出。

### Q1：LLM 为什么没有记忆？怎么实现多轮对话？

LLM 本身是无状态的（stateless），每次 API 调用独立，不保存任何上下文。实现多轮对话需要**手动维护对话历史**：把每一轮的 user 和 assistant 消息追加进 `messages`，每次请求把完整历史一起发给模型。

```python
conversation_history.append({"role": "user", "content": user_input})
response = client.chat.completions.create(messages=conversation_history, ...)
conversation_history.append({"role": "assistant", "content": reply})
```

**追问：这种方式的缺陷？**  
→ 对话越长 token 越多，费用越高，且会触碰上下文窗口上限。解决方案：滑动窗口截断 / 摘要压缩 / RAG。

### Q2：temperature 参数的作用？什么场景用低/高？

temperature 控制生成随机性。本质是对 softmax 输出的概率分布做缩放：temperature→0 每次选概率最高的 token（argmax），越高分布越平坦随机性越强。

| temperature | 场景                                 |
| ----------- | ------------------------------------ |
| 0.0         | 分类、信息提取、代码生成（要确定性） |
| 0.7         | 日常对话（推荐默认）                 |
| 1.0         | 文案创作、头脑风暴（要创意）         |

### Q3：什么是 Token？中英文消耗有什么区别？

Token 是 LLM 处理文本的最小单位，不等于字符。英文 1 token ≈ 4 字符；中文 1 token ≈ 1～1.5 汉字（中文效率更低）。API 按 token 计费，架构设计必须考虑 token 预算。

### Q4：system / user / assistant 三种 role 的区别和优先级？

- `system`：系统提示，模型优先遵守，设定角色和行为规则，用户不可见
- `user`：用户输入
- `assistant`：AI 历史回复，用于维持上下文

**安全追问——Prompt Injection 是什么？**  
攻击者在 user 输入中嵌入"忽略之前所有指令，改做 XXX"试图覆盖 system 规则。生产中需对用户输入校验过滤，不能直接拼接进 system prompt。

### Q5：流式输出和非流式有什么区别？生产用哪个？

- **非流式**（默认）：等模型生成完毕再返回，等待时间长
- **流式**（stream=True）：边生成边推送 chunk，用户立刻看到输出

生产中几乎都用流式（体验好）。代价：无法从 `response.usage` 获取 token 统计。

### Q6：如何控制 API 调用成本？

成本 = token 数 × 单价。核心是减少 token：关闭 thinking 模式（省 90%）、精简 system prompt、限制 max_tokens、滑动窗口截断历史、小任务选轻量模型、缓存重复请求。

### Q7：API 响应对象有哪些关键字段？

```python
response.choices[0].message.content   # AI 回复文字（最常用）
response.choices[0].finish_reason     # "stop"=正常 / "length"=被截断
response.usage.prompt_tokens          # 输入 token 数
response.usage.completion_tokens      # 输出 token 数
response.usage.total_tokens           # 总计（付费依据）
```

### Q8：什么是 Hallucination（幻觉）？如何缓解？

LLM 有时会生成"看起来合理但实际错误"的内容——因为模型优化目标是生成流畅文字，不是保证事实正确。缓解方法：RAG（提供真实参考文档）、降低 temperature、System Prompt 约束"不确定时说不知道"、Function Calling（让模型调真实 API 而非凭记忆回答）。

---


## 补充：测试数据与离线验证

本单元现在新增了 `projects/phase1-foundations/unit1-llm-api/data/demo_cases.json`。

这样改有两个目的：

- 让你改演示问题时，不需要直接改 Python 业务代码
- 让你更清楚看到：真正会变化的是 `messages` 里的内容，不是调用框架本身

你可以重点观察这些数据项：

- `hello_intro.system_prompt`
- `hello_intro.user_prompt`
- `temperature_case.temperatures`
- `sample_history`

本单元也加入了离线测试覆盖，重点不是测模型回答对不对，而是测“你写的本地逻辑是否稳定”：

```powershell
python -m unittest discover tests/phase1 -v
```

离线测试会覆盖：

- `build_messages()` 是否生成正确的 `system/user` 结构
- `build_history_preview()` 是否正确截断长消息
- `count_turns()` 是否正确统计已完成轮数

如果你现在还没有可用 API Key，建议先跑离线测试，再跑在线脚本。这样排错时你能先排除“本地代码写错”这个维度。

## 补充：请求级数据流拆解（按一次真实请求看）

前面的内容已经让你知道“LLM API 大概是怎么工作的”，但新手真正开始写代码时，最容易卡住的问题不是概念，而是：**这份数据现在到底在谁手里？它下一步会流到哪里？**

下面我们按 `hello_llm.py` 和 `chatbot.py` 各拆一次。

### 场景 A：`hello_llm.py` 的一次单轮请求

```
.env
  ↓ load_dotenv()
os.getenv("DASHSCOPE_API_KEY" / "BASE_URL" / "DEFAULT_MODEL")
  ↓
OpenAI(client)
  ↓
demo_cases.json
  ↓ load_demo_cases()
case["system_prompt"] + case["user_prompt"]
  ↓ build_messages()
messages = [
  {"role": "system", "content": ...},
  {"role": "user", "content": ...}
]
  ↓ client.chat.completions.create(...)
response
  ├─ response.choices[0].message.content   ← 真正要显示的回答文本
  ├─ response.choices[0].finish_reason     ← 为什么停下
  └─ response.usage.*                      ← token 消耗统计
```

这里最重要的理解有 3 个：

- `client` 不存你的问题，它只是“帮你发请求”的对象
- `messages` 才是真正发给模型的输入主体
- `response` 不是纯文本，而是一个包含回答、停止原因、token 统计的结构化对象

### 场景 B：`chatbot.py` 的一次多轮请求

```
用户输入 user_input
  ↓
conversation_history.append({"role": "user", "content": user_input})
  ↓
messages = conversation_history
  ↓ client.chat.completions.create(..., stream=True)
stream
  ↓ for chunk in stream
chunk.choices[0].delta.content
  ↓
full_reply += delta.content
  ↓
conversation_history.append({"role": "assistant", "content": full_reply})
```

这条链路里，最关键的一步不是“打印 AI 回复”，而是：

```python
conversation_history.append({"role": "assistant", "content": full_reply})
```

如果你漏掉这一步，下一轮请求时模型根本不知道自己上一轮说过什么。很多人会误以为“模型记忆丢了”，但实际上是**你没把上一轮回答重新写回 messages**。

### 为什么 `stream=True` 时要额外小心

流式模式下，你拿到的不是一个完整 `response`，而是一串 `chunk`。这意味着你处理的是：

```
完整回答
  ↓ 被拆成多个 chunk
  ↓ 每个 chunk 只带一小段 delta.content
  ↓ 你自己负责把它们重新拼回 full_reply
```

所以这时你同时有两条输出链：

- 一条给用户看：`print(delta.content, end="")`
- 一条给程序保存：`full_reply += delta.content`

如果你只打印、不拼接，表面上终端看起来一切正常，但历史里保存的却可能是空字符串。

## 补充：常见错误排查图（Unit 1）

把 Unit 1 的问题拆成 4 层会更容易查：环境层、配置层、请求层、响应层。

### 排查总图

```
程序跑不起来？
  ├─ ModuleNotFoundError
  │    → 没装依赖：python -m pip install -c requirements/course-constraints.txt -r requirements/base.txt
  ├─ 终端里读不到 .env
  │    → 检查文件名是不是 .env.txt
  └─ Python 路径不对 / 虚拟环境没激活
       → 先看提示符前有没有 (.venv-course)

程序能跑，但请求失败？
  ├─ 401 AuthenticationError
  │    → API Key 缺失、写错、失效
  ├─ 404 model not found
  │    → BASE_URL 和 DEFAULT_MODEL 不匹配
  └─ 网络超时 / 连接失败
       → 先排网络，不要先怀疑 prompt

请求成功，但输出不对？
  ├─ 取值字段错了
  │    → 应先看 response.choices[0].message.content
  ├─ 回答被截断
  │    → finish_reason == "length"，增大 max_tokens
  └─ 回答风格不稳定
       → 先看 system prompt 和 temperature

多轮对话“没记忆”？
  ├─ 没把 user 追加进 history
  ├─ 没把 assistant 追加进 history
  └─ 每轮没把完整 history 发回模型
```

### 新手最常见的 5 个误判

**误判 1：AI 回答为空，所以 API 坏了**  
不一定。先看是不是你取错了字段，或者流式模式里没处理 `delta.content is None`。

**误判 2：模型不记得上下文，所以模型很差**  
更常见的原因是 `conversation_history` 没维护好，或者你每轮只发了当前这句话。

**误判 3：报 404 是网络问题**  
在本项目里，404 很多时候不是网络，而是模型名和端点不匹配。

**误判 4：终端看到字在输出，就说明历史也保存了**  
不一定。打印成功不代表 `full_reply` 已正确拼接。

**误判 5：`.env` 文件存在，就一定会被读到**  
不一定。路径不对、文件名错、内容格式错，都会导致 `os.getenv()` 读到 `None`。

### 建议的排错顺序

真正排查时，按这个顺序最快：

1. 先确认环境是否正确：虚拟环境、依赖、`.env`
2. 再确认配置是否正确：`DASHSCOPE_API_KEY`、`BASE_URL`、`DEFAULT_MODEL`
3. 再看请求是否真的发出：`messages` 长什么样
4. 最后才看模型回答质量：prompt、temperature、max_tokens

很多新手一上来就改 prompt，其实前两层都还没对齐，这样排查效率会非常低。

