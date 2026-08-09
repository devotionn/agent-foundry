# Unit 14 — Agentic RAG：把路由、检索、质量判断串成一个系统

> **一句大白话**：这节课把前三节学的 RAG 管道（Unit 12）、索引工程化（Unit 13）用 LangGraph 风格的决策函数串起来，加上"真的会评测自己"的离线评估模块——Phase 2 的收官之作。
> **本节完全离线**：路由用关键词匹配，评判用关键词覆盖，不调任何 API，全部本地运行。
> **主动实验**：[先实现评测契约，再回来看完整 Agent](../../labs/unit14-rag-eval/README.md)

---

## 目录

1. 这节课要做什么
2. 先建立整体认知
3. 数据是怎么流动的
4. Windows 环境准备
5. Linux 生产环境下的对应认知
6. 项目文件说明
7. 先跑一个最小结果出来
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

学到这里，你已经有了：

- Unit 12 的 RAG 六步管道（读文档→切块→向量化→检索→组装 Prompt→生成）
- Unit 13 的索引工程化（持久化 + 变更检测 + metadata 过滤 + 选型判断）

但还有三个关键问题没有解决：

| 问题               | 表现                         | 影响                                                  |
| ------------------ | ---------------------------- | ----------------------------------------------------- |
| **检索不分场景**   | 所有问题都去同一个知识库检索 | "AI 工程师怎么找工作"和"RAG 原理是什么"不该查同一个库 |
| **检索质量无判断** | 检索结果再差也硬生成答案     | 用垃圾数据生成一个听起来正经的错误答案                |
| **系统改动无验证** | 靠主观感觉判断系统好不好     | 改了一处，另一处悄悄变差但你不知道                    |

Unit 14 用三个核心函数逐一解决：

| 问题           | 解决方案                                                                  | 函数                                              |
| -------------- | ------------------------------------------------------------------------- | ------------------------------------------------- |
| 检索不分场景   | **路由（Route）**：先判断问题属于哪个知识域                               | `route_query()`                                   |
| 检索质量无判断 | **质量门控 + 重试（Retry/Fallback）**：分数太低就重试，多次失败就降级回答 | `should_retry_retrieval()` + `choose_next_step()` |
| 系统改动无验证 | **离线评测（Offline Eval）**：用测试集跑回归，量化证明"没改坏"            | `judge_answer()` + `run_offline_eval()`           |

### 这节课还修复了一个文档 Bug

本仓库当前以 `projects/phase2-agent-core/unit14-rag-agent/` 作为 Unit 14 的正式目录。如果你在旧版文档或历史讨论里看到过 `unit14-agent/`，请以当前仓库中的真实目录为准。

---

## 2. 先建立整体认知

### 普通 RAG vs Agentic RAG

普通 RAG（Unit 12）的流程像一条固定流水线：

```
问题 → 检索 → 拼 Prompt → LLM 生成 → 答案
```

没有分叉，没有判断，结果好不好全靠运气。

Agentic RAG 在关键节点加了"智能决策层"：

```
问题
  ├─ route_query() ─→ tech KB
  │                   career KB
  │                   direct（无需检索）
  │
  ├─ 检索 top-K 块
  │
  ├─ should_retry_retrieval()
  │   ├─ 分数太低 → choose_next_step() = retry（改写问题重新检索）
  │   ├─ 超过重试上限 → fallback（用默认回答）
  │   └─ 分数够好 → answer（基于检索内容生成）
  │
  └─ eval_runner.judge_answer() ← 离线评测，独立于答案生成链
```

### 类比：餐厅的点单流程

> 普通 RAG = 没有菜单的食堂，所有人排同一队，厨房随便做。
> Agentic RAG = 有分区的餐厅：先问你是点中餐还是西餐（路由），做出来先试味（质量判断），不好重做（重试），实在不行上默认套餐（fallback），最后有顾客满意度调查（评测）。

**两者的技术对应：**

- 分区 = 知识库路由（tech KB / career KB）
- 试味 = `should_retry_retrieval()`（top score 够不够）
- 顾客满意度调查 = `judge_answer()` + `run_offline_eval()`

---

## 3. 数据是怎么流动的

### `rag_agent_graph.py` / `unit14_shared.py` 数据流（离线决策轨）

```
data/manual_cases.json
      │
      ▼ load_manual_cases()
[{type, case_id, question, expected_route, ...}]    ← 23 条测试用例（3个类型）
      │
      ├─ type="route"     → route_query(question)       → "tech"/"career"/"direct"
      │                     对比 expected_route → ✓/✗
      │
      ├─ type="retry"     → build_retry_decision([{"score": mock_top_score}], threshold)
      │                     → RetryDecision.should_retry → 对比 expected_retry → ✓/✗
      │
      └─ type="next_step" → build_next_step_decision(route, hits, retry_count, max_retries)
                            → NextStepDecision.normalized_step → 对比 expected_step → ✓/✗
```

### `eval_runner.py` / `unit14_shared.py` 数据流（离线评测轨）

