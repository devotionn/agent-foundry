# Unit 12 — 最小 RAG 管道：让模型先查资料再回答

> **一句大白话**：RAG = 在回答之前先从文档里检索相关片段，再把片段拼进 Prompt，让模型有据可查地作答。
> **本节完全离线**：embedding 用本地词频算法，答案用离线模板生成，**不消耗任何 API Token**。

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

---

## 1. 这节课要做什么

你之前学的 LangChain 链路和 LangGraph 图，都默认"模型自己知道怎么回答问题"。但现实往往是——**模型根本不知道你想让它回答的那些问题的答案**。

举三个典型场景：

- "我们公司的退款政策是什么" → 模型没训练过你公司的内部文档
- "这份 API 文档里，`upload_file()` 参数是什么" → 模型训练截止后的更新它根本不知道
- "RAG 的标准流程是什么" → 本节课的教学语料里有，但你不能假设模型记得

解决方案不是让模型"学更多东西"，而是：**每次回答前先去文档里拿资料，把资料贴进问题里一起给模型。**

这就是 **RAG（Retrieval Augmented Generation，检索增强生成）**。

### 这节课你会亲手实现的六步管道

| 步骤           | 做什么                          | 对应代码                             |
| -------------- | ------------------------------- | ------------------------------------ |
| ① 读文档       | 把 .md 文件读进来               | `read_source_documents()`            |
| ② 切块         | 把长文档切成重叠的小片段        | `chunk_text()` / `chunk_documents()` |
| ③ 向量化       | 把文字转成可以计算相似度的数字  | `LocalEmbeddings.encode()`           |
| ④ 检索         | 找出和问题最相关的 TopK 块      | `retrieve_chunks()`                  |
| ⑤ 格式化上下文 | 把找到的块整理成参考资料        | `format_context()`                   |
| ⑥ 组装 Prompt  | 把"问题 + 参考资料"打包交给模型 | `build_grounded_prompt()`            |

### 这节课不做的事（留到后面做）

- ❌ 向量数据库持久化（Unit 13）
- ❌ 真实神经网络 Embedding（Unit 13+）
- ❌ 真正调用 LLM 接口（本节用离线答案演示，不消耗 Token）

---

## 2. 先建立整体认知

### 开卷考试 vs 闭卷考试

> **类比：闭卷考 = 只靠记忆；开卷考 = 能翻书。**

大语言模型默认是"闭卷考"——只能用训练时背进去的知识回答。RAG 把它变成"开卷考"：考试前先翻书，找到相关段落，再写答案。

"翻书"这个动作就是 **检索（Retrieval）**。"根据翻到的内容写答案"就是 **增强生成（Augmented Generation）**。

### 为什么不直接把全部文档塞进 Prompt？

新手最常问这个问题。三个原因：

1. **上下文窗口有限**：大多数模型 4K~128K token，企业文档库可能有几百万 token
2. **噪声越多，答案越差**：塞进太多不相关内容，模型反而容易"被带偏"
3. **成本问题**：Token 越多，API 费用越高

RAG 的精髓是：**精准地只给模型它需要的那几段话，不多不少。**

### RAG 六步管道全景

```
data/source_docs/           ← 三个 .md 教学语料文件
        │
        ▼ read_source_documents()
 [{id, source, content}]    ← 3 篇文档的 list
        │
        ▼ chunk_documents()
 [{source, doc_id, chunk_id, content}]   ← 6 个切块的 list
        │                                   （每块约 140 字，相邻块有 30 字重叠）
        ▼ retrieve_chunks()  ◄── query（用户的问题）
        │  LocalEmbeddings 计算每块和问题的余弦相似度
 [{...source, chunk_id, score}]          ← 按相似度排名的 Top3 块
        │
        ▼ format_context()
 "[来源:file.md#0] 块内容..."            ← 格式化的参考片段文本
        │
        ▼ build_grounded_prompt()
 "你必须只根据检索片段回答。\n问题：xxx\n参考片段：xxx"   ← 最终 Prompt
        │
        ▼ LLM（本节用 build_offline_answer() 代替）
 "根据 file.md#0，相关信息是..."          ← 最终答案（本节离线模板）
```

---

## 3. 数据是怎么流动的

本节管道有 **6 个数据层**，每层都有明确的类型：

```
data/source_docs/*.md
        │
        ▼ load_source_documents()
 list[SourceDocument]       ← 3 篇文档；字段：id, title, source, content, char_count
        │
        ▼ chunk_all_documents(chunk_size=200, overlap=40)
 list[ChunkRecord]          ← ~12 个块；字段：chunk_id, source_id, source_title,
        │                      start_offset, end_offset, char_count, content
        ▼ rank_chunks(query, top_k=3)   ◄── query（用户的问题）
 list[RetrievalHit]         ← Top-3 命中；字段：rank, chunk_id, source_id, score, content
        │
        ▼ build_context_block(question, hits)
 ContextBlock               ← 字段：question, hits, formatted_text, source_citations
        │
        ▼ build_grounded_prompt(question, hits)
 str                        ← 含"只根据"约束短语的 prompt 字符串
        │
        ▼ build_grounded_answer(question, hits)   （本节离线版）
 GroundedAnswerResult       ← 字段：question, answer, source_citations, has_hits, fallback_reason
```

### 3.1 SourceDocument — 源文档

`load_source_documents()` 扫描 `data/source_docs/` 目录，返回：

```python
@dataclass
class SourceDocument:
    id: str          # 文件 stem，如 "rag-basics"
    title: str       # 从文档第一行 "# 标题" 提取
    source: str      # 文件名，如 "rag-basics.md"
    content: str     # 完整文本
    char_count: int  # len(content)
```

### 3.2 ChunkRecord — 带完整元数据的块

`build_chunk_records()` / `chunk_all_documents()` 切块后，每块携带偏移量：

