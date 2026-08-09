# RAG（检索增强生成）— 让模型先查资料再回答

> **适用单元**：Unit 12+（贯穿所有 RAG 相关开发）
> **前置知识**：[LangChain Core](langchain-core.md) | [LangGraph](langgraph.md)
> **关联文档**：[Unit 12 教程](../phase2/unit12-rag.md)

---

## 1. 这个概念是什么

**一句大白话**：RAG = 在回答问题之前，先去文档库里找相关片段，把片段塞进 Prompt，让模型有据可查地回答。

全称 **Retrieval Augmented Generation（检索增强生成）**，三个词拆开来理解：

| 词                     | 含义                                |
| ---------------------- | ----------------------------------- |
| **Retrieval**（检索）  | 从文档库里找出和问题最相关的片段    |
| **Augmented**（增强）  | 把找到的片段作为额外信息补充给模型  |
| **Generation**（生成） | 模型基于问题 + 参考片段生成最终答案 |

---

## 2. 为什么会有这个概念

大语言模型有两个根本性局限：

**局限1：训练截止日期**
模型的知识来自训练数据，训练截止后的内容它一概不知（2024 年后的新闻、最新 API 文档、公司内部变更……）。

**局限2：没有"私有知识"**
你公司的内部规定、你自己的笔记、私有代码库——模型从未见过，无法回答。

解决方案有两条路：

| 方案                    | 原理                                          | 优点                       | 缺点                                 |
| ----------------------- | --------------------------------------------- | -------------------------- | ------------------------------------ |
| **Fine-tuning（微调）** | 用新数据重新训练模型，让它记住新知识          | 回答时不需要实时检索       | 成本极高，数据变了就要重训，泛化性差 |
| **RAG**                 | 不动模型，回答前先检索文档，把结果塞进 Prompt | 轻量、实时、文档更新即生效 | 依赖检索质量，文档质量差则答案差     |

现代生产系统绝大多数选 RAG。

---

## 3. 它解决什么问题

**没有 RAG 时：**

```python
# 模型只靠自己的"记忆"回答，无法回答私有知识
response = llm.invoke("我们公司的退款政策是什么？")
# → 模型编造一个答案，或说"我不知道"
```

**有了 RAG 后：**

```python
# 先检索，再回答
hits   = retrieve_chunks("退款政策", company_docs)
prompt = build_grounded_prompt("退款政策是什么？", hits)
response = llm.invoke(prompt)
# → 模型根据实际文档内容回答，可信、可溯源
```

**RAG 同时解决三个问题：**

1. **知识时效性**：文档更新 → 检索到新内容 → 答案自动更新
2. **私有知识访问**：公司内部文档 → 加入向量库 → 可检索
3. **幻觉抑制**：Prompt 明确约束"只根据检索片段回答" → 减少胡编

---

## 4. 在 Unit 12 中如何体现

Unit 12 手工实现了 RAG 六步管道，采用**三层架构**：

### 4.1 架构分层

| 层  | 文件                  | 职责                                       |
| --- | --------------------- | ------------------------------------------ |
| L1  | `unit12_shared.py`    | 纯逻辑层：所有函数 + 5 个数据类，100% 可测 |
| L2a | `retrieval_basics.py` | 离线检索轨演示（调用 L1）                  |
| L2b | `local_rag_qa.py`     | 问答整合轨演示（调用 L1）                  |

### 4.2 六步管道与类型契约

```
load_source_documents()     ← ① 读 data/source_docs/*.md → list[SourceDocument]
        ↓
chunk_all_documents()       ← ② 切块：size=200, overlap=40 → list[ChunkRecord]
        ↓                      每块携带 chunk_id, start_offset, end_offset, source_title
LocalEmbeddings.encode()    ← ③ 向量化：词频 Counter（非真实 Embedding）
        ↓
rank_chunks()               ← ④ 检索：余弦相似度 → list[RetrievalHit]（带 rank, score）
        ↓
build_context_block()       ← ⑤ 格式化 → ContextBlock（texts + source_citations）
        ↓
build_grounded_prompt()     ← ⑥ Prompt 组装：含 GROUNDED_CONSTRAINT_PHRASE="只根据"
        ↓
build_grounded_answer()     ← 答案 → GroundedAnswerResult（has_hits, fallback_reason）
build_offline_answer()      ← （向后兼容 dict 格式，教学用无需 API Key）
```