```
data/eval_cases.json
      │
      ▼ load_eval_cases()
[{case_id, question, answer, expected_keywords, expected_route}]   ← 10 条评测用例
      │
      ├─ route_query(question) → 对比 expected_route → route_ok = True/False
      │
      └─ judge_answer(answer, expected_keywords)
           ├─ 检查每个 keyword 是否在 answer 里 → matched / missed
           ├─ score = len(matched) / len(keywords)
           └─ passed = score >= 0.5
      │
      ▼ build_eval_summary(all_cases)  → EvalSummary 数据类
{"total":10, "passed":9, "failed":1, "pass_rate":0.9, "route_accuracy":1.0, ...}
   ↑ eval_fail_case 是刻意设计的失败用例，验证评测模块能发现退化
```

### `langgraph_rag_runtime.py` 数据流（真实 runtime 轨）

```
问题字符串
      │
      ▼ _route_node(state)
    state.route ∈ {"tech", "career", "direct"}
      │
      ▼ _retrieve_node(state)
    state.hits = rank_texts(question, chunks, top_k=3)
      │
      ▼ _quality_gate_router(state)   ← 条件边
      ├─ "answer_from_retrieval"  → _answer_from_retrieval_node
      ├─ "direct_answer"          → _direct_answer_node
      └─ "rewrite_query"          → _rewrite_query_node → 回到 retrieve（循环）
      │
      ▼
    state.answer = "..."
```

---

## 4. Windows 环境准备

**本节完全离线，不需要 API Key，不需要安装任何额外包。**

路由用关键词匹配，评判用关键词覆盖，无任何外部依赖。

```powershell
# 确认 venv 已激活
cd C:\path\to\agent-foundry
.\.venv-course\Scripts\Activate.ps1

# 确认课程验证版本为 Python 3.11 或 3.12
python --version

# 不需要 pip install 任何额外内容！
```

---

## 5. Linux 生产环境下的对应认知

| 维度         | 本节（学习版）                           | 生产推荐                                     |
| ------------ | ---------------------------------------- | -------------------------------------------- |
| 知识库路由   | **关键词匹配（规则引擎，不是 AI 决策）** | LLM few-shot 分类（见 Section 9.1 升级示例） |
| 路由知识库   | 两个 .md 文件                            | ChromaDB / Qdrant collection 各一个          |
| 质量判断阈值 | 固定 0.1（词频余弦）                     | 动态阈值，基于 Embedding 距离分布            |
| 评测指标     | 关键词覆盖率（离线模板）                 | RAGAS（faithfulness + answer_relevancy）     |
| 评测触发     | 手动运行 `eval_runner.py`                | CI/CD pipeline，每次 merge 自动评测回归      |

---

## 6. 项目文件说明

```
unit14-rag-agent/
├── unit14_shared.py     ← ★ 核心纯逻辑层：所有可测函数集中在这里
│                           常量、数据类、路由、质量门控、评测、知识库加载
├── rag_agent_graph.py   ← 薄壳包装：re-export unit14_shared 接口，run_demo()
├── eval_runner.py       ← 薄壳包装：re-export 评测接口，run_demo()
├── langgraph_rag_runtime.py  ← LangGraph StateGraph 运行时（可选 langgraph 包）
├── data/
│   ├── manual_cases.json     ← 23 条决策测试用例（route + retry + next_step）
│   ├── eval_cases.json       ← 10 条离线评测用例（答案 + 期望关键词）
│   └── knowledge/
│       ├── tech-kb.md        ← 技术知识库（AI 工程、RAG、LangGraph、评测）
│       └── career-kb.md      ← 职业知识库（面试准备、简历、作品集、求职）
│
projects/phase2-agent-core/shared/
├── data_utils.py             ← load_json() / read_source_documents()
└── local_embeddings.py       ← LocalEmbeddings / rank_texts()（词频余弦检索）
```

### 三轨架构

```
                ┌─────────────────────────────┐
                │      unit14_shared.py        │
                │   (纯逻辑层，完全可测)         │
                │  常量 / 数据类 / 路由 / 质量   │
                │  门控 / 评测 / 渲染助手        │
                └────────────┬────────────────┘
                             │ re-export / 调用
          ┌──────────────────┼──────────────────┐
          ▼                  ▼                  ▼
  rag_agent_graph.py   eval_runner.py   langgraph_rag_runtime.py
  (离线决策轨演示)      (离线评测轨演示)   (真实 LangGraph 运行时)
```

**为什么技术和职业知识库分开？**

技术问题（"RAG 怎么实现"）和职业问题（"面试怎么准备"）的答案来源完全不同。混在一起检索会导致"问 RAG 技术原理"却返回"面试如何准备"类的不相关片段。路由的本质就是**把不同类型的问题发到正确的知识库**。

---

## 7. 先跑一个最小结果出来

### 预期输出 — `rag_agent_graph.py`