```python
@dataclass
class ChunkRecord:
    chunk_id: str        # "source_id#序号"，如 "rag-basics#0"
    source_id: str       # 来源文档 id
    source_file: str     # 来源文件名
    source_title: str    # 来源文档标题
    start_offset: int    # 块在原文中的起始位置
    end_offset: int      # 块在原文中的结束位置
    char_count: int      # end_offset - start_offset
    content: str         # 块的文本内容
```

**为什么要记录 start_offset / end_offset？**  
方便调试：如果检索到的块内容有问题，可以直接定位到原文哪一段，快速判断是切块粒度还是文档内容的问题。

### 3.3 RetrievalHit — 检索结果

`rank_chunks()` 对所有 ChunkRecord 和 query 计算余弦相似度后，返回：

```python
@dataclass
class RetrievalHit:
    rank: int         # 排名（从 1 开始）
    chunk_id: str     # "source_id#序号"
    source_id: str    # 来源文档 id
    source_file: str  # 来源文件名
    source_title: str # 来源文档标题
    score: float      # 相似度分数（0.0~1.0）
    content: str      # 块的文本内容
```

### 3.4 GroundedAnswerResult — 最终答案载体

```python
@dataclass
class GroundedAnswerResult:
    question: str
    answer: str
    source_citations: list[str]   # 如 ["rag-basics#0", "rag-basics#2"]
    has_hits: bool                # False 时表示进入 fallback 路径
    fallback_reason: str          # "no_hits" / "low_score" / ""
```

`has_hits=False` 时，`answer` 是 fallback 说明文字，`source_citations` 为空列表。  
这个结构让调用者无需解析字符串就能知道答案是否有检索支撑。

---

## 4. Windows 环境准备

**本节完全离线，不需要 API Key，不需要额外安装包。**

`LocalEmbeddings` 只用 Python 标准库（`math`、`re`、`collections`）。`requirements.txt` 已覆盖所有依赖。

```powershell
# 确认 venv 已激活
.\.venv-course\Scripts\Activate.ps1

# 确认课程验证版本为 Python 3.11 或 3.12
python --version

# 不需要额外安装任何包
# 如果想后续测试真实 embedding，可以提前安装（非本节必须）：
# pip install sentence-transformers
```

### ⚠️ 本节 Embedding 的真实情况与生产升级路径

`LocalEmbeddings` **不是**真实的神经网络向量化，它只用词频+余弦相似度近似"检索"效果：

| 维度             | `LocalEmbeddings`（本节） | 真实 Embedding（生产）                   |
| ---------------- | ------------------------- | ---------------------------------------- |
| 算法             | 词频统计 + 余弦相似度     | 神经网络，输出 768/1536 维浮点向量       |
| "苹果" vs "水果" | 没共同词 → score=0        | 语义相近 → score≈0.82                    |
| "适合" vs "适用" | 没共同字 → score=0        | 同义 → score≈0.95                        |
| 跨语言检索       | 完全不支持                | 多语言模型支持                           |
| 安装成本         | 零（纯标准库）            | `sentence-transformers`（>1 GB）或调 API |
| 适用场景         | 教学演示                  | 任何生产环境                             |

**对学习的意义：** 这节课用 `LocalEmbeddings` 是刻意的——让你先把 RAG 六步管道的框架彻底跑通，不被"安装 1 GB 模型"或"配置 API Key"阻断学习进度。六步管道的代码结构在生产环境**完全一样**，只是那一行换掉。

**生产升级只改一行代码：**

```python
# ── 方案 A：本地模型（免 API，首次下载 ~400 MB）────────────────
from sentence_transformers import SentenceTransformer
import numpy as np

class RealEmbeddings:
    """替换 LocalEmbeddings，接口完全相同，encode() 返回 numpy 向量。"""
    def __init__(self, model_name: str = "BAAI/bge-small-zh-v1.5"):
        self.model = SentenceTransformer(model_name)

    def encode(self, text: str) -> np.ndarray:
        return self.model.encode([text])[0]

    def similarity(self, left: str, right: str) -> float:
        a, b = self.encode(left), self.encode(right)
        return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9))

# 六步管道代码保持不变，只把传入的 embedding_model 换掉：
# hits = retrieve_chunks(query, chunks, embedding_model=RealEmbeddings())

# ── 方案 B：云端 Embedding API（推荐中文，无需本地 GPU）──────────
from langchain_community.embeddings import DashScopeEmbeddings  # pip install langchain-community

embedder = DashScopeEmbeddings(model="text-embedding-v3")       # DASHSCOPE_API_KEY 需在 .env
# 或者用 OpenAI:
# from langchain_openai import OpenAIEmbeddings
# embedder = OpenAIEmbeddings(model="text-embedding-3-small")
```

**安装方式（方案 A）：**

```powershell
# Windows venv 里运行
pip install sentence-transformers
# 首次使用时自动下载模型，约 400 MB，之后缓存在本地
```

**Unit 13 会完整演示** 如何把 `RealEmbeddings` 接入 ChromaDB 持久化向量库——届时 RAG 才真正具备生产可用性。如果你想提前尝试，可以直接把本节的 `retrieve_chunks(..., embedding_model=LocalEmbeddings())` 改成 `retrieve_chunks(..., embedding_model=RealEmbeddings())` 并安装 `sentence-transformers`。

> 更多 embedding 选型对比见 [docs/knowledge/vectordb.md](../knowledge/vectordb.md)。

---

## 5. Linux 生产环境下的对应认知

| 维度           | 本节（学习版）                   | 生产推荐                                                                             |
| -------------- | -------------------------------- | ------------------------------------------------------------------------------------ |
| Embedding 算法 | 词频余弦（LocalEmbeddings）      | `sentence-transformers` / OpenAI `text-embedding-3-small` / Qwen `text-embedding-v3` |
| 向量存储       | Python list（内存，重启丢失）    | ChromaDB / Faiss / Weaviate / Qdrant                                                 |
| 文档来源       | 手写 .md 文件                    | PDF loader / 网页爬虫 / 数据库连接器                                                 |
| 答案生成       | `build_offline_answer()`（模板） | `llm.invoke(grounded_prompt)`                                                        |
| 索引维护       | 每次运行重新切块                 | 增量更新，有内容哈希检测变化                                                         |
| API Key        | 不需要                           | `OPENAI_API_KEY` / `DASHSCOPE_API_KEY`                                               |

