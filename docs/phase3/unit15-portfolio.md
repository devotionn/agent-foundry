# Phase 3 / Unit 15 — 作品集打磨

> **编号说明**：Phase 3 单元接续 Phase 2 全局编号，使用 Unit 15（作品集）/ Unit 16（面试）/ Unit 17（进阶），与 Phase 1（1–9）和 Phase 2（10–14）完全更接，无编号重叠。
> **运行说明**：`portfolio_builder.py` 是纯离线脚本（无 LLM 调用），直接运行 `python portfolio_builder.py` 即可，无需配置 `.env`。

## 学习目标

- 将 10 个单元的代码整合成一份清晰的求职作品集
- 掌握技术项目亮点提炼方法（用数字说话）
- 能写出"直接可投"的简历项目描述
- 理解 GitHub README 的写作规范，让招聘方快速理解项目价值

---

## 1. 作品集全景

### 代码量统计（portfolio_builder.py 扫描结果）

| 阶段            | 单元数 | 代码文件  | 总行数       |
| --------------- | ------ | --------- | ------------ |
| Phase 1（基础） | 9      | 19 个     | ~3500 行     |
| Phase 2（框架） | 5      | 18 个     | ~3000 行     |
| **合计**        | **14** | **37 个** | **~6500 行** |

---

## 2. 核心项目（简历主打）

### 2.1 星智 CLI 智能助手（Phase 1 综合项目）

**技术栈**：Python asyncio + OpenAI Function Calling

**一句话描述**：一个支持多工具调用的 CLI 对话助手，LLM 自主决策调用哪个工具。

**核心亮点**：

- 4 类工具：天气查询 / 数学计算 / 笔记管理 / 时间获取
- 基于 Function Calling 协议，工具扩展零 if-else 硬编码
- asyncio 并发架构，多工具同时调用无阻塞
- 多轮对话记忆，上下文连贯

**量化指标**：5 个核心文件，约 1500 行代码

**简历描述（直接可用）**：

> 开发 CLI 智能助手，基于 OpenAI Function Calling 实现 4 类工具自动路由，asyncio 并发架构，工具扩展零 if-else 硬编码

---

### 2.2 星智 Agent v3（Phase 2 综合项目）⭐ 主推

**技术栈**：LangGraph StateGraph + LocalEmbeddings + 关键词路由

**一句话描述**：有知识库检索、路由决策、可批量评估的 RAG Agent（unit14-rag-agent）。

**核心亮点**：

- LangGraph StateGraph 实现路由 → 检索 → 生成完整有状态工作流
- LocalEmbeddings 词频向量化：Counter + 余弦相似度，零外部 API 依赖
- route_query() 关键词路由：自动区分技术 / 职场 / 通用三类问题
- 内置评估框架（eval_runner.py），可批量测试 RAG 回答准确率

**量化指标**：3 个核心文件，约 400 行代码，端到端 RAG Pipeline，支持离线评估

**简历描述（直接可用）**：

> 构建 Agentic RAG 系统：LangGraph 有状态工作流 + 关键词路由 + LocalEmbeddings 本地词频检索，集成评估框架进行系统性准确率测试

---

## 3. 技术栈矩阵

```
LLM & Prompt     ████████░░  OpenAI API / Function Calling / CoT / 少样本
Python 后端      ████████░░  asyncio / aiohttp / TypedDict
LangChain        ████████░░  LCEL / OutputParser / RunnableWithMessageHistory
LangGraph        ████████░░  StateGraph / 条件路由 / create_react_agent
RAG 系统         ████████░░  手写分块 / LocalEmbeddings 词频检索 / 来源追溯
向量数据库        ████████░░  FAISS（Flat/HNSW）/ ChromaDB 持久化
```

---

## 4. GitHub README 写作规范

### 4.1 必须包含的五要素

```markdown
# 项目名称（一句话描述） ← 10 秒让人知道这是什么

> 简洁的项目描述

## 演示 ← 让人立刻看到效果（截图/GIF/输出示例）

## 技术架构 ← ASCII 架构图 > 长篇文字

## 技术栈 ← 表格格式，关键词突出

## 快速开始 ← pip install + 复制可运行的命令
```

### 4.2 量化指标写法

| 不好的写法        | 好的写法                                      |
| ----------------- | --------------------------------------------- |
| "实现了 RAG 系统" | "RAG 系统，14 文档，评估准确率 100%"          |
| "用了 LangGraph"  | "LangGraph 有状态工作流，5 个节点，条件路由"  |
| "支持多工具"      | "4 类工具，Function Calling，零 if-else 扩展" |
| "有记忆功能"      | "MemorySaver 跨轮记忆，thread_id 多用户隔离"  |

### 4.3 架构图模板

```
用户输入
  ↓
[组件名] ─────→ 外部服务/数据库
  ├── 子组件1  → 说明
  ├── 子组件2  → 说明
  └── 子组件3  → 说明
持久化层（说明）
```

---

## 5. 面试自我介绍（技术版）

面试时的技术介绍建议结构（3 分钟版本）：

