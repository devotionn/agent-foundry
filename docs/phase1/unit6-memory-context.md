# Unit 6: 记忆机制与上下文管理

> 目录：`projects/phase1-foundations/unit6-memory-context/`
>
> **一句话定位**：把对话从简单的 `messages.append(...)` 升级成真正可控的记忆系统——清楚滑动窗口、摘要记忆、持久化会话和上下文成本控制。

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
12. [测试数据与线验证](#12-测试数据与线验证)

---

## 1. 这节课要做什么

Unit 1 到 Unit 5 你已经会：

- 调 LLM API，用 `messages` 列表拼多轮对话
- 设计 system prompt，做结构化输出
- 异步并发，减少等待时间
- Function Calling，让 AI 调工具
- 把上面全部整合进 CLI 小助手

但你可能已经注意到一个问题：**对话轮次一多，`messages` 会无限增长**。  
每轮调用都要把所有历史全发给模型，token 费用线性上升，最终会撑破上下文窗口。

Unit 6 解决这个问题，核心是三件事：

| 目标 | 解决方案 |
|------|----------|
| 控制 token 增长 | 滑动窗口：只保留最近 N 条原始消息 |
| 不丢失早期关键信息 | 摘要记忆：把旧对话压缩成结构化摘要追加到 system 层 |
| 跨会话恢复上下文 | 持久化：把 `SessionState` 序列化到 `sessions.json` |

---

## 2. 先建立整体认知

### 2.1 会话记忆的两层结构

```
┌─────────────────────────────────────────────────────────────────┐
│  发给模型的 messages 列表（每轮重新构建）                         │
│                                                                   │
│  [system] 你是人工智能助手 小忆                                   │
│  [system] 历史摘要：用户目标：构建 AI 学习仓库...（长期记忆层）   │
│  [user]   第一阶段要讲 API、Prompt...（近期原文 × N 条）         │
│  [asst]   好的，那我们先从 API 开始。                            │
│  [user]   对了，目标读者是转岗人群。                              │
│  [asst]   了解，会针对求职需求来安排。                            │
│  [user]   ← 本轮输入（当前 user 消息）                           │
└─────────────────────────────────────────────────────────────────┘
         ↑ 短期记忆层（recent_messages）   ↑ 长期记忆层（summary）
```

两层记忆各司其职：

- **短期记忆**（`recent_messages`）：最近若干轮的原始 user/assistant 消息，保留对话细节和语气连贯性
- **长期记忆**（`summary`）：更早历史的结构化摘要，保留目标、约束、关键决策，不丢大方向

### 2.2 SessionState 是最小的记忆契约

```python
@dataclass
class SessionState:
    session_id: str          # 唯一标识，对应 sessions.json 中的 key
    summary: str = ""        # 长期记忆（可为空）
    recent_messages: list    # 短期记忆（最近 N 条原文）
    total_turns: int = 0     # 累计对话轮次（调试用）
    last_answer: str = ""    # 上一轮回答快照（inspect 时使用）
```

所有和记忆相关的操作（构建 messages、判断是否压缩、执行压缩、序列化）  
都以这个 dataclass 为中心。

### 2.3 压缩触发流程

```
每轮追加 2 条消息（user + assistant）
       ↓
判断 recent_messages 数量 > summary_trigger（默认 10）？
       ↓ YES                              ↓ NO
把旧部分发给摘要模型                   继续累积
       ↓
生成新摘要（覆盖 state.summary）
       ↓
recent_messages 只保留最近 window_size 条
       ↓
写回 sessions.json
```

---

## 3. 数据是怎么流动的

一轮完整的对话流（以第 6 轮触发压缩为例）：

```
用户输入 "我希望教程风格务实一点"
       ↓
memory_assistant.chat()
  ├─ build_messages(state, user_input)  → 构建本轮 messages
  ├─ client.chat.completions.create()   → 调用 LLM，拿到 answer
  ├─ state.recent_messages.append(user) + append(assistant)
  ├─ state.total_turns += 1
  ├─ should_compress(recent_messages, trigger=10)?
  │      YES: _do_compress()
  │           ├─ split_for_compression() → (old_msgs, window_msgs)
  │           ├─ build_summary_messages() → 构建摘要请求
  │           ├─ 调 LLM → 得到新摘要文本
  │           ├─ apply_compression(state, new_summary, window_size)
  │           └─ 若 LLM 失败 → fallback_summary()（纯文本兜底）
  └─ store.save()  → 序列化 sessions.json
       ↓
返回 answer 字符串
```

---

## 4. 项目文件说明

```
unit6-memory-context/
├── unit6_shared.py          # 纯函数层（无 API 调用，离线可测）
│                            #   SessionState、build_messages、should_compress
│                            #   split_for_compression、fallback_summary
│                            #   apply_compression、session_stats、inspect_session
│                            #   build_session_payload、load_sessions_payload
├── memory_assistant.py      # 运行时层（LLM 调用 + 持久化）
│                            #   SessionStore、MemoryAssistant
├── demo.py                  # 教学演示：逐轮打印记忆状态变化
└── data/
    ├── memory_cases.json    # demo 对话轮次 + 配置 + 教学说明
    └── sessions.json        # 运行时生成，用于持久化（不纳入版本管理）
```

**分层设计原因**：`unit6_shared.py` 里没有任何 API 调用。  
`memory_assistant.py` 只做 LLM 调用和文件 I/O，不包含任何逻辑判断。

---

## 5. 先跑最小结构

### 5.1 环境准备

```bash
# Windows (PowerShell)
$env:DASHSCOPE_API_KEY = "你的密钥"

# 或者在 .env 文件里
DASHSCOPE_API_KEY=sk-xxxx
```

### 5.2 验证语法

```bash
.venv-course\Scripts\python.exe -m py_compile projects/phase1-foundations/unit6-memory-context/unit6_shared.py
.venv-course\Scripts\python.exe -m py_compile projects/phase1-foundations/unit6-memory-context/memory_assistant.py
```

### 5.3 运行 demo（需要 API Key）

```bash
cd projects/phase1-foundations/unit6-memory-context
..\..\..\..\.venv-course\Scripts\python.exe demo.py
```

demo 会逐轮执行 `memory_cases.json` 里的对话，并打印每轮后的记忆状态：

```
=== 第 1 轮 ===
输入：我想做一个 AI Agent 学习仓库...
[记忆状态] has_summary=False | recent_messages=2 | total_turns=1
  摘要：（无）
  教学说明：第1轮。has_summary=False，recent_messages=2 条

...

=== 第 6 轮 ===
输入：我希望教程风格务实一点...
[压缩触发] 旧消息 6 条 → 生成摘要 → recent_messages 回落到 6
[记忆状态] has_summary=True | recent_messages=6 | total_turns=6
  摘要：用户目标：构建...
  教学说明：第6轮。追加后 recent_messages=12>10，触发压缩！
```

### 5.4 交互模式

```bash
.venv-course\Scripts\python.exe projects/phase1-foundations/unit6-memory-context/memory_assistant.py
```

输入 `/inspect` 可以打印当前完整会话状态；输入 `exit` 退出。

---

## 6. 核心代码讲解

### 6.1 build_messages：拼接发给模型的 messages

```python
def build_messages(state, user_input, system_prompt, window_size=6):
    messages = [{"role": "system", "content": system_prompt}]

    if state.summary:
        messages.append({
            "role": "system",
            "content": f"历史摘要：\n{state.summary}",
        })

    messages.extend(state.recent_messages[-window_size:])
    messages.append({"role": "user", "content": user_input})
    return messages
```

**为什么 summary 放 system 层而不是 user 层？**

system 消息的优先级高于 user/assistant，模型会把它当作"可信前提"而不是  
"有待验证的历史对话"。如果把摘要放成 user/assistant 消息，  
模型有时会对其产生疑问或尝试"纠正"它。

### 6.2 should_compress + split_for_compression

```python
def should_compress(recent_messages, trigger_threshold):
    return len(recent_messages) > trigger_threshold   # 注意是 > 不是 >=

def split_for_compression(recent_messages, window_size):
    if len(recent_messages) <= window_size:
        return [], recent_messages
    old_messages    = recent_messages[:-window_size]
    window_messages = recent_messages[-window_size:]
    return old_messages, window_messages
```

**为什么用 `>` 而不是 `>=`？**  
每轮追加 2 条消息，阈值通常设偶数（如 10）。用 `>=` 意味着恰好等于阈值也触发，  
可能导致一刚追加完就压缩，效率低。用 `>` 则每次超出才压缩，更稳定。

### 6.3 fallback_summary：API 失败时的兜底

```python
def fallback_summary(existing_summary, old_messages):
    user_texts = [m["content"] for m in old_messages if m["role"] == "user"][-3:]
    asst_texts = [m["content"] for m in old_messages if m["role"] == "assistant"][-2:]

    parts = []
    if existing_summary:
        parts.append(f"旧摘要：{existing_summary}")
    if user_texts:
        parts.append("最近用户目标：" + " | ".join(user_texts))
    if asst_texts:
        parts.append("最近已完成：" + " | ".join(asst_texts))

    return "\n".join(parts) if parts else "暂无有效摘要"
```

**为什么需要不依赖 LLM 的兜底？**  
摘要本身也是一次 API 调用，也可能超时或失败。  
没有兜底，一次失败会导致整段历史被硬清空，对话彻底断档。

### 6.4 SessionStore：把会话状态写进 JSON

```python
class SessionStore:
    def __init__(self, path):
        self.path = Path(path)
        self._sessions: dict[str, SessionState] = {}
        self._load()

    def save(self):
        payload = build_session_payload(self._sessions)
        self.path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), "utf-8")
```

`build_session_payload` 和 `load_sessions_payload` 定义在 `unit6_shared.py`，  
所以 SessionStore 的持久化逻辑可以在离线测试里完整验证。

---

## 7. 关键配置项怎么起作用

| 配置项 | 默认值 | 作用 |
|--------|--------|------|
| `WINDOW_SIZE` | 6 | 压缩后保留的最近原始消息数量 |
| `SUMMARY_TRIGGER` | 10 | `recent_messages` 超过这个数量时触发压缩 |
| `SYSTEM_PROMPT` | 见代码 | 助手的基础行为规则，每轮都出现在 messages[0] |
| `SUMMARY_PROMPT` | 见代码 | 摘要任务的专属 system prompt，指导"保留什么" |

**调大 `WINDOW_SIZE`**：模型能看到更多原文细节，但每轮 token 更多。  
**调大 `SUMMARY_TRIGGER`**：压缩频率降低，缓存更多原文，消耗更多 token。  
**缩小两者**：token 成本低，但摘要可能"过早截断"导致丢失信息。

最常见的平衡策略：`window_size = 6, trigger = 10`（5 轮缓冲 + 一批压缩）。

---

## 8. 为什么这么设计

### 8.1 纯函数层 vs 运行时层的分离

`unit6_shared.py` 里没有任何 `import openai`，  
`memory_assistant.py` 里没有任何逻辑判断。

这不是过度工程，而是**可测试性的前提**：

- 纯函数层：给定输入就能确定输出，离线直接跑 pytest，不需要密钥
- 运行时层：只做 I/O（调用 API、读写文件），不包含任何条件分支

### 8.2 为什么 summary 要接续旧摘要

`build_summary_messages` 里，如果已有 `existing_summary`，会把它作为第二条 system  
消息加进去。原因：

- 摘要任务只拿到"这一批旧消息"，但上下文背景在上一次摘要里
- 如果不带上旧摘要，新摘要会遗漏早期关键约束，越到后期记忆质量越差

### 8.3 为什么 sessions.json 是透视窗而不是内部状态

`sessions.json` 里存了 `summary` 的完整文本和 `recent_messages` 原文，  
可以直接打开文件查看模型"记住了什么"，不依赖任何调试工具。

---

## 9. 新手最容易踩的坑

### 坑 1：把 summary 放进 user 消息而不是 system 消息

```python
# 错误做法
messages.append({"role": "user", "content": f"[历史摘要] {summary}"})

# 正确做法
messages.append({"role": "system", "content": f"历史摘要：\n{summary}"})
```

前者会让模型试图回应摘要本身；后者让模型把摘要视为可信前提。

### 坑 2：每追加一条消息就立刻检查是否需要压缩

```python
# 错误做法：user 消息追加后立刻检查
state.recent_messages.append(user_msg)
if should_compress(...):  # 消息数可能是奇数
    _do_compress()

# 正确做法：追加两条后一起检查
state.recent_messages.append(user_msg)
state.recent_messages.append(assistant_msg)
if should_compress(...):
    _do_compress()
```

### 坑 3：sessions.json 路径没有提前创建父目录

```python
self.path.parent.mkdir(parents=True, exist_ok=True)
```

---

## 10. 学完这一课后你应该能回答

1. `recent_messages` 和 `summary` 各自负责什么？如果只保留一个会怎样？
2. `should_compress` 用 `>` 而不是 `>=`，有什么现实意义？
3. 摘要失败时，`fallback_summary` 提取了哪些信息？为什么优先提取用户消息？
4. `build_session_payload` 为什么存在于 `unit6_shared` 而不是 `SessionStore`？
5. 如果你要给这个记忆系统加一个"手动打标签"功能，需要改哪里？

---

## 11. 下一步学什么

- **Unit 9**（Service API）：把 `MemoryAssistant` 包成 HTTP 服务，多个客户端共享同一份会话状态
- **Phase 2 / Unit 11**（LangGraph）：LangGraph 的 `MemorySaver` / `SqliteSaver` Checkpointer 本质上是 Unit 6 这套逻辑的企业级实现
- **Phase 2 / Unit 14**（RAG Agent）：长期记忆不再靠摘要，而是靠向量检索——从"压缩"到"索引"的跃升

---

## 12. 测试数据与线验证

### 离线验证（不需要 API Key）

```powershell
cd C:\path\to\agent-foundry
.venv-course\Scripts\python.exe -m pytest tests/phase1/test_phase1_foundations_offline.py::Unit6Tests -v
```

覆盖的行为：

| 测试名 | 验证内容 |
|--------|----------|
| `test_new_session_state` | 新会话默认值正确 |
| `test_build_messages_without_summary` | 无摘要时 system 消息只有 1 条 |
| `test_build_messages_with_summary` | 有摘要时 system 消息有 2 条，第二条含摘要内容 |
| `test_should_compress_boundaries` | `> trigger` 触发，`== trigger` 不触发 |
| `test_split_for_compression` | old 和 window 切分正确，无交叉 |
| `test_split_for_compression_short` | 消息数 ≤ window_size 时 old 为空 |
| `test_fallback_summary_content` | 兜底摘要包含 "用户目标" 关键词 |
| `test_apply_compression` | 摘要更新、recent_messages 正确裁剪 |
| `test_build_summary_messages_structure` | 摘要请求 system/旧摘要/消息顺序正确 |
| `test_session_stats_fields` | stats 包含所有必要字段 |
| `test_session_payload_roundtrip` | 序列化 → 反序列化，内容不变 |
| `test_memory_cases_loading` | memory_cases.json 正确加载和校验 |
| `test_memory_cases_missing_keys` | 缺字段时抛 ValueError |
| `test_store_persistence` | 写入 JSON 再读取，session 状态不变 |

### demo 核心数据（memory_cases.json）

`data/memory_cases.json` 包含：

- `turns[0-7]`：8 轮对话，第 6 轮触发压缩
- `config`：`window_size=6, summary_trigger=10`
- `fallback_cases`：3 个边界场景（正常、无旧摘要、消息为空）
- `teaching_notes`：4 条教学说明（两层架构原因、压缩阈值意义、持久化价值、框架联系）