**生产最小依赖：**

```bash
pip install sentence-transformers chromadb langchain-community
```

---

## 6. 项目文件说明

本节采用**三层架构**：公共逻辑层 → 两条教学轨道 → 数据文件。

```
unit12-rag/
├── unit12_shared.py         ← 纯逻辑层（数据类 + 所有可测函数，无 print）
├── retrieval_basics.py      ← 离线检索轨：读文档→切块→检索，三段演示
├── local_rag_qa.py          ← 问答整合轨：上下文→Prompt→答案，三段演示
├── data/
│   ├── source_docs/
│   │   ├── langchain-lcel.md       ← 教学语料：LCEL 核心概念（~620 字）
│   │   ├── langgraph-workflow.md   ← 教学语料：LangGraph 核心概念（~670 字）
│   │   └── rag-basics.md           ← 教学语料：RAG 基础流程（~730 字）
│   ├── questions.json              ← 6 个问答案例（含 case_id / expected_source_ids）
│   ├── retrieval_cases.json        ← 5 个检索案例（含 expected_top_source）
│   └── chunk_cases.json            ← 5 个分块案例（含 expected_chunk_count）
│
projects/phase2-agent-core/shared/
├── local_embeddings.py      ← LocalEmbeddings（词频余弦相似度引擎）
└── data_utils.py            ← read_source_documents() / load_json()
```

**三层职责一览：**

| 层  | 文件                    | 职责                               | 有无 print？ |
| --- | ----------------------- | ---------------------------------- | ------------ |
| L1  | `unit12_shared.py`      | 所有纯函数 + 5 个数据类，100% 可测 | ❌ 无        |
| L2a | `retrieval_basics.py`   | 检索轨演示：Demo 1~3，调用 L1      | ✅ 有        |
| L2b | `local_rag_qa.py`       | 问答轨演示：Demo 1~3，调用 L1      | ✅ 有        |
| L3  | `data_utils.py`（公共） | 文件扫描 / JSON 加载，无业务逻辑   | ❌ 无        |

**为什么 shared/ 在 unit12-rag/ 外面？**

`local_embeddings.py` 和 `data_utils.py` 是整个 phase2 的公共工具，Unit 13、14 都会复用。设计成公共模块避免多份代码分别维护。`retrieval_basics.py` 开头的 `sys.path.insert` 就是为了让 Python 能找到这个 shared 目录。

---

## 7. 先跑一个最小结果出来

先运行，看结果，带着问题再读代码——比先看代码再跑更容易理解。

### 预期输出 — `retrieval_basics.py`

```
====================================================
Unit 12 / 检索基础演示
====================================================
文档数：3  切块数：6

【分块演示】langchain-lcel.md → 2 块
  chunk[0]: '# LangChain LCEL\n\nLCEL 的核心不是"会写 `|` 符号"，而是把 Phase 1 里分散的三段逻辑'
  chunk[1]: 'EL 比手写 `call_llm() -> parse() -> branch()` 更清晰。'

【检索演示（TopK=3）】

  Q: 为什么 LCEL 比手写 prompt + parse 更适合固定链路
  #1 [0.4804] langchain-lcel.md#0: '# LangChain LCEL\n\nLCEL 的核心不是"会写 `|` 符号"，而是把 Phase '
  #2 [0.3333] langchain-lcel.md#1: 'EL 比手写 `call_llm() -> parse() -> branch()` 更清晰。'
  #3 [0.0833] rag-basics.md#0: '# RAG Basics\n\nRAG 的目标不是让模型"知道更多"...'

  Q: LangGraph 适合解决什么类型的问题
  #1 [0.3430] langgraph-workflow.md#0: '# LangGraph Workflow\n\nLangGraph 解决的是"流程不是一条直线"...'
  #2 [0.0000] langchain-lcel.md#0: ...
  #3 [0.0000] langchain-lcel.md#1: ...

  Q: RAG 的标准流程是什么
  #1 [0.2887] rag-basics.md#0: '# RAG Basics\n\nRAG 的目标不是让模型"知道更多"...'
  #2 [0.0000] langchain-lcel.md#0: ...
  #3 [0.0000] langchain-lcel.md#1: ...
```

**观察要点：**

- 问题1（LCEL）→ Top-1 正确命中 `langchain-lcel.md`，score=0.4804
- 问题2（LangGraph）→ Top-1 正确命中 `langgraph-workflow.md`，Top-2/3 score=0
- 问题3（RAG）→ Top-1 正确命中 `rag-basics.md`，Top-2/3 score=0

得分为 0 是正常的：`LocalEmbeddings` 用词频余弦，query 里的词不在 chunk 里就得 0 分。这正是它"只是教学工具"的体现。

### 预期输出 — `local_rag_qa.py`（节选）

```
====================================================
Unit 12 / 最小 RAG 问答
====================================================
文档数：3  切块数：6

────────────────────────────────────────────────────
【问题】为什么 LCEL 比手写 prompt + parse 更适合固定链路

【Grounded Prompt（喂给模型的内容）】
你必须只根据检索片段回答。
问题：为什么 LCEL 比手写 prompt + parse 更适合固定链路
参考片段：
[来源:langchain-lcel.md#0] # LangChain LCEL
LCEL 的核心不是"会写 `|` 符号"，而是把 Phase 1 里分散的三段逻辑统一起来：...
[来源:langchain-lcel.md#1] EL 比手写 `call_llm() -> parse() -> branch()` 更清晰。
[来源:rag-basics.md#0] # RAG Basics ...

【离线答案（不调用 LLM）】
根据 langchain-lcel.md#0、langchain-lcel.md#1、rag-basics.md#0，
与"为什么 LCEL 比手写 prompt + parse 更适合固定链路"最相关的信息是：...
```

---

## 8. 安装与运行