```
====================================================
Unit 14 / Agentic RAG 决策演示
====================================================

【route_query 演示】
  ✓ Q: 'RAG 的检索步骤是什么'
     路由: tech  (期望 tech)
  ✓ Q: 'LangGraph 适合解决什么类型的问题'
     路由: tech  (期望 tech)
  ✓ Q: '向量数据库和检索引擎有什么区别'
     路由: tech  (期望 tech)
  ✓ Q: 'AI 工程师面试应该怎么准备'
     路由: career  (期望 career)
  ✓ Q: '你好，最近天气怎么样'
     路由: direct  (期望 direct)

【should_retry_retrieval 演示】
  ✓ top_score=0.05  threshold=0.1  should_retry: True  (期望 True)
  ✓ top_score=0.35  threshold=0.1  should_retry: False  (期望 False)

【choose_next_step 演示】
  ✓ route=direct  top_score=0.0  retry_count=0
     next_step: answer  (期望 answer)
  ✓ route=tech    top_score=0.03  retry_count=0
     next_step: retry  (期望 retry)
  ✓ route=tech    top_score=0.03  retry_count=1
     next_step: fallback  (期望 fallback)
  ✓ route=tech    top_score=0.45  retry_count=0
     next_step: answer  (期望 answer)
```

**观察要点：**

- 5条 route 测试全部 ✓，关键词匹配准确路由
- `top_score=0.05 < threshold=0.1` → 需要重试；`top_score=0.35 >= 0.1` → 不需要重试
- `choose_next_step` 展示了四种组合：direct/低分首次/低分超限/高分正常

### 预期输出 — `eval_runner.py`

```
====================================================
Unit 14 / 离线评测演示
====================================================

【每条样例的评判结果】

  eval_rag_flow
  Q: RAG 的标准流程包含哪些步骤
  路由: ✓ tech  (期望 tech)
  答案: ✓ score=1.0  matched=['检索', 'Prompt', '生成']  missed=[]

  eval_langgraph_purpose
  Q: LangGraph 解决什么类型的问题
  路由: ✓ tech  (期望 tech)
  答案: ✓ score=1.0  matched=['状态', '工作流', '分支']  missed=[]

  eval_career_interview
  Q: AI 工程师面试怎么准备
  路由: ✓ career  (期望 career)
  答案: ✓ score=1.0  matched=['面试', 'RAG', '项目']  missed=[]

  eval_vectordb_diff
  Q: 向量数据库和检索引擎有什么区别
  路由: ✓ tech  (期望 tech)
  答案: ✓ score=1.0  matched=['FAISS', 'ChromaDB', '持久化']  missed=[]

【评测汇总】
  总计: 4  通过: 4  失败: 0
  答案通过率: 100%  路由准确率: 100%
```

---

## 8. 安装与运行

```powershell
# 从项目根目录运行（必须！shared/ 在 phase2-agent-core/ 下）
cd C:\path\to\agent-foundry

# 激活虚拟环境
.\.venv-course\Scripts\Activate.ps1

# 决策演示：路由 + 质量判断 + 下一步选择
python projects\phase2-agent-core\unit14-rag-agent\rag_agent_graph.py

# 评测演示：answer 评判 + 回归评测汇总
python projects\phase2-agent-core\unit14-rag-agent\eval_runner.py
```

**Linux 对应写法：**

```bash
cd ~/my-first-agent
source .venv-course/bin/activate
python projects/phase2-agent-core/unit14-rag-agent/rag_agent_graph.py
python projects/phase2-agent-core/unit14-rag-agent/eval_runner.py
```

---

## 9. 核心代码讲解

### 9.1 `route_query()` — 把问题发到正确的知识库

> ⚠️ **重要认知：当前实现是关键词匹配，不是 AI 决策**
>
> `route_query()` 用的是**关键词集合计数**，本质上是规则引擎，不是 LLM 分类。
> 这是刻意的教学设计选择：先用可预测的确定性逻辑搞清楚"路由这一步在做什么"，
> 再按需升级到 LLM 路由（见本节末尾的"升级到 LLM 路由"部分）。

```python
TECH_KEYWORDS = {"langchain", "langgraph", "rag", "embedding", "向量", "检索", ...}
CAREER_KEYWORDS = {"面试", "简历", "求职", "作品集", "职业", ...}

def route_query(question: str) -> Literal["tech", "career", "direct"]:
    q_lower = question.lower()
    tech_score   = sum(1 for kw in TECH_KEYWORDS   if kw in q_lower)
    career_score = sum(1 for kw in CAREER_KEYWORDS if kw in q_lower)
    if tech_score == 0 and career_score == 0:
        return "direct"   # 无任何关键词 → 不需要检索，直接回答
    return "tech" if tech_score >= career_score else "career"
```

**这段代码做什么：** 扫描问题里的关键词，哪类词更多就路由到哪个知识库。两者都没词就返回 "direct"（如"你好"、"天气怎么样"这类问题根本不需要检索）。

**为什么用关键词匹配而非 LLM？**

| 维度     | 关键词匹配（当前）   | LLM 路由（生产升级版）                              |
| -------- | -------------------- | --------------------------------------------------- |
| 成本     | 零成本，无 API 调用  | 每次路由耗一次 LLM 调用                             |
| 速度     | 微秒级               | 200ms~1s                                            |
| 准确率   | 关键词边界清晰时够用 | 能处理隐式意图（"推荐 AI 书"是 tech 还是 career？） |
| 可调试性 | 完全可预测，便于测   | 输出不确定，需要评测                                |
| 适用场景 | 知识库边界清晰       | 知识库边界模糊、意图复杂                            |

