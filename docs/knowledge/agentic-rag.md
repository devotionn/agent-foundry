# Agentic RAG — 速查知识卡

> **一句大白话**：Agentic RAG = 普通 RAG + 决策层。系统在检索前先判断"查哪个库"，检索后判断"结果够不够用"，多次失败后有兜底策略，改动后有评测证明"没改坏"。

---

## 1. 核心区别：普通 RAG vs Agentic RAG

| 维度     | 普通 RAG                   | Agentic RAG                       |
| -------- | -------------------------- | --------------------------------- |
| 知识库   | 单一，所有问题都去同一个库 | 多知识库，先路由再检索            |
| 质量判断 | 无，检索到什么就用什么     | `should_retry_retrieval()` 设门槛 |
| 失败处理 | 无，用低质量内容硬生成     | retry → fallback 降级链           |
| 系统验证 | 靠主观感觉                 | 离线评测，量化 pass_rate          |
| 流程形状 | 线性，固定一条路           | 有分支和循环（DAG/状态机）        |

---

## 2. 四层能力

```
Layer 1  路由（Route）
         route_query(question) → "tech" | "career" | "direct"
         作用：把问题发到匹配的知识库

Layer 2  质量门控（Quality Gate）
         should_retry_retrieval(hits, threshold) → bool
         作用：检索结果不达标时不允许生成

Layer 3  决策（Decision）
         choose_next_step(route, hits, retry_count) → "answer" | "retry" | "fallback"
         作用：把前两层的信号合并成"下一步做什么"

Layer 4  评测（Evaluation）
         judge_answer(answer, keywords) → {score, passed}
         run_offline_eval(cases) → {pass_rate, route_accuracy}
         作用：量化验证，防止回归
```

---

## 3. 决策树

```
问题
 ├─ route_query() = "direct"  →  answer（不检索，直接回答）
 │
 └─ route_query() ∈ {"tech","career"}
      │
      ├─ 检索 top-K 块
      │
      └─ should_retry_retrieval(hits)?
           ├─ False（质量够）  →  answer
           └─ True（质量差）
                ├─ retry_count < max_retries  →  retry
                └─ retry_count >= max_retries  →  fallback
```

---

## 4. 关键参数速查

| 参数                | 默认值       | 含义                                                   |
| ------------------- | ------------ | ------------------------------------------------------ |
| `threshold` (retry) | 0.1          | top-score 低于此值触发重试（LocalEmbeddings 词频余弦） |
| `max_retries`       | 1            | 最多重试多少次再触发 fallback                          |
| `judge passed`      | score >= 0.5 | 关键词覆盖 50% 以上视为答案合格                        |

---

## 5. 与其他知识卡的关系

```
rag.md          Unit 12 的 RAG 六步管道（检索基础）
  ↓ 加上持久化 + 变更检测
vectordb.md     Unit 13 的索引工程化
  ↓ 加上路由 + 决策 + 评测
agentic-rag.md  ← 你在这里   （本卡）
  ↓ 加上状态管理 + 多步循环
langgraph.md    LangGraph 的 StateGraph 实现完整 Agent 循环
```

---

## 6. 代码与 Unit 14 的映射

| 函数 / 类                                         | 文件                       | 教程章节 |
| ------------------------------------------------- | -------------------------- | -------- |
| `route_query()`                                   | `unit14_shared.py`         | §9.1     |
| `route_query_with_decision()` → `RouteDecision`   | `unit14_shared.py`         | §9.1     |
| `should_retry_retrieval()`                        | `unit14_shared.py`         | §9.2     |
| `build_retry_decision()` → `RetryDecision`        | `unit14_shared.py`         | §9.2     |
| `choose_next_step()`                              | `unit14_shared.py`         | §9.3     |
| `build_next_step_decision()` → `NextStepDecision` | `unit14_shared.py`         | §9.3     |
| `EvalCase` TypedDict                              | `eval_runner.py`           | §9.4     |
| `judge_answer()`                                  | `unit14_shared.py`         | §9.5     |
| `build_eval_result()` → `EvalResult`              | `unit14_shared.py`         | §9.5     |
| `run_offline_eval()`                              | `unit14_shared.py`         | §9.6     |
| `build_eval_summary()` → `EvalSummary`            | `unit14_shared.py`         | §9.6     |
| `build_graph()` → `StateGraph`                    | `langgraph_rag_runtime.py` | §18      |