```powershell
# 进入项目根目录（必须从这里运行，否则 shared/ 找不到）
cd C:\path\to\agent-foundry

# 激活虚拟环境
.\.venv-course\Scripts\Activate.ps1

# 步骤①②③④：读文档、切块、检索演示
python projects\phase2-agent-core\unit12-rag\retrieval_basics.py

# 步骤⑤⑥：Grounded Prompt + 离线答案演示
python projects\phase2-agent-core\unit12-rag\local_rag_qa.py
```

**Linux 对应写法：**

```bash
cd ~/my-first-agent
source .venv-course/bin/activate
python projects/phase2-agent-core/unit12-rag/retrieval_basics.py
python projects/phase2-agent-core/unit12-rag/local_rag_qa.py
```

> **必须从项目根目录运行！** 如果 `cd` 进了 `unit12-rag/` 再跑，Python 找不到 `shared/` 包，会报 `ModuleNotFoundError: No module named 'shared'`。

---

## 9. 核心代码讲解

### 9.0 `unit12_shared.py` — 纯逻辑层（重要：先读这里）

本节所有有"测试价值"的函数都集中在 `unit12_shared.py`，它：

- **没有任何 `print()`**，只有纯函数 + 5 个数据类
- 两个演示脚本都 `import` 它，让逻辑和演示完全分离
- 48 个离线测试直接测它，不依赖 API Key

```
unit12_shared.py 内部分区：
  §1 常量    VALID_SOURCE_IDS, GROUNDED_CONSTRAINT_PHRASE, DEFAULT_CHUNK_SIZE=200
  §2 数据类  SourceDocument / ChunkRecord / RetrievalHit / ContextBlock / GroundedAnswerResult
  §3 加载    load_source_documents() / load_question_cases() / load_retrieval_cases() / load_chunk_cases()
  §4 切块    chunk_text() / build_chunk_records() / chunk_all_documents()
  §5 检索    rank_chunks() → list[RetrievalHit]
  §6 上下文  format_context_block() / build_context_block() → ContextBlock
  §7 答案    build_grounded_prompt() / build_fallback_answer() / build_grounded_answer() → GroundedAnswerResult
  §8 调试    build_citation_preview() / build_retrieval_debug_snapshot() / render_retrieval_debug_snapshot()
  §9 统计    session_stats()
```

### 9.1 `chunk_text()` — 滑动窗口切块

```python
def chunk_text(text: str, chunk_size: int = 200, chunk_overlap: int = 40) -> list[str]:
    if not text:
        return []
    if chunk_size <= 0:
        raise ValueError("chunk_size 必须大于 0")
    if not (0 <= chunk_overlap < chunk_size):
        raise ValueError("chunk_overlap 必须满足 0 <= overlap < chunk_size")
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(len(text), start + chunk_size)
        chunks.append(text[start:end])
        if end == len(text):
            break
        start = end - chunk_overlap
    return chunks
```

**这段代码做什么：** 把任意长度的文本切成小块，相邻块之间有 `chunk_overlap` 字符的重叠区。

**为什么要重叠（overlap）？**

想象文章里有一句话：**"LangGraph 适合处理需要工具调用的场景"**，偏偏这句话跨在两个 chunk 的边界上：

```
chunk[0] 末尾：...需要根据状态走不同分支\n- 你需要在工具
chunk[1] 开头：调用后回到模型继续推理...
```

"工具调用"这个关键词被拆到了两个 chunk。如果用户问"LangGraph 怎么处理工具调用"，两个 chunk 各自都拿不到完整信息。

有了 overlap，`chunk[1]` 的开头会包含 `chunk[0]` 末尾的 40 字，保证跨句子的关键信息不丢。

**如果设 `chunk_overlap=0` 会怎样：** 独立切块，跨块的句子信息丢失，检索质量下降。

### 9.2 `build_chunk_records()` / `chunk_all_documents()` — 切块并附完整元数据

```python
def build_chunk_records(doc: SourceDocument, chunk_size=200, chunk_overlap=40) -> list[ChunkRecord]:
    pieces = chunk_text(doc.content, chunk_size, chunk_overlap)
    records = []
    offset = 0
    for i, piece in enumerate(pieces):
        # 在原文中定位起始位置（从上一块之后查找）
        start = doc.content.index(piece, offset)
        end   = start + len(piece)
        records.append(ChunkRecord(
            chunk_id=f"{doc.id}#{i}",
            source_id=doc.id, source_file=doc.source, source_title=doc.title,
            start_offset=start, end_offset=end, char_count=len(piece), content=piece,
        ))
        offset = end - chunk_overlap  # 下一块搜索起点，保证能找到重叠区
    return records
```

**与旧版 `chunk_documents()` 的区别：**

| 维度       | 旧版 `chunk_documents()`     | 新版 `build_chunk_records()`                 |
| ---------- | ---------------------------- | -------------------------------------------- |
| 返回类型   | `list[dict]`                 | `list[ChunkRecord]`（带类型约束）            |
| 块 ID 格式 | `chunk_id: int` = 0, 1, 2... | `chunk_id: str` = `"rag-basics#0"`           |
| 偏移量     | 无                           | `start_offset` / `end_offset` / `char_count` |
| 来源标题   | 无                           | `source_title`（从 `# 标题` 提取）           |

旧版 `chunk_documents()` 保留作为向后兼容包装，已有测试无需修改。

### 9.3 `LocalEmbeddings` — 离线词频相似度引擎（不是真 Embedding！）

```python
class LocalEmbeddings:
    def encode(self, text: str) -> Counter[str]:
        return Counter(tokenize(text))   # "苹果很好吃" → Counter({"苹":1,"果":1,...})

    def similarity(self, left: str, right: str) -> float:
        return cosine_similarity(self.encode(left), self.encode(right))
```

**⚠️ 这是本节最容易产生误解的地方。**

真实神经网络 Embedding：

```
"苹果" → [0.21, -0.83, 0.05, ...]   768 维语义向量，"苹果"和"水果"很近
```

`LocalEmbeddings.encode()` 的结果：