本节选关键词匹配的核心原因：**让 route_query() 的行为完全可预测**——这样 `manual_cases.json` 的 11 条测试用例才能 100% 稳定通过，让你专注于理解"路由层的职责"，而不是调试 LLM 的不确定性。

**`q_lower = question.lower()` 有什么用？** "RAG"和"rag"在用户输入里都可能出现。全部转小写后，关键词表里写 `"rag"` 就能同时匹配 RAG、rag、Rag 等写法。

---

#### 升级到 LLM 路由（生产参考）

理解了关键词路由的逻辑之后，生产系统里可以把 `route_query()` 替换为以下 LLM few-shot 版本。**两者接口完全相同**（输入 `question: str`，输出 `"tech" | "career" | "direct"`），其余代码不需要改。

```python
# rag_agent_graph_llm_router.py — 生产级 LLM 路由版本（需要 API Key）
from openai import OpenAI
import os

_client = OpenAI(
    api_key=os.getenv("DASHSCOPE_API_KEY"),
    base_url=os.getenv("BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1"),
)
_MODEL = os.getenv("DEFAULT_MODEL", "qwen-plus")

_ROUTE_SYSTEM = """\
你是一个问题分类助手，只能输出以下三个词之一，不要输出任何其他内容：
- tech     （问题涉及 AI/RAG/LangChain/LangGraph/向量数据库等技术话题）
- career   （问题涉及面试/简历/求职/作品集/职业发展等话题）
- direct   （其他问题，不需要查知识库，直接回答）

示例：
用户: RAG 检索步骤是什么    → tech
用户: AI 工程师面试怎么准备  → career
用户: 你好，今天天气如何      → direct
用户: 推荐几本 AI 方向的书    → tech
用户: 做完项目如何写简历      → career
"""

def route_query_llm(question: str) -> RouteType:
    """LLM few-shot 路由版本，接口与 route_query() 完全相同。"""
    resp = _client.chat.completions.create(
        model=_MODEL,
        messages=[
            {"role": "system", "content": _ROUTE_SYSTEM},
            {"role": "user",   "content": question},
        ],
        temperature=0,
        max_tokens=5,
        extra_body={"enable_thinking": False},
    )
    result = resp.choices[0].message.content.strip().lower()
    if result in {"tech", "career", "direct"}:
        return result  # type: ignore[return-value]
    return "direct"  # 解析失败时安全降级


# 使用时只需把调用方的 route_query 替换为 route_query_llm：
# from rag_agent_graph_llm_router import route_query_llm as route_query
```

**升级前后的对比测试：**

```python
# 关键词路由容易出错的边界案例
print(route_query("推荐几本 AI 工程方向的书"))   # 可能返回 direct（无关键词）
print(route_query_llm("推荐几本 AI 工程方向的书"))  # 返回 tech（LLM 理解语义）

print(route_query("我做完 RAG 项目怎么写简历"))   # 可能返回 tech（rag 关键词胜出）
print(route_query_llm("我做完 RAG 项目怎么写简历"))  # 返回 career（整体意图是求职）
```

### 9.2 `should_retry_retrieval()` — 质量门控

```python
def should_retry_retrieval(
    hits: list[dict],
    threshold: float = 0.1,
) -> bool:
    if not hits:
        return True  # 没找到任何结果 → 必须重试
    return float(hits[0].get("score", 0)) < threshold
```

**这段代码做什么：** 检查检索结果的"最高分"是否达到了质量门槛。低于阈值意味着：检索到的最佳文档片段跟问题也只是泛泛相关，基于这个内容生成答案很可能不准。

**为什么默认阈值是 0.1？**

用 `LocalEmbeddings`（词频余弦）时：

- score > 0.3：问题和文档有大量共同词，高度相关
- score 0.1~0.3：有一定相关性
- score < 0.1：相关词极少，几乎是凑巧命中

生产环境用真实 Embedding（如 sentence-transformers）时，阈值通常设在 0.5~0.75（Embedding 空间里的余弦相似度）。阈值需要根据你的 Embedding 模型和数据分布调整。

**为什么要有 `if not hits: return True`？**

空列表访问 `hits[0]` 会抛 `IndexError`。空结果意味着完全没有候选内容，当然应该重试。

### 9.3 `choose_next_step()` — 决策树的显式化

```python
def choose_next_step(
    route: RouteType,
    hits: list[dict],
    retry_count: int,
    max_retries: int = 1,
) -> Literal["answer", "retry", "fallback"]:
    if route == "direct":
        return "answer"                  # 不需要检索 → 直接回答
    if not should_retry_retrieval(hits):
        return "answer"                  # 检索质量够 → 可以回答
    if retry_count < max_retries:
        return "retry"                   # 质量差 + 还有重试机会 → 重试
    return "fallback"                    # 质量差 + 耗尽重试 → 降级回答
```

**这段代码做什么：** 把"系统下一步做什么"的决策逻辑变成一个干净的纯函数，而不是散落在业务代码各处的 if/else。

**为什么要把这个判断单独提出来？**