### 4.3 五个核心数据类

| 数据类                 | 关键字段                                                      | 创建时机   |
| ---------------------- | ------------------------------------------------------------- | ---------- |
| `SourceDocument`       | id, title, source, content, char_count                        | 读文件后   |
| `ChunkRecord`          | chunk_id, start_offset, end_offset, source_title, content     | 切块后     |
| `RetrievalHit`         | rank, score, chunk_id, source_id, source_title                | 检索排序后 |
| `ContextBlock`         | question, hits, formatted_text, source_citations              | 格式化后   |
| `GroundedAnswerResult` | question, answer, source_citations, has_hits, fallback_reason | 答案生成后 |

**Unit 12 的特殊设计：** Embedding 用词频余弦（`LocalEmbeddings`），而非真实神经网络向量。目的是让你不安装任何额外依赖就能看到完整 RAG 流程，理解管道结构后再引入真实 Embedding（Unit 13）。

---

## 5. 最小示例

### 5.1 纯标准库最小 RAG（无需任何外部包）

```python
import math, re
from collections import Counter

def tokenize(text):
    return re.findall(r'[\w\u4e00-\u9fff]+', text.lower())

def cosine_sim(a, b):
    dot = sum(a[t] * b[t] for t in a.keys() & b.keys())
    na, nb = math.sqrt(sum(v**2 for v in a.values())), math.sqrt(sum(v**2 for v in b.values()))
    return dot / (na * nb) if na and nb else 0.0

# 文档库（示例）
docs = [
    "RAG 先检索片段，再生成答案。",
    "LangGraph 解决多分支工作流问题。",
    "Python 是通用编程语言。",
]

# 切块（简化版，实际用 chunk_text）
chunks = [{"content": d, "chunk_id": i} for i, d in enumerate(docs)]

# 检索
def retrieve(query, chunks, top_k=2):
    qv = Counter(tokenize(query))
    return sorted([dict(c, score=round(cosine_sim(qv, Counter(tokenize(c["content"]))), 4))
                   for c in chunks], key=lambda x: x["score"], reverse=True)[:top_k]

query = "RAG 是什么"
hits  = retrieve(query, chunks)
ctx   = "\n".join(f"[片段{c['chunk_id']}] {c['content']}" for c in hits)
print(f"你只能根据以下片段回答：\n{ctx}\n问题：{query}")
```

### 5.2 生产版本（真实 Embedding + ChromaDB）

```python
from sentence_transformers import SentenceTransformer
import chromadb

# 真实 Embedding 模型
model = SentenceTransformer("BAAI/bge-small-zh-v1.5")

# 向量数据库
client     = chromadb.PersistentClient(path="./chroma_db")
collection = client.get_or_create_collection("my_docs")

# 添加文档
texts = ["RAG 先检索再生成。", "LangGraph 解决复杂工作流。"]
collection.add(
    ids=["doc0", "doc1"],
    documents=texts,
    embeddings=model.encode(texts).tolist(),
)

# 检索
query   = "RAG 是什么"
results = collection.query(
    query_embeddings=model.encode([query]).tolist(),
    n_results=2,
)
print(results["documents"])
```

---

## 6. 常见误区

### 误区1：RAG = "把文档全部贴进 Prompt"

```python
# ❌ 错误理解：把所有文档拼一起发给模型
prompt = "以下是所有文档：" + "\n".join(all_docs) + f"\n问题：{question}"
# 问题：超出上下文窗口、噪声太多、成本极高

# ✅ 正确做法：先检索，只放最相关的 Top-K 块
hits   = retrieve_chunks(question, all_chunks, top_k=3)
prompt = build_grounded_prompt(question, hits)
```

### 误区2：Embedding = 词频统计

词频统计（如 Unit 12 的 `LocalEmbeddings`）只是教学替代品。真实 Embedding 是神经网络输出的语义向量：