```
"苹果很好吃" → Counter({"苹":1, "果":1, "很":1, "好":1, "吃":1})   词频字典
```

它把文字变成"词法频次字典"而不是"语义向量"：英文按单词切分，中文按相邻双字片段切分，再用余弦公式计算词面重叠。这个切分仍不理解词义。

**两者的相同点：** 都是 `encode(text)` → 数值 → `similarity()` → 分数 → 排名，框架完全一样。

**两者的不同点：** `LocalEmbeddings` 不理解语义。"工作流"和"流程"不视为相似，"适合"和"适用"不视为相似。这就是为什么问题2和问题3的 Top-2/3 分数是 0.0000——query 里的词在那些 chunk 里根本没出现过。

**为什么这节课用 LocalEmbeddings：**

- 不需要安装 `sentence-transformers`（整个库 > 1GB）
- 不需要 API Key
- 能完整演示 RAG 六步管道的流程
- 切换成真实 Embedding 只需换掉 `LocalEmbeddings` 这一个类

### 9.4 `cosine_similarity()` — 余弦相似度计算

```python
def cosine_similarity(left: Counter[str], right: Counter[str]) -> float:
    if not left or not right:
        return 0.0
    dot = sum(left[token] * right[token] for token in left.keys() & right.keys())
    left_norm  = math.sqrt(sum(v * v for v in left.values()))
    right_norm = math.sqrt(sum(v * v for v in right.values()))
    if left_norm == 0.0 or right_norm == 0.0:
        return 0.0
    return dot / (left_norm * right_norm)
```

**一句大白话：** 两段文字各自变成"词频向量"后，算它们方向有多接近。

- **score = 1.0**：两个非零词频向量方向相同；它们可能是相同比例的词频分布，并不要求原文完全相同
- **score 接近 0.5**：在当前向量化方式下有一定重合；不能脱离模型、语料和任务把 `0.5` 固定解释成“高度相关”
- **score = 0.0**：在本节使用的非负词频特征中没有重合；这不等于两段文字在语义上完全无关

本节问题2、3的 Top-2/3 之所以得 0.0，是因为 query 和那些 chunk 在这个简化特征空间里没有共同词（字）。这正好说明：分数的含义由表示方法决定，不能把词面相似度当成语义真值。

### 9.5 `retrieve_chunks()` — 检索 TopK 最相关块

```python
def retrieve_chunks(query, chunks, *, top_k=3, embedding_model=None):
    model = embedding_model or LocalEmbeddings()
    text_ready = [
        {"source": str(chunk["source"]), "doc_id": str(chunk["doc_id"]),
         "chunk_id": int(chunk["chunk_id"]), "content": str(chunk["content"])}
        for chunk in chunks
    ]
    return rank_texts(query, text_ready, top_k=top_k, embedding_model=model)
```

**这段代码做什么：** 对所有 chunk 计算与 query 的相似度，排序，返回 Top-K。

**`top_k=3` 意味着什么：** 不管有多少 chunk，最终只把前3块塞进 Prompt。这是精准度控制的关键旋钮——K 太大，噪声多；K 太小，可能漏掉答案。

### 9.6 `format_context_block()` / `build_context_block()` — 格式化参考片段

```python
def format_context_block(hits: list[RetrievalHit]) -> str:
    lines = []
    for hit in hits:
        lines.append(f"[来源: {hit.source_file} | {hit.source_title}]")
        lines.append(hit.content.strip())
    return "\n".join(lines)
```

**运行结果示例：**

```
[来源: rag-basics.md | RAG 基础]
RAG（检索增强生成）的目标不是让模型记住更多知识，而是让它在回答前先...
[来源: rag-basics.md | RAG 基础]
从检索片段到最终可信答案，分四步...
```

**为什么包含 `source_title` 而不只是文件名？**

标题是人类可读的说明；文件名是机器可识别的 ID。两者一起输出，既方便模型引用（"根据 RAG 基础"），也方便调试时定位来源。

`build_context_block()` 在此基础上封装成一个 `ContextBlock` 数据类，额外记录 `source_citations` 列表，让调用者无需解析字符串即可获取引用的来源 ID。

### 9.7 `build_grounded_prompt()` 与 `build_grounded_answer()` — Prompt 与答案生成

```python
# 约束 Prompt（喂给 LLM）
GROUNDED_CONSTRAINT_PHRASE = "只根据"

def build_grounded_prompt(question: str, hits: list[RetrievalHit]) -> str:
    ctx = format_context_block(hits)
    return (
        f"你{GROUNDED_CONSTRAINT_PHRASE}以下检索片段回答问题。\n"
        f"【参考片段】\n{ctx}\n"
        f"【问题】{question}"
    )

# 答案生成（本节离线版；生产版换成 llm.invoke(build_grounded_prompt(...))）
def build_grounded_answer(question, hits, min_score=0.01) -> GroundedAnswerResult:
    passing = [h for h in hits if h.score >= min_score]
    if not passing:
        return GroundedAnswerResult(
            question=question, answer=build_fallback_answer(question, "no_hits"),
            source_citations=[], has_hits=False, fallback_reason="no_hits"
        )
    # has_hits 路径
    citations = [h.chunk_id for h in passing]
    answer    = f"[来自检索] 相关内容见 {', '.join(citations[:3])}"
    return GroundedAnswerResult(question=question, answer=answer,
                                source_citations=citations, has_hits=True)
```

**两个答案路径：**

| 路径          | 条件                           | has_hits | fallback_reason             |
| ------------- | ------------------------------ | -------- | --------------------------- |
| 正常检索路径  | 有命中且 top score ≥ min_score | True     | `""` （空）                 |
| fallback 路径 | 无命中 或 分数过低             | False    | `"no_hits"` / `"low_score"` |

这种结构让调用者一次 `if result.has_hits` 判断就能分流，无需正则解析答案字符串。

### 9.8 `build_offline_answer()` — 向后兼容离线答案（dict 格式）