1. **可测试**：用 `manual_cases.json` 里的 `next_step` 用例直接测，不需要运行完整的检索和 LLM。
2. **可解释**：面试被问"你的 Agent 为什么这样做"时，能一句话说清楚："因为 top_score 低于阈值且重试次数已耗尽，所以触发了 fallback"。
3. **可扩展**：想加一种新的行为（如 "clarify" = 问用户说清楚点），只需在这个函数里加一个分支。

**four states 状态机：**

```
direct → answer（无需检索）
tech/career + 质量好 → answer
tech/career + 质量差 + retry_count < max → retry
tech/career + 质量差 + retry_count >= max → fallback
```

### 9.4 `EvalCase` TypedDict — 让评测数据结构自文档化

```python
class EvalCase(TypedDict):
    case_id: str
    question: str
    answer: str
    expected_keywords: list[str]
    expected_route: str
```

**这段代码做什么：** 定义评测用例的结构——每个用例必须有什么字段、字段类型是什么。

**为什么用 TypedDict 而不是普通 dict？**

1. 代码里能用 `case["question"]` 时有类型补全，减少拼写错误
2. 字段结构一目了然，看 class 定义就知道 eval_cases.json 应该长什么样

### 9.5 `judge_answer()` — 关键词覆盖率评判

```python
def judge_answer(answer: str, expected_keywords: list[str]) -> dict:
    if not expected_keywords:
        return {"score": 1.0, "passed": True, "matched": [], "missed": []}
    matched = [kw for kw in expected_keywords if kw in answer]
    score = len(matched) / len(expected_keywords)
    return {
        "score": round(score, 2),
        "passed": score >= 0.5,    # 关键词覆盖 >= 50% 视为通过
        "matched": matched,
        "missed": [kw for kw in expected_keywords if kw not in matched],
    }
```

**这段代码做什么：** 用"期望关键词的覆盖率"给答案打分。如果期望关键词是 `["检索", "Prompt", "生成"]`，答案里包含了这三个词就得 1.0 分，包含两个得 0.67，一个都没有得 0。

**为什么不用 LLM 打分？**

生产中 RAG 评测用 RAGAS（faithfulness + relevance + correctness），需要真实 LLM 接口。本节目标是展示"评测是一个独立可运行的模块"这个理念。关键词覆盖是最便宜的离线评测方案——不完美，但能发现明显的退化。

**`passed = score >= 0.5` 这个阈值意味着什么？** 答案里包含了至少一半的期望关键词，视为"大致回答到点上了"。你可以根据业务提高这个阈值。

### 9.6 `run_offline_eval()` — 批量回归评测

```python
def run_offline_eval(cases: list[EvalCase]) -> dict:
    results = []
    for case in cases:
        route_actual = route_query(case["question"])
        route_ok = route_actual == case.get("expected_route", route_actual)
        judgment = judge_answer(case["answer"], case["expected_keywords"])
        results.append({"case_id": ..., "route_ok": route_ok, **judgment})

    total = len(results)
    passed = sum(1 for r in results if r["passed"])
    return {
        "total": total, "passed": passed, "failed": total - passed,
        "pass_rate": ..., "route_accuracy": ..., "details": results,
    }
```

**这段代码做什么：** 对所有评测用例批量跑路由 + 答案评判，返回汇总报告。

**`details` 字段的作用：** 保留每条用例的详细结果，方便 debug("为什么这条用例失败了")。前四个字段是快速查看用的统计数字。

---

## 10. 关键数据 / 配置 / 输入输出讲解

### 10.1 `manual_cases.json` — 决策测试用例（11 条）

```json
[
  {"type": "route", "case_id": "route_tech_rag",
   "question": "RAG 的检索步骤是什么", "expected_route": "tech"},
  ...
  {"type": "retry", "case_id": "retry_low_score",
   "mock_top_score": 0.05, "threshold": 0.1, "expected_retry": true},
  ...
  {"type": "next_step", "case_id": "next_retry",
   "route": "tech", "mock_top_score": 0.03, "retry_count": 0,
   "max_retries": 1, "expected_step": "retry"},
]
```

**三种 type 各自测什么：**

| type        | 测试的函数                 | 关键字段                                                     |
| ----------- | -------------------------- | ------------------------------------------------------------ |
| `route`     | `route_query()`            | `question` → `expected_route`                                |
| `retry`     | `should_retry_retrieval()` | `mock_top_score` + `threshold` → `expected_retry`            |
| `next_step` | `choose_next_step()`       | `route` + `mock_top_score` + `retry_count` → `expected_step` |

**`mock_top_score` 字段的设计意图：** 模拟"检索引擎返回的最高分"，而不需要真正运行检索。这让你能在没有向量库的情况下测试决策函数的行为。

### 10.2 `eval_cases.json` — 离线评测用例（4 条）

```json
[
  {
    "case_id": "eval_rag_flow",
    "question": "RAG 的标准流程包含哪些步骤",
    "answer": "RAG 先检索文档片段，再把片段拼进 Prompt，让模型有根据地生成答案...",
    "expected_keywords": ["检索", "Prompt", "生成"],
    "expected_route": "tech"
  },
  ...
]
```

**字段说明：**