**三轨架构一览：**

```
unit14_shared.py          ← 纯逻辑层（无副作用，完全可测）
  ├── rag_agent_graph.py  ← 离线决策轨（薄壳包装 + run_demo）
  ├── eval_runner.py      ← 离线评测轨（薄壳包装 + run_demo）
  └── langgraph_rag_runtime.py ← 真实 runtime（StateGraph，可选依赖）
```

---

## 7. 最小示例（纯标准库）

```python
TECH_KW   = ["rag", "向量", "检索", "langgraph"]
CAREER_KW = ["面试", "简历", "求职"]

def route_query(q):
    q = q.lower()
    t = sum(1 for kw in TECH_KW   if kw in q)
    c = sum(1 for kw in CAREER_KW if kw in q)
    if t == 0 and c == 0: return "direct"
    return "tech" if t >= c else "career"

def should_retry(hits, threshold=0.1):
    return not hits or float(hits[0].get("score", 0)) < threshold

def next_step(route, hits, retry_count, max_retries=1):
    if route == "direct":           return "answer"
    if not should_retry(hits):      return "answer"
    if retry_count < max_retries:   return "retry"
    return "fallback"

def judge(answer, keywords):
    matched = [kw for kw in keywords if kw in answer]
    score   = len(matched) / len(keywords) if keywords else 1.0
    return {"score": round(score, 2), "passed": score >= 0.5,
            "matched": matched}

# 测试
print(route_query("RAG 检索"))            # tech
print(route_query("面试准备"))            # career
print(route_query("你好"))               # direct
print(next_step("tech", [{"score":0.03}], 0))  # retry
print(next_step("tech", [{"score":0.45}], 0))  # answer
print(judge("先检索再拼 Prompt 最后生成", ["检索","Prompt","生成"]))
# {'score': 1.0, 'passed': True, 'matched': ['检索', 'Prompt', '生成']}
```

---

## 8. 常见坑

| 坑                     | 表现                                    | 解法                                                     |
| ---------------------- | --------------------------------------- | -------------------------------------------------------- |
| threshold 太高         | 每次都触发 retry，即使结果够好          | 分析 score 分布后再定值                                  |
| threshold 太低         | 接受了低质量检索，答案胡说              | 用真实查询测分布，找合理下界                             |
| max_retries=0          | 第一次失败就 fallback，永不重试         | 至少设为 1                                               |
| judge 关键词区分大小写 | "faiss" 不匹配 "FAISS"                  | 关键词与答案 `.lower()` 统一                             |
| BOM 问题               | `json.load()` 报 `Unexpected UTF-8 BOM` | 用 Python `pathlib.write_text(encoding="utf-8")` 写 JSON |

---

## 9. 生产升级路径

| 组件       | 学习版（Unit 14）      | 生产版                                 |
| ---------- | ---------------------- | -------------------------------------- |
| 路由       | 关键词匹配             | LLM few-shot / fine-tuned 分类器       |
| 路由知识库 | .md 文件               | ChromaDB / Qdrant collection           |
| 质量门控   | 词频余弦 threshold=0.1 | Embedding 余弦 threshold≈0.6           |
| 重试策略   | 原问题重试             | Query rewriting（改写问题）再重试      |
| 评测指标   | 关键词覆盖率           | RAGAS：faithfulness + answer_relevancy |
| 评测触发   | 手动运行脚本           | CI/CD，每次 PR 合并自动跑              |

---

## 10. 面试表达要点

- **路由的意义**："在多知识库场景下，先分类再检索可以显著提升 precision。把相关文档限定在正确的知识库里，减少噪声"。
- **重试的意义**："检索质量门控让系统拒绝用低相关性内容生成答案，而不是'垃圾进垃圾出'"。
- **评测的意义**："Agent 系统改动频繁，没有离线评测就无法量化验证改动是否破坏了已有行为"。
- **区别 Agent 和 Chain**："Chain 是固定流程，Agent 在关键节点有条件分支，能选择不同路径"。

---

## 11. Windows 操作速查

```powershell
# 运行决策演示
cd C:\path\to\agent-foundry
.\.venv-course\Scripts\Activate.ps1
python projects\phase2-agent-core\unit14-rag-agent\rag_agent_graph.py

# 运行评测演示
python projects\phase2-agent-core\unit14-rag-agent\eval_runner.py
```

注意：必须从项目根目录运行，否则 `shared/` 导入失败。