```python
def build_offline_answer(question, chunks):
    """向后兼容版：接受 list[dict] 格式的 chunks（旧 API）。"""
    if not chunks:
        return "参考片段为空，当前不能给出可靠回答。"
    sources = "、".join(f"{item['source']}#{item['chunk_id']}" for item in chunks)
    summary = "；".join(str(item["content"]).strip()[:50] for item in chunks[:2])
    return f"根据 {sources}，与\u300c{question}\u300d最相关的信息是：{summary}"
```

**这个函数为什么存在？**

这节课的目标是学 RAG 管道，不是学 LLM 调用（Phase 1 已经学过了）。如果这里真的调用 LLM，每次运行都消耗 Token，还要配置 API Key。

`build_offline_answer()` 用模板生成"类似模型输出格式"的文字，让你能在不调用 API 的情况下看到完整的 RAG 输出效果。

**生产环境会怎么做：**

```python
# 把这行
build_offline_answer(question, hits)
# 换成这行
llm.invoke(build_grounded_prompt(question, hits))
```

---

## 10. 关键数据 / 配置 / 输入输出讲解

### 10.1 `data/source_docs/*.md` — 教学语料库

| 文件                    | 内容               | 字符数 | 切块数（200/40） |
| ----------------------- | ------------------ | ------ | ---------------- |
| `langchain-lcel.md`     | LCEL 核心概念      | ~620   | 4                |
| `langgraph-workflow.md` | LangGraph 适用场景 | ~670   | 4                |
| `rag-basics.md`         | RAG 标准流程       | ~730   | 5                |

**如果你想加入自己的文档：** 直接在 `data/source_docs/` 里放 `.md` 文件，`load_source_documents()` 会自动扫描目录读取所有 `.md` 文件。

### 10.2 `data/questions.json` — 问答案例集（含契约字段）

每条案例必须包含以下字段（否则 `validate_question_cases()` 抛 `ValueError`）：

```json
{
  "case_id": "q01_rag_pipeline",
  "question": "RAG 的标准流程是什么",
  "expected_source_ids": ["rag-basics"],
  "is_no_hit": false,
  "teaching_note": "最基础的 RAG 定义检索，应命中 rag-basics"
}
```

| 字段                  | 类型      | 说明                                           |
| --------------------- | --------- | ---------------------------------------------- |
| `case_id`             | str       | 唯一 ID，便于测试报告定位                      |
| `question`            | str       | 问题文本                                       |
| `expected_source_ids` | list[str] | 预期 Top-1 命中的来源 ID 列表（空列表=无命中） |
| `is_no_hit`           | bool      | true 表示预期 fallback 路径                    |
| `teaching_note`       | str       | 教学说明（可选）                               |

### 10.3 `data/retrieval_cases.json` — 检索验证案例

5 个案例，每条验证某条 query 的 Top-1 来源是否符合预期：

```json
{
  "case_id": "ret01_rag_pipeline",
  "query": "RAG 的标准流程是什么",
  "expected_top_source": "rag-basics",
  "is_no_hit": false
}
```

`retrieval_basics.py` 的 Demo 2 会遍历这 5 条案例并打印命中率。

### 10.4 `data/chunk_cases.json` — 分块边界验证案例

5 个案例，每条验证 `chunk_text()` 对给定参数的输出块数：

```json
{
  "case_id": "chk01_basic",
  "text": "12345678901234567890",
  "chunk_size": 10,
  "chunk_overlap": 3,
  "expected_chunk_count": 3
}
```

对应的测试会对每条 `chunk_cases.json` 案例调用 `unit12_shared.chunk_text()` 并断言输出块数等于 `expected_chunk_count`，保证分块算法的精确性不随重构退步。

### 10.5 ChunkRecord 各字段含义

| 字段           | 类型 | 说明                                    |
| -------------- | ---- | --------------------------------------- |
| `chunk_id`     | str  | `"source_id#序号"`，如 `"rag-basics#0"` |
| `source_id`    | str  | 来源文档 ID（文件 stem）                |
| `source_file`  | str  | 文件名（如 `"rag-basics.md"`）          |
| `source_title` | str  | 从文档首行 `# 标题` 提取的标题          |
| `start_offset` | int  | 块在原文中的起始字符位置                |
| `end_offset`   | int  | 块在原文中的结束字符位置                |
| `char_count`   | int  | `end_offset - start_offset`             |
| `content`      | str  | 块的文本内容                            |

**检索后** `rank_chunks()` 返回 `RetrievalHit`，在 `ChunkRecord` 的所有字段基础上增加：

| 字段    | 类型  | 说明                         |
| ------- | ----- | ---------------------------- |
| `rank`  | int   | 排名（1 = Top-1）            |
| `score` | float | 与 query 的相似度（0.0~1.0） |

---

## 11. 关键概念速览

| 概念                           | 一句大白话                         | 代码体现                           | 最容易犯的错                           |
| ------------------------------ | ---------------------------------- | ---------------------------------- | -------------------------------------- |
| **RAG**                        | 先查资料再回答（开卷考试）         | 整个六步管道                       | 误以为是让模型"学更多知识"             |
| **Chunking**                   | 把长文章切成知识卡片               | `chunk_text()`                     | chunk_size 太小信息碎，太大噪声多      |
| **ChunkRecord**                | 带完整元数据的块（有偏移量）       | `build_chunk_records()`            | 与旧版 dict 格式混淆                   |
| **Embedding**                  | 把文字变成可比较的数字             | `LocalEmbeddings.encode()`         | 本节是词频字典，不是真实语义向量       |
| **余弦相似度**                 | 两个词频方向有多接近               | `cosine_similarity()`              | 0=无共同词，不代表"语义无关"           |
| **RetrievalHit**               | 带 rank/score 的检索结果           | `rank_chunks()`                    | score=0 是正常的，不等于检索失败       |
| **TopK 检索**                  | 从所有块里选分数最高的 K 个        | `rank_chunks(top_k=3)`             | K 太大噪声多，K 太小漏信息             |
| **ContextBlock**               | 格式化文本 + 引用列表的打包结构    | `build_context_block()`            | 忽略 source_citations 字段             |
| **Grounded Prompt**            | 要求模型只根据给定片段回答         | `build_grounded_prompt()`          | 忘加约束 → 模型用自己记忆回答          |
| **GroundedAnswerResult**       | 答案 + 是否有命中 + 来源的打包结构 | `build_grounded_answer()`          | 没有检查 has_hits 就使用 answer        |
| **Fallback 答案**              | 无命中时的诚实回答                 | `build_fallback_answer("no_hits")` | 直接返回空字符串而不是说明原因         |
| **离线答案**                   | 不调用 LLM 的模板替代答案          | `build_offline_answer()`           | 生产环境要换成真实 `llm.invoke()`      |
| **chunk_overlap**              | 相邻块之间的重叠字数               | `chunk_text(overlap=40)`           | 设为 0 → 跨块句子信息丢失              |
| **GROUNDED_CONSTRAINT_PHRASE** | Prompt 约束短语常量                | `"只根据"` 常量                    | 测试要断言此短语存在，不要硬编码字符串 |