| 字段                | 类型      | 作用                                          |
| ------------------- | --------- | --------------------------------------------- |
| `case_id`           | str       | 唯一标识，debug 时用                          |
| `question`          | str       | 用于测试路由准确性                            |
| `answer`            | str       | 系统给出的答案（本节手写，生产中是 LLM 输出） |
| `expected_keywords` | list[str] | 答案里应该出现的词，用于 `judge_answer()`     |
| `expected_route`    | str       | 这条问题应该路由到哪里                        |

**生产环境里 `answer` 会从哪里来？** 生产环境中，`answer` 是 LLM 调用 `build_grounded_prompt()` 后生成的实际输出，每次 RAG 系统跑完后保存下来用于评测。本节手写是为了演示流程。

### 10.3 `data/knowledge/*.md` — 技术和职业知识库

| 文件           | 主题                         | 与路由的关系                           |
| -------------- | ---------------------------- | -------------------------------------- |
| `tech-kb.md`   | LangGraph / RAG / 向量数据库 | `route_query` 返回 "tech" 时检索此库   |
| `career-kb.md` | 面试准备 / 作品集 / 职业路径 | `route_query` 返回 "career" 时检索此库 |

**这两个文件在本节代码里被直接调用了吗？**

本节的 `rag_agent_graph.py` 和 `eval_runner.py` **没有**直接加载这两个 KB 文件（它们被列在 DATA_DIR 下，但 `run_demo()` 里不调用 `read_source_documents()`）。这是设计选择：本节专注于展示**决策层**（路由、重试、评测），检索执行层（向量化检索）已在 Unit 12/13 讲过，不重复演示。`tech-kb.md` / `career-kb.md` 是为后续搭建完整系统时准备的语料。

---

## 11. 关键概念速览

| 概念                 | 一句大白话                           | 代码体现                                | 最容易犯的错                                               |
| -------------------- | ------------------------------------ | --------------------------------------- | ---------------------------------------------------------- |
| **Query 路由**       | 先问"这个问题该查哪个库"             | `route_query()`                         | 所有问题用同一个知识库                                     |
| **质量门控**         | 检索结果不达标就不基于它回答         | `should_retry_retrieval()`              | 固定 threshold，没根据 Embedding 类型调整                  |
| **重试（Retry）**    | 质量不够，换个问法重试检索           | `choose_next_step()` 返回 "retry"       | 无限重试，没有 max_retries 上限                            |
| **降级（Fallback）** | 重试耗尽后，给用户一个诚实的兜底回答 | `choose_next_step()` 返回 "fallback"    | 没有 fallback，直接用垃圾检索结果生成答案                  |
| **离线评测**         | 用测试集批量验证，而不是靠眼睛看     | `judge_answer()` + `run_offline_eval()` | 改完代码不跑评测，靠主观感觉                               |
| **关键词覆盖率**     | 答案里出现了多少期望关键词           | `judge_answer(expected_keywords=...)`   | 把关键词评测当成生产级评测，实际只是离线估算               |
| **EvalCase**         | 一条评测用例的结构定义               | `class EvalCase(TypedDict)`             | eval_cases.json 字段写错了，TypedDict 告诉你应该有哪些字段 |
| **回归测试**         | 每次改动后重跑所有评测用例           | `run_offline_eval(all_cases)`           | 只测新功能，没测旧功能是否被破坏                           |

---

## 12. 为什么这么设计

### Q1：为什么路由用关键词匹配而不直接用 LLM？

两个原因：

1. **本节教的是"路由这个步骤的意义"**，而不是"用 LLM 做路由的最佳实践"。关键词匹配零成本、零延迟、结果可预测，完全能验证路由逻辑。
2. **生产中路由不一定要用 LLM**：如果知识库边界清晰（技术 vs 职业），关键词匹配+规则路由 already 够用，比 LLM 快100倍且无 API 成本。只有当意图模糊（如"推荐一些 AI 方向的书"到底是技术还是职业？）时才需要 LLM 路由。

### Q2：`judge_answer()` 的关键词覆盖阈值为什么是 0.5？

"包含了一半以上的期望关键词"是最低可接受标准。0.5 意味着：

- 3个关键词中包含2个 → 通过（0.67 >= 0.5）
- 3个关键词中只包含1个 → 不通过（0.33 < 0.5）

生产中阈值应该更高（0.7~1.0），且用语义相似度而非精确字符串匹配。本节用0.5是为了演示"评测通过"和"评测失败"两种状态。

### Q3：为什么 `choose_next_step()` 不直接触发重试，而只返回一个字符串？

**命令/查询分离（Command-Query Separation）原则：** 决策函数只负责说"下一步应该做什么"（返回字符串），不负责实际执行（调用检索、生成答案）。

好处：

1. 决策逻辑+执行逻辑分开，都可以单独测试
2. 在 LangGraph 里，这个返回值直接对应 `add_conditional_edges()` 的 mapping key
3. 调试时能直接测试决策是否正确，不需要运行实际的 LLM 调用

### Q4：`run_offline_eval()` 和 `judge_answer()` 的关系

`judge_answer()` = 对单条答案评判（单次调用）
`run_offline_eval()` = 对所有用例批量评判 + 汇总统计（多次调用 `judge_answer()` + `route_query()`）