```python
# LocalEmbeddings（教学用）："苹果" → Counter({"苹":1, "果":1})
# 真实 Embedding：           "苹果" → [0.21, -0.83, 0.05, ...]  （768维）

# 区别：真实 Embedding 能理解
#   "汽车" ≈ "车辆"  → 相似度 ~0.92
#   "苹果" ≈ "水果"  → 相似度 ~0.85
# LocalEmbeddings 认为它们完全不同（没有共同字）
```

### 误区3：RAG 只要检索准就能答对

检索准确和答案准确是两个独立问题：

```
检索问题（Retrieval）：返回的 Top-K chunk 是否包含答案
生成问题（Generation）：模型是否正确"读懂"了 chunk 并组织成答案
```

遇到 RAG 答案不对，**必须先分清是哪层的问题**，再对症下药。

### 误区4：Grounded Prompt 不加"只根据片段回答"约束

```python
# ❌ 没有约束——模型会混用自己的训练记忆和检索片段
prompt = f"问题：{question}\n参考：{context}"

# ✅ 有约束——强制模型只用检索片段
prompt = f"你必须只根据以下检索片段回答，不得添加片段之外的内容。\n问题：{question}\n片段：{context}"
```

没有约束时，你分不清答案来自私有文档还是模型的幻觉。

---

## 7. 新手最容易踩的坑

### 坑1：chunk_size 设得太小，关键信息被拆散

```python
# 文档：LangGraph 解决的是"流程不是一条直线"这个问题，它支持工具调用循环。
# chunk_size=10 → 切成：
#   [0] "LangGraph"
#   [1] "解决的是"流程不是"
#   [2] "一条直线"这个"

# 检索"LangGraph 工具调用"时每块单独看都拿不到完整答案
# 解法：chunk_size 至少 100~200，overlap 至少 chunk_size 的 10%
```

### 坑2：文档源没有按语言/领域过滤，噪声太大

把完全不相关的文档都放进同一个知识库，检索时会出现低分但非零分的"污染"结果混入 Top-K。

```python
# 解法：按 metadata 过滤（Unit 13 会讲）
results = collection.query(
    query_embeddings=...,
    where={"category": "产品手册"},   # 只在产品手册里检索
    n_results=3,
)
```

### 坑3：不验证检索质量，直接投入使用

检索出错是 RAG 失效最常见的原因。上线前必须评估检索质量：

```python
# 最简验证：对一批已知答案的问题，检查 Top-1 chunk 是否包含正确信息
for q, expected_source in test_cases:
    hits = retrieve_chunks(q, chunks)
    assert hits[0]["source"] == expected_source, f"检索错了: {q}"
```

### 坑4：chunk 里没有 metadata，答案无法溯源

生产 RAG 里，每个 chunk 必须挂上足够的 metadata，方便溯源和过滤：

```python
# ✅ 建议 chunk metadata
{
    "source":     "product-manual-v2.pdf",
    "page":       12,
    "section":    "退款政策",
    "updated_at": "2025-03-01",
    "doc_hash":   "sha256:abc123...",   # 文档变更检测用
}
```

---

## 8. Windows 学习时怎么操作

```powershell
# Unit 12（无需额外安装，LocalEmbeddings 纯标准库）
cd C:\path\to\agent-foundry
.\.venv-course\Scripts\Activate.ps1
python projects\phase2-agent-core\unit12-rag\retrieval_basics.py
python projects\phase2-agent-core\unit12-rag\local_rag_qa.py

# Unit 13+（需要真实 Embedding + 向量库）
pip install sentence-transformers chromadb
# 模型首次下载会从 Hugging Face 下载（~100MB~500MB）
# 国内可能需要配置代理或使用镜像：
# pip install -i https://mirrors.aliyun.com/pypi/simple/ sentence-transformers
```

**Windows 特别注意：**

- ChromaDB 在 Windows 上存储路径用 `Path` 对象而非手写字符串，避免路径分隔符问题
- 首次下载 Embedding 模型时，建议用 `SENTENCE_TRANSFORMERS_HOME` 环境变量指定缓存目录，避免占满 C 盘

---

## 9. Linux 生产环境下要注意什么