---

## 12. 为什么这么设计

### Q1：`chunk_overlap` 默认 30、`chunk_size` 默认 140，这两个值是怎么来的？

30 约占 140 的 21%，处于经验区间 10%~25% 的中间。

- `chunk_size` 太小（<50）：每块信息太碎，一句完整的话可能拆成多块
- `chunk_size` 太大（>500）：每块信息太多，检索精度下降（和太多不相关内容混在一起）
- `chunk_overlap` 太小（<10%）：跨块信息容易丢失
- `chunk_overlap` 太大（>30%）：大量重复内容，同一段话的多个 chunk 都得高分，Top-K 被"污染"

生产环境中文技术文档通常 `chunk_size=300~500`，overlap=50~100。

### Q2：为什么 `retrieve_chunks()` 里要做一遍类型转换？

```python
text_ready = [
    {"content": str(chunk["content"]), "chunk_id": int(chunk["chunk_id"]), ...}
    for chunk in chunks
]
```

`chunk_documents()` 返回的字段类型是正确的，但防御性 `str()` / `int()` 转换能应对：

- 文件读取异常导致字段变 `None`（`str(None)` = `"None"`，不崩溃）
- 外部传入的 chunk 格式不规范

### Q3：为什么不直接用 LangChain 的 RAG 封装（`RetrievalQA.from_chain_type()`）？

很多教程上来就用封装，新手能跑通但完全不知道 Prompt 里到底喂了什么内容，检索出了哪些 chunk，数据从哪来。

当 RAG 答案不对时（生产中经常出现），不知道该排查检索还是排查 Prompt 还是排查 LLM。

这节课手工实现每一步，目的是让你：

1. 能清楚说出 RAG 每步做什么
2. 遇到问题知道从哪里排查
3. 读懂 LangChain RAG 封装的底层逻辑（它做的事情和本节代码完全一样）

### Q4：`build_offline_answer()` 里用的 `[:50]` 截断会不会丢信息？

会。这是故意的——offline answer 的目的只是让学习者看到输出格式，不是给出准确答案。生产环境不会用这个函数。

---

## 13. 本地学习写法 vs Linux 生产写法

| 维度       | 本节写法（学习用）                   | 生产推荐写法                                    |
| ---------- | ------------------------------------ | ----------------------------------------------- |
| Embedding  | `LocalEmbeddings`（词频余弦）        | `SentenceTransformer("BAAI/bge-small-zh-v1.5")` |
| 向量存储   | Python `list`（内存）                | `chromadb.Client()` / `faiss.IndexFlatL2()`     |
| 文档加载   | `read_source_documents(dir)`         | `PyPDFLoader` / `WebBaseLoader`                 |
| 检索       | `retrieve_chunks(query, all_chunks)` | `vectorstore.similarity_search(query, k=3)`     |
| 答案生成   | `build_offline_answer()`             | `llm.invoke(build_grounded_prompt(q, hits))`    |
| 索引更新   | 每次运行重新切块                     | 哈希对比 + 增量 upsert                          |
| 多用户隔离 | 无                                   | 每个用户独立 collection 或 namespace            |

---

## 14. 一个最小可运行完整示例

下面这段代码不依赖任何外部文件，可以直接复制粘贴到任何 Python 文件里运行：

```python
"""最小 RAG 管道——纯标准库，无需 API Key，无需外部文件。"""
import math
import re
from collections import Counter

# ── 1. 模拟 Embedding（词频余弦，仅用于演示）──────────────────
def tokenize(text):
    return re.findall(r'[\w\u4e00-\u9fff]+', text.lower())

def cosine_sim(a, b):
    dot = sum(a[t] * b[t] for t in a.keys() & b.keys())
    na  = math.sqrt(sum(v**2 for v in a.values()))
    nb  = math.sqrt(sum(v**2 for v in b.values()))
    return dot / (na * nb) if na and nb else 0.0

# ── 2. 准备"文档库"（inline，无需外部文件）────────────────────
docs = [
    {"source": "intro.md", "content": "LangGraph 解决有状态的多分支工作流问题。"},
    {"source": "rag.md",   "content": "RAG 先检索文档片段，再生成有根据的答案。"},
    {"source": "lcel.md",  "content": "LCEL 把提示词、模型、解析器用管道连起来。"},
]

# ── 3. 切块（用 chunk_size=30 演示，实际用 140~500）──────────
chunks = []
for doc in docs:
    text, size, overlap = doc["content"], 30, 8
    start = 0
    while start < len(text):
        end = min(len(text), start + size)
        chunks.append({"source": doc["source"], "chunk_id": len(chunks), "content": text[start:end]})
        if end == len(text): break
        start = end - overlap

# ── 4. 检索 TopK──────────────────────────────────────────────
def retrieve(query, chunks, top_k=2):
    q_vec = Counter(tokenize(query))
    scored = [dict(c, score=round(cosine_sim(q_vec, Counter(tokenize(c["content"]))), 4)) for c in chunks]
    return sorted(scored, key=lambda x: x["score"], reverse=True)[:top_k]

query  = "LangGraph 有什么用"
hits   = retrieve(query, chunks)

# ── 5. 组装 Grounded Prompt ───────────────────────────────────
context = "\n".join(f"[{c['source']}#{c['chunk_id']}] {c['content']}" for c in hits)
prompt  = f"只根据以下片段回答。\n问题：{query}\n片段：\n{context}"
print("=== Grounded Prompt ===")
print(prompt)
print()

# ── 6. 生产环境：把 prompt 传给真实 LLM ──────────────────────
# from langchain_community.chat_models import ChatTongyi
# llm    = ChatTongyi(model="qwen-plus")
# answer = llm.invoke(prompt)
# print(answer.content)
print("（生产环境：把上面的 prompt 传给 llm.invoke() 即可）")
```