类比：`judge_answer()` 是考卷批改一道题，`run_offline_eval()` 是把整套卷子批完后出成绩单。

---

## 13. 本地学习写法 vs Linux 生产写法

| 维度          | 本节学习版                 | 生产写法                                                   |
| ------------- | -------------------------- | ---------------------------------------------------------- |
| 路由          | 关键词匹配                 | LLM few-shot 分类 / BERT 分类器                            |
| 质量门控阈值  | 固定 0.1                   | 根据 Embedding 模型的 score 分布动态设置                   |
| 重试策略      | max_retries=1，不改写问题  | 改写 query（query rewriting）再重试                        |
| 评测指标      | 关键词覆盖率               | RAGAS：faithfulness / answer_relevancy / context_precision |
| 评测触发      | 手动运行脚本               | CI/CD 自动评测，每次 PR 合并时运行                         |
| 评测数据      | 手写 eval_cases.json       | 从用户真实反馈 / 标注团队 label 得来                       |
| Fallback 回答 | 函数返回 "fallback" 字符串 | 触发专门的 fallback 模板或转人工客服                       |

---

## 14. 一个最小可运行完整示例

以下代码综合展示本节三个核心机制，纯标准库，可直接运行：

```python
"""Unit 14 最小示例：路由 + 质量门控 + 评测，纯标准库。"""

# ── 1. 路由（关键词匹配）────────────────────────────────────
TECH_KW   = ["rag", "向量", "检索", "langgraph", "工作流"]
CAREER_KW = ["面试", "简历", "求职", "作品集"]

def route_query(q):
    q = q.lower()
    t = sum(1 for kw in TECH_KW   if kw in q)
    c = sum(1 for kw in CAREER_KW if kw in q)
    if t == 0 and c == 0: return "direct"
    return "tech" if t >= c else "career"

# ── 2. 质量门控 + 下一步决策 ─────────────────────────────────
def should_retry(hits, threshold=0.1):
    return not hits or float(hits[0].get("score", 0)) < threshold

def next_step(route, hits, retry_count, max_retries=1):
    if route == "direct":               return "answer"
    if not should_retry(hits):          return "answer"
    if retry_count < max_retries:       return "retry"
    return "fallback"

# ── 3. 离线评测 ──────────────────────────────────────────────
def judge(answer, keywords):
    matched = [kw for kw in keywords if kw in answer]
    score   = len(matched) / len(keywords) if keywords else 1.0
    return {"score": round(score, 2), "passed": score >= 0.5,
            "matched": matched, "missed": [k for k in keywords if k not in matched]}

def offline_eval(cases):
    results = []
    for c in cases:
        j = judge(c["answer"], c["keywords"])
        r_ok = route_query(c["question"]) == c["expected_route"]
        results.append({**j, "route_ok": r_ok, "case_id": c["case_id"]})
    passed = sum(1 for r in results if r["passed"])
    return {"total": len(results), "passed": passed,
            "pass_rate": f"{passed/len(results):.0%}" if results else "0%"}

# ── 演示 ─────────────────────────────────────────────────────
print(route_query("RAG 检索步骤"))           # → tech
print(route_query("面试怎么准备"))           # → career
print(route_query("你好"))                   # → direct
print(next_step("tech", [{"score": 0.03}], 0))  # → retry
print(next_step("tech", [{"score": 0.03}], 1))  # → fallback
print(next_step("tech", [{"score": 0.45}], 0))  # → answer

cases = [
    {"case_id": "c1", "question": "RAG 是什么",
     "answer": "RAG 先检索再用 Prompt 拼接生成答案",
     "keywords": ["检索", "Prompt", "生成"], "expected_route": "tech"},
    {"case_id": "c2", "question": "面试准备",
     "answer": "准备项目作品集，突出 RAG 设计经验",
     "keywords": ["项目", "RAG"], "expected_route": "career"},
]
print(offline_eval(cases))
# → {'total': 2, 'passed': 2, 'pass_rate': '100%'}
```

---

## 15. 新手检查清单

学完本节后，确认自己能回答：

- [ ] `route_query()` 返回 "direct" 是什么意思？什么样的问题会触发？
- [ ] `should_retry_retrieval()` 返回 True 意味着什么？什么时候返回 True？
- [ ] `choose_next_step()` 的四种返回值分别代表什么场景？
- [ ] 如果 `route="career"` 且 `top_score=0.3`（阈值0.1），返回什么？
- [ ] 如果 `route="tech"` 且 `top_score=0.03`，`retry_count=2`，`max_retries=2`，返回什么？
- [ ] `judge_answer()` 的 `score=0.67` 代表什么，会 passed 吗？
- [ ] `run_offline_eval()` 中 `route_accuracy` 和 `pass_rate` 分别测什么？
- [ ] 为什么离线评测的 `answer` 字段是手写的，而不是 LLM 实时生成的？

---

## 16. 常见问题与排错指南

### Q: `ModuleNotFoundError: No module named 'shared'`

同 Unit 12/13——必须从项目根目录运行：