```
1. 整体背景（30秒）
   "我系统学习了 AI Agent 开发的完整技术栈，从 LLM API 基础，
   到 LangChain/LangGraph 框架，再到 RAG + 向量数据库，
   最终构建了两个端到端项目。"

2. 核心项目（90秒）
   着重介绍星智 Agent v3：
   - 解决了什么问题（LLM 知识截止 → RAG + 离线知识库检索）
   - 技术亮点（LangGraph StateGraph 路由、LocalEmbeddings 词频向量化）
   - 量化结果（端到端 RAG Pipeline，eval_runner.py 批量评估）

3. 技术深度（60秒）
   挑 1-2 个技术点深入：
   - "route_query() 是如何用关键词匹配来区分问题类型的..."
   - "LocalEmbeddings 的 Counter + 余弦相似度实现原理..."

4. 学习能力（20秒）
   "每个单元都有文档总结和面试题复盘，
   养成了边实践边系统化的习惯。"
```

---

## 6. 代码文件

| 文件                             | 内容                                                          |
| -------------------------------- | ------------------------------------------------------------- |
| `portfolio_builder.py`           | 5 个演示：项目扫描、亮点卡片、技术矩阵、README 生成、报告导出 |
| `data/portfolio_report.md`       | 自动生成的完整作品集报告（运行后生成）                        |
| `data/unit14_readme_template.md` | 星智 Agent v3 的 README 模板（运行后生成）                    |

---

## 7. 面试高频题

**Q1：作品集里哪个项目最能代表你的技术水平？怎么介绍它？**

> A：主推「星智 Agent v3」（unit14-rag-agent），因为它整合了最多技术层次。介绍时按三个维度：
>
> 1. **解决了什么问题**：LLM 知识截止 → RAG 检索实时知识；静态问答 → 路由决策区分问题类型
> 2. **技术选型理由**：为什么用 LangGraph StateGraph 而不是纯 LangChain（有状态、可扩展节点）；为什么用 LocalEmbeddings 而不是真实嵌入模型（教学场景零 API 依赖，核心是展示可替换设计）
> 3. **量化结果**：3 个核心文件，端到端 RAG Pipeline，eval_runner.py 支持批量评估  
>    面试官更看重你能不能说清楚"为什么这样设计"，而不仅是"做了什么"。

---

**Q2：项目里的 LocalEmbeddings 是什么？为什么不用真正的嵌入模型？**

> A：LocalEmbeddings 是为了绕过 API 限制（我们的 DashScope 端点不支持 embeddings）自己实现的教学嵌入层，基于 Python 标准库 `collections.Counter` 的词频向量（对 token 计数，再做余弦相似度比较），零外部依赖。  
> 优点：无需 API key、无网络延迟、实现透明可读（`local_embeddings.py` 约 50 行）。缺点：语义理解比真实嵌入模型（text-embedding-v3）差很多，无法捕获同义词和语义关联。  
> 生产中替换一行代码：`embeddings = DashScopeEmbeddings(model="text-embedding-v3")` 即可，其余代码不变。这体现了嵌入层抽象的价值：实现可替换，上层逻辑稳定。

---

**Q3：GitHub 上的项目 README 怎么让技术面试官一眼相中？**

> A：技术面试官看 README 的顺序：1）项目名+一句话描述 2）演示截图/输出 3）架构图 4）快速开始命令。三个关键原则：
>
> 1. **具体不空洞**："RAG 系统，14 文档，准确率 100%"比"实现了 RAG 功能"有说服力 10 倍
> 2. **架构图优先**：ASCII 图比文字段落更易扫描
> 3. **可复现**：提供完整 `pip install + python xxx.py`，让面试官 5 分钟跑通，加分巨大

---

**Q4：如果要把这个项目做得更"生产级"，你会加什么？**

> A：三个优先级最高的改进：
>
> 1. **真实嵌入模型**：换用 `text-embedding-v3` 或本地 `bge-m3`，语义质量大幅提升
> 2. **评估框架**：接入 RAGAS，自动计算 faithfulness / answer_relevancy / context_recall，而不是手工评测
> 3. **持久化记忆**：将 `MemorySaver`（内存）换为 `SqliteSaver`，避免服务重启丢失对话历史  
>    其次是：流式 API（FastAPI + SSE）、错误重试（tenacity）、可观测性（LangSmith）。

---

**Q5：解释一下简历中"工具扩展零 if-else"是什么意思？**

> A：传统工具分发代码：
>
> ```python
> if tool_name == "weather": get_weather(...)
> elif tool_name == "calc": calculate(...)
> elif tool_name == "note": write_note(...)
> ```
>
> 每新增工具都要加一个 elif。OpenAI Function Calling 的方式是：把工具列表（含描述）传给 LLM，LLM 根据描述决定调用哪个工具，结果中包含工具名，代码用字典查找：
>
> ```python
> tool_map = {t.__name__: t for t in tools}
> result = tool_map[tool_call.name](tool_call.args)
> ```
>
> 新增工具只需增加一个 `@tool` 函数，零改动主流程，这才叫"零 if-else 扩展"。

---

**Q6：如何在简历项目描述中"量化"一个没有用户数据的个人学习项目？**

> A：没有 DAU 或营收数据时，用三类可测量指标：
>
> 1. **规模指标**：知识库 N 文档、N 个工具、N 个模块、N 行代码
> 2. **评估指标**：测试集准确率 X%（构造评估集，运行 `run_batch_eval()`）
> 3. **对比指标**：相比 X 方案，Y 指标提升 Z%（如 CRAG 比普通 RAG 召回率高 10-15%）  
>    本项目使用：端到端 RAG Pipeline、eval_runner.py 批量评估、LocalEmbeddings 词频检索（可替换为生产嵌入模型）。