---

## 15. 新手检查清单

完成本节后，确认自己能回答：

- [ ] RAG 全称是什么？解决的本质问题是什么？
- [ ] 为什么不把全部文档塞进 Prompt，而要先检索？
- [ ] `chunk_overlap` 存在的意义是什么？设为 0 后果是什么？
- [ ] `LocalEmbeddings` 用的是什么算法？为什么它不是"真实 Embedding"？
- [ ] `retrieve_chunks()` 里 `score=0.0` 代表什么？正常吗？
- [ ] `build_grounded_prompt()` 里"你必须只根据检索片段回答"这句话能删吗？
- [ ] `build_offline_answer()` 在生产环境里会被什么替代？
- [ ] 想把自己的文档加进知识库，需要改哪里？

---

## 16. 常见问题与排错指南

### Q: `ModuleNotFoundError: No module named 'shared'`

**原因：** 没有从项目根目录运行。

```powershell
# ❌ 错误做法
cd projects\phase2-agent-core\unit12-rag
python retrieval_basics.py

# ✅ 正确做法
cd C:\path\to\agent-foundry
python projects\phase2-agent-core\unit12-rag\retrieval_basics.py
```

### Q: 检索结果 Top-2/3 的 score 全是 0.0000，正常吗？

**正常。** 本节的 `LocalEmbeddings` 实际是 `LexicalVectorizer` 的兼容名称，只计算英文词或中文双字片段的词面重叠；没有重叠就得 0。这不代表语义无关，只说明教学向量器没有找到相同片段。

真实 Embedding 不会有大量 0 分，因为神经网络能理解语义相似性。

### Q: RAG 答案不靠谱，怎么排查？

```
答案不靠谱
  ├── 先检查 retrieval_basics.py 的 Top-1 chunk 对不对
  │   ├── chunk 对了 → 是 Prompt 设计问题或 LLM 生成问题
  │   └── chunk 错了 → 是检索问题
  │       ├── LocalEmbeddings 词频匹配失败（query 词和文档词不重叠）
  │       ├── chunk_size 太小（关键信息被拆散）
  │       └── 文档内容本来就没有答案
  └── 用真实 Embedding → 替换 LocalEmbeddings（Unit 13）
```

### Q: 如何调整 chunk_size 和 chunk_overlap？

| 场景         | 建议 chunk_size             | 建议 overlap |
| ------------ | --------------------------- | ------------ |
| 本节教学演示 | 140（默认）                 | 30（默认）   |
| 中文技术文档 | 300~500                     | 50~100       |
| 法律合同长文 | 500~800                     | 100~150      |
| 短消息日志   | 50~100                      | 10~20        |
| 代码文件     | 按函数/类边界切，不用字符切 | —            |

### Q: 想加入自己的文档，怎么做？

```
1. 把 .md 文件放进 data/source_docs/
2. read_source_documents() 会自动扫描并读取
3. 重新运行脚本即可
```

### 常见错误速查表

| 错误信息                                                       | 原因                       | 解决                          |
| -------------------------------------------------------------- | -------------------------- | ----------------------------- |
| `ModuleNotFoundError: No module named 'shared'`                | 从错误目录运行             | 从项目根目录运行              |
| `FileNotFoundError: questions.json`                            | 同上                       | 同上                          |
| `ValueError: chunk_size 必须大于 0`                            | 传了 `chunk_size=0` 或负数 | 确保 chunk_size >= 1          |
| `ValueError: chunk_overlap 必须满足 0 <= overlap < chunk_size` | overlap >= chunk_size      | 确保 overlap < chunk_size     |
| 所有 score 都是 0.0                                            | query 和文档没有共同词     | 换用真实 Embedding（Unit 13） |

---

## 17. 学完后的下一步学习路径

**Unit 12 解决了：** 最小 RAG 管道能跑通，但存在明显局限：

| 问题                       | 表现                     | Unit 13 的解法         |
| -------------------------- | ------------------------ | ---------------------- |
| 所有数据在内存里           | 重启后消失               | ChromaDB 持久化        |
| LocalEmbeddings 无语义理解 | 同义词检不到             | 真实 Embedding 模型    |
| 每次重新切块重建索引       | 速度慢                   | 向量存储 + 增量更新    |
| 无 metadata 过滤           | 无法"只查最近30天的文档" | Chroma metadata filter |

**Unit 13（向量数据库）：** ChromaDB 持久化 + 真实 Embedding + metadata 过滤

**Unit 14（RAG Agent）：** 把 RAG 检索变成 LangGraph 的一个 Node，Agent 动态决定何时检索、检索失败怎么处理

**学完 Unit 12 你已经能：**

- ✅ 手撕 RAG 六步管道，说出每步做什么
- ✅ 解释 chunk_size / chunk_overlap 的作用与取舍
- ✅ 区分 LocalEmbeddings（词频）和真实 Embedding（语义向量）的本质差别
- ✅ 读懂 LangChain `RetrievalQA` 封装的底层逻辑
- ✅ 遇到"RAG 答案不对"知道从检索还是生成两端分别排查

**下一步：** [Unit 13 — 向量数据库与持久化 RAG](unit13-vectordb.md)