```powershell
# ❌ 错误
cd projects\phase2-agent-core\unit14-rag-agent
python rag_agent_graph.py

# ✅ 正确
cd C:\path\to\agent-foundry
python projects\phase2-agent-core\unit14-rag-agent\rag_agent_graph.py
```

### Q: `ModuleNotFoundError: No module named 'rag_agent_graph'` （运行 eval_runner.py）

`eval_runner.py` 需要导入 `rag_agent_graph`，必须从项目根目录运行，同时 `eval_runner.py` 已在 `sys.path.insert` 里加了当前目录。从根目录运行即可解决。

### Q: `json.decoder.JSONDecodeError: Unexpected UTF-8 BOM`

PowerShell 的 `Set-Content` 默认写 UTF-8-BOM 格式，但 `data_utils.py` 用 `encoding="utf-8"` 打开（不带 BOM）。解决方法：用 Python 重新写 JSON 文件：

```python
import json, pathlib
data = [{"case_id": "..."}]
pathlib.Path("data/eval_cases.json").write_text(
    json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
)
```

### Q: `route_query("AI 工程师面试")` 返回 "tech" 而不是 "career"？

检查关键词表：`CAREER_KEYWORDS` 里有 "面试"，"AI 工程师面试" 里包含 "面试"。如果路由错了，可能是 TECH_KEYWORDS 里有和问题匹配的词（如 "agent"）。用 career_score 和 tech_score 各自打印来确认。

### Q: `judge_answer()` 里的关键词是精确匹配还是语义匹配？

**精确字符串包含**（`kw in answer`）。"检索"不会匹配"检索器"（因为直接用 `in`，前者在后者的子字符串里）。"FAISS" 区分大小写，"faiss" 不匹配 "FAISS"。

### 常见错误速查表

| 错误 / 现象                            | 原因                                    | 解决                                                     |
| -------------------------------------- | --------------------------------------- | -------------------------------------------------------- |
| `ModuleNotFoundError: shared`          | 从错误目录运行                          | 从项目根目录运行                                         |
| `ModuleNotFoundError: rag_agent_graph` | eval_runner.py 没找到同目录模块         | 确保从根目录运行                                         |
| `JSONDecodeError: UTF-8 BOM`           | PowerShell 写了 BOM 格式                | 用 Python 的 `pathlib.write_text(encoding="utf-8")` 重写 |
| route 总返回 "direct"                  | 问题里的关键词不在 TECH/CAREER_KEYWORDS | 检查关键词表，或调试 `q_lower` 变量                      |
| `judge_answer` score=0.0               | 期望关键词没有出现在答案里              | 检查 answer 里的确切用词，关键词区分大小写               |
| `choose_next_step` 永远 "fallback"     | max_retries 设为 0，任何重试都超限      | 确保 max_retries >= 1                                    |

---

## 17. 学完后的下一步学习路径

**Phase 2 在此收官。** 你已经从"能跑通一个 RAG demo"升级到了：

| 能力                                | 对应单元 |
| ----------------------------------- | -------- |
| 理解 RAG 的六步管道，能手写每步     | Unit 12  |
| 索引持久化、变更检测、metadata 过滤 | Unit 13  |
| 知识库路由、质量门控、离线评测      | Unit 14  |

**Unit 14 向生产升级需要的三件事：**

1. **路由升级**：把 `route_query()` 换成 `route_query_llm()`（见 Section 9.1 中的升级代码），处理意图模糊的边界问题（"推荐 AI 书籍"、"做完 RAG 项目怎么写简历"这类两类关键词都有或都没有的问题）
2. **评测升级**：换成 RAGAS（faithfulness + answer_relevancy，语义级评测）
3. **检索升级**：接入 ChromaDB（持久化 + 真实 Embedding，而非 LocalEmbeddings）

**Phase 3 预告：**

- Unit 15 — 作品集构建与项目展示
- Unit 16 — 面试表达与技术深度
- Unit 17 — 高阶主题：多 Agent 框架对比、生产 RAG 最佳实践

**学完 Unit 14 你已经能：**

- ✅ 设计 Agentic RAG 的路由层（知识库分区）
- ✅ 用质量门控避免基于低质量检索生成答案
- ✅ 实现 retry + fallback 让系统有降级能力
- ✅ 用离线评测量化验证系统没有退化
- ✅ 解释为什么评测必须和 Agent 一起设计（而不是最后补上）

**下一步：** [Phase 3 / Unit 15 — 作品集与项目展示](../phase3/unit15-portfolio.md)

## 18. 真实框架最小实验

本单元现在新增了 [langgraph_rag_runtime.py](../../projects/phase2-agent-core/unit14-rag-agent/langgraph_rag_runtime.py)。这不是离线规则函数的再包装，而是用真实 `StateGraph` 把 `route -> retrieve -> answer` 串成一张可执行图，并复用了本单元已有的知识库和离线评测。

```powershell
python projects/phase2-agent-core/unit14-rag-agent/langgraph_rag_runtime.py
```

建议你的学习顺序是：先跑 `rag_agent_graph.py` 理解决策函数，再跑 `langgraph_rag_runtime.py` 看这些决策如何挂到真实图结构里，最后再跑 `eval_runner.py` 做回归验证。