```bash
# 生产推荐：DashScope 或 OpenAI Embedding + ChromaDB 持久化
pip install langchain-community chromadb dashscope openai

# Qwen Embedding（DashScope, 无需下载本地模型）
from langchain_community.embeddings import DashScopeEmbeddings
embeddings = DashScopeEmbeddings(model="text-embedding-v3")

# OpenAI Embedding
from langchain_openai import OpenAIEmbeddings
embeddings = OpenAIEmbeddings(model="text-embedding-3-small")
```

**生产环境注意事项：**

| 问题                 | 解法                                                                           |
| -------------------- | ------------------------------------------------------------------------------ |
| Embedding 调用有延迟 | 批量 encode（`model.encode(texts, batch_size=32)`），而非逐条调用              |
| 文档更新后索引过期   | `content_digest()`（Unit 12 的 `data_utils.py` 里已有）哈希对比，变了才 upsert |
| 多用户数据隔离       | 每个用户或 tenant 使用独立的 ChromaDB collection 或 namespace                  |
| 检索结果质量监控     | 记录每次检索的 query、top-k scores、最终答案，接入 LangSmith 追踪              |

---

## 10. 与其他相关概念的关系

```
Phase 1 手写 if/elif 多意图路由（Unit 5）
        │
        │ "分支决策 → 图结构"
        ▼
LangGraph（Unit 11）——多节点状态图
        │
        │ "某个节点 = RAG 检索节点"
        ▼
RAG（Unit 12）——检索 + 生成管道
        │
        │ "向量化存储 + 真实 Embedding"
        ▼
向量数据库（Unit 13）——ChromaDB 持久化 RAG
        │
        │ "把 RAG 嵌入 LangGraph 的节点"
        ▼
RAG Agent（Unit 14）= LangGraph 图 + RAG 检索节点
```

**关键关系：**

- RAG 的 `retrieve_chunks()` 在生产中会换成 `vectorstore.similarity_search()`（Unit 13）
- RAG 作为 LangGraph 的一个 Node 时，Router 可以决定"这个问题需要检索"vs"直接回答"
- LangChain 的 `RetrievalQA` 封装做的事和 Unit 12 手工实现完全一样，只是封装了起来

---

## 11. 学完后应该记住什么

### 三个核心心智模型

**1. RAG = 开卷考试，检索是"翻书"这个动作**

```
模型不知道 → 先去文档库找 → 把找到的内容贴进 Prompt → 模型有据可查地回答
不是让模型记住更多，而是让模型在回答时能"翻书"
```

**2. Chunking 的核心取舍：信息完整 vs 检索精准**

```
chunk 越大 → 每块信息越完整，但噪声越多，检索相关性越低
chunk 越小 → 检索越精准，但单块信息不完整
overlap 的作用 → 保护跨块边界的句子不被拆断
```

**3. RAG 排查思路：先检索后生成，分两层**

```
答案不对
  ├── Top-1 chunk 包含答案 → 生成（LLM / Prompt）问题
  └── Top-1 chunk 不包含答案 → 检索问题
      ├── Embedding 没有语义理解（换真实模型）
      ├── chunk_size 太小把关键信息拆散了
      └── 文档根本没有这个答案（补充文档）
```

### 高频问题速查

| 问题                   | 原因                                         | 解决                               |
| ---------------------- | -------------------------------------------- | ---------------------------------- |
| 所有 score 都是 0      | LocalEmbeddings 词频匹配，query 词不在文档里 | 换真实 Embedding                   |
| Top-K 结果不够准       | Embedding 质量差 或 chunk_size 不合理        | 优化参数 + 换 Embedding            |
| 答案包含文档以外的内容 | Grounded Prompt 没有约束                     | 加"你必须只根据检索片段回答"       |
| 检索速度慢             | 全量扫描（线性检索）                         | 用向量数据库的 ANN 索引（Unit 13） |
| 文档更新后答案未变     | 没有重建索引                                 | 增量 upsert + 哈希变更检测         |

---

> **关联单元**：[Phase 2 / Unit 12 — 最小 RAG 教程](../phase2/unit12-rag.md)
> **下游**: [Unit 13 — 向量数据库](../phase2/unit13-vectordb.md) | [Unit 14 — RAG Agent](../phase2/unit14-rag-agent.md)
