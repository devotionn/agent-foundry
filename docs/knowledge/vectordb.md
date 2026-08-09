# 向量数据库与检索工程化

> **适用单元**：Unit 13+（持久化 RAG、检索选型、索引生命周期管理）
> **前置知识**：[RAG 基础](rag.md) | [LangChain Core](langchain-core.md)
> **关联文档**：[Unit 13 教程](../phase2/unit13-vectordb.md)

---

## 1. 这个概念是什么

**向量检索引擎（Vector Search Engine）**：专门高效寻找"最相似向量"的算法库（如 FAISS）。只管搜索速度，不管数据存储和生命周期。

**向量数据库（Vector Database）**：在检索引擎之上封装了持久化、metadata 管理、增删改查的完整数据管理系统（如 ChromaDB、Qdrant、Milvus）。

**一句话区分：**

> 向量检索引擎是发动机，向量数据库是整辆车。买一辆车（ChromaDB）能直接开，只买发动机（FAISS）还要自己装底盘、方向盘和仪表盘。

---

## 2. 为什么会有这个概念

**RAG 系统最小可用版（Unit 12）的三个致命问题：**

1. **无持久化**：索引在内存，程序关闭就没了。有100篇文档，每次重启要重新切块向量化。
2. **无变更检测**：源文档悄悄改了，索引不知道，模型继续用旧数据回答——答案错了你还不知道。
3. **无 metadata 过滤**：只能按相似度全库搜索，不能"只搜最近30天"或"只搜产品A的文档"。

这三个问题让 Unit 12 的 RAG 只能算"原型"，无法投入真实使用。向量数据库就是专门解决这三个问题的工具。

---

## 3. 它解决什么问题

### 持久化：索引变成"档案柜"而非"草稿纸"

```python
# ❌ Unit 12 方式（内存，重启即失）
chunks = chunk_documents(docs)        # 每次重新切块
results = retrieve_chunks(q, chunks)  # 从内存列表检索

# ✅ 向量数据库方式（磁盘，重启即用）
client     = chromadb.PersistentClient("./chroma_db")
collection = client.get_or_create_collection("my_docs")
# 第一次：添加文档向量
collection.add(ids=[...], documents=[...], embeddings=[...])
# 之后每次：直接检索，数据在磁盘上
results = collection.query(query_embeddings=[...], n_results=3)
```

### 变更检测：文档更新后及时刷新索引

SHA256 哈希对比是最轻量的方案：

```python
previous_manifest = {"doc.md": "abc123...", "api.md": "def456..."}
current_manifest  = {"doc.md": "abc123...", "api.md": "xyz789..."}  # api.md 变了
                                                                     # sha256 不同
diff = diff_manifests(previous, current)
# → {'added': [], 'removed': [], 'changed': ['api.md']}
# 只需要重新向量化 api.md，不需要全量重建
```

### Metadata 过滤：精准控制检索范围

```python
# 不加过滤（全库搜索，可能返回无关结果）
results = collection.query(query_embeddings=[...], n_results=3)

# 加 metadata 过滤（只从产品A的文档里搜）
results = collection.query(
    query_embeddings=[...],
    n_results=3,
    where={"$and": [
        {"product":   {"$eq":  "product_a"}},
        {"updated_at": {"$gte": "2025-01-01"}},
    ]},
)
```

---

## 4. 在 Unit 13 中如何体现

Unit 13 采用三层架构（`unit13_shared.py` 纯逻辑层 + 两个演示脚本）：

### 关键数据类（unit13_shared.py）

| 数据类                  | 字段                                                           | 用途                                                        |
| ----------------------- | -------------------------------------------------------------- | ----------------------------------------------------------- |
| `FilterCase`            | case_id, metadata, filter_expr, expected, teaching_note        | filter_cases.json 的类型化表示                              |
| `IndexStrategyDecision` | engine, reason, doc_count, update_frequency, persistence_notes | choose_index_strategy() 返回值                              |
| `ManifestDiff`          | added, removed, changed                                        | diff_manifests() 返回值，含 has_changes() / total_changes() |
| `ChunkRecord`           | chunk_id, source, doc_id, chunk_index, content, char_count     | 持久化可用的切块记录                                        |

### Metadata 过滤

```python
metadata_filter_match(metadata, expr)   # 单条文档是否符合过滤条件
apply_metadata_filter(records, expr)    # 批量过滤文档列表
validate_filter_expression(expr)        # 校验 filter 语法合法性，返回 list[str] 错误
```

支持的过滤语法（与 ChromaDB/MongoDB 完全一致）：

| 语法                             | 语义               |
| -------------------------------- | ------------------ |
| `{"field": "value"}`             | 字段等于值（简写） |
| `{"field": {"$eq": "value"}}`    | 字段等于值         |
| `{"field": {"$in": ["a", "b"]}}` | 字段在列表中       |
| `{"field": {"$gte": 90}}`        | 字段 >= 90         |
| `{"field": {"$lte": 75}}`        | 字段 <= 75         |
| `{"$and": [f1, f2]}`             | 两个条件都满足     |
| `{"$or": [f1, f2]}`              | 任一条件满足       |

### 变更检测

```python
build_source_manifest(docs)          # 文件名 → SHA256 哈希
diff_manifests(previous, current)    # 返回 ManifestDiff（added/removed/changed 属性）
needs_rebuild(diff)                  # 接受 ManifestDiff 或旧版 dict，有任何差异 → True
describe_diff(diff)                  # 返回 list[str] 可读描述
```

### 索引选型

```python
choose_index_strategy(doc_count, update_frequency)
# → IndexStrategyDecision(engine="ChromaDB", reason="...", persistence_notes="...")
```

---

## 5. 最小示例

### 5.1 Metadata 过滤（纯标准库）

```python
def filter_match(metadata, expr):
    if not expr: return True
    if "$and" in expr: return all(filter_match(metadata, e) for e in expr["$and"])
    if "$or"  in expr: return any(filter_match(metadata, e) for e in expr["$or"])
    for key, expected in expr.items():
        val = metadata.get(key)
        if isinstance(expected, dict):
            for op, target in expected.items():
                if op == "$gte" and (val is None or val < target): return False
                if op == "$in"  and val not in target: return False
        elif val != expected: return False
    return True

# 测试
meta = {"topic": "rag", "score": 92}
print(filter_match(meta, {"topic": {"$eq": "rag"}}))             # → True
print(filter_match(meta, {"$and": [{"topic": "rag"}, {"score": {"$gte": 90}}]})) # → True
print(filter_match(meta, {"topic": {"$in": ["lcel", "graph"]}})) # → False
```

### 5.2 变更检测（纯标准库）

```python
import hashlib
def digest(text): return hashlib.sha256(text.encode()).hexdigest()

def build_manifest(docs):
    return {d["name"]: digest(d["content"]) for d in docs}

def diff_manifests(prev, curr):
    return {
        "added":   sorted(set(curr) - set(prev)),
        "removed": sorted(set(prev) - set(curr)),
        "changed": sorted(k for k in set(prev) & set(curr) if prev[k] != curr[k]),
    }

docs_v1 = [{"name": "faq.md", "content": "Version 1"}]
docs_v2 = [{"name": "faq.md", "content": "Version 2"}, {"name": "new.md", "content": "brand new"}]
d = diff_manifests(build_manifest(docs_v1), build_manifest(docs_v2))
print(d)  # → {'added': ['new.md'], 'removed': [], 'changed': ['faq.md']}
```

### 5.3 生产版本（ChromaDB 持久化）

```python
import chromadb
from sentence_transformers import SentenceTransformer

model      = SentenceTransformer("BAAI/bge-small-zh-v1.5")
client     = chromadb.PersistentClient(path="./chroma_db")   # 持久化到磁盘
collection = client.get_or_create_collection("docs")

# 添加文档（首次）
texts = ["RAG 先检索再生成。", "FAISS 速度快但不管生命周期。"]
ids   = ["doc_0", "doc_1"]
collection.add(ids=ids, documents=texts, embeddings=model.encode(texts).tolist())

# 检索 + metadata 过滤
results = collection.query(
    query_embeddings=model.encode(["RAG 是什么"]).tolist(),
    n_results=2,
    where={"source": {"$eq": "tutorial"}},   # 只查 source=tutorial 的文档
)
print(results["documents"])
```

---

## 6. 常见误区

### 误区1：以为所有向量数据库功能都一样

| 特性          | FAISS                          | ChromaDB         | Qdrant          | Milvus            |
| ------------- | ------------------------------ | ---------------- | --------------- | ----------------- |
| 持久化        | 手动 `.save`/`.load`           | ✅ 自动          | ✅ 自动         | ✅ 自动           |
| Metadata 过滤 | ❌ 需要额外实现                | ✅ 内置          | ✅ 内置（更强） | ✅ 内置           |
| 分布式        | ❌                             | ❌               | ✅ 支持         | ✅ 专为分布式设计 |
| 增量更新      | 差（FAISS flat 不支持 remove） | ✅ upsert/delete | ✅              | ✅                |
| 零配置运行    | ✅ pip install 即用            | ✅               | ❌ 需要运行服务 | ❌                |

### 误区2：以为 SHA256 哈希相同就一定是相同内容

SHA256 碰撞在理论上存在（概率约 1/2^256，小于宇宙中原子总数的倒数）。工程实践中完全可以信任哈希相同 = 内容相同，但理论上应该知道它是概率性的而非数学上的"相等"。

### 误区3：以为 metadata 过滤在相似度检索之前发生

实际顺序（各库略有不同，但大多数是）：

```
用户 query
  → 向量化 query
  → 向量相似度检索（ANN / 线性扫描）→ 候选 TopK 池
  → 应用 metadata filter 进一步筛选
  → 返回最终结果
```

这意味着：如果 metadata filter 过于严苛，候选池里的所有结果都被筛掉了，最终返回空列表——不是检索失败，而是过滤太严。

### 误区4：以为 ChromaDB 和 FAISS 是竞争关系

不是，是互补关系。LangChain 里的 `Chroma` wrapper 底层就是 ChromaDB（用 SQLite + 内置 ANN 算法），而 `FAISS` wrapper 用的是 FAISS 的 `IndexFlatL2`。两者都是合法的 RAG 后端，根据规模选就好。

---

## 7. 新手最容易踩的坑

### 坑1：manifest 不持久化，每次运行都是"首次建索引"

```python
# ❌ manifest 只在内存，程序关闭后消失
previous = {}   # 下次运行又从空 dict 开始，总是全量重建

# ✅ manifest 存到磁盘
import json, pathlib
manifest_path = pathlib.Path("manifest.json")
previous = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
current  = build_source_manifest(docs)
if needs_rebuild(diff_manifests(previous, current)):
    rebuild_index()
    manifest_path.write_text(json.dumps(current))
```

### 坑2：metadata filter 用 `$and` 但意图是 `$or`

```python
# 意图："找 topic 是 rag 或者 lcel 的文档"
filter = {"$and": [{"topic": {"$eq": "rag"}}, {"topic": {"$eq": "lcel"}}]}
# ❌ 错误：一个字段不可能同时等于两个不同的值，结果永远是空

# ✅ 正确：用 $in 或 $or
filter = {"topic": {"$in": ["rag", "lcel"]}}
```

### 坑3：`diff_manifests(current, previous)` 参数顺序写反

```python
# ❌ 语义颠倒：added 变成"旧文档里有、现在没有的"
diff = diff_manifests(current, previous)

# ✅ 正确：第一个参数是旧的，第二个是新的
diff = diff_manifests(previous, current)
```

### 坑4：向量库的 `collection.query()` 返回空列表，以为是 bug

大多数情况是 metadata filter 过于严苛，不是 bug：

```python
# 先关掉 filter 验证检索结果
results = collection.query(query_embeddings=[...], n_results=3)  # 不加 where

# 确认有结果后，再逐步加 filter 条件
results = collection.query(..., where={"year": {"$gte": 2024}})  # 加一个条件
```

---

## 8. Windows 学习时怎么操作

```powershell
# Unit 13 本节：无额外安装
cd C:\path\to\agent-foundry
.\.venv-course\Scripts\Activate.ps1
python projects\phase2-agent-core\unit13-vectordb\vectordb_basics_new.py
python projects\phase2-agent-core\unit13-vectordb\persistent_rag.py

# Unit 14 需要真实向量库
pip install chromadb sentence-transformers

# ChromaDB 磁盘路径在 Windows 用 Path 对象（避免反斜杠问题）
# from pathlib import Path
# client = chromadb.PersistentClient(path=str(Path("./chroma_db")))
```

---

## 9. Linux 生产环境下要注意什么

```bash
# 生产推荐：ChromaDB（小中规模）或 Qdrant（中大规模）
pip install chromadb qdrant-client sentence-transformers

# Qdrant 本地启动（Docker）
docker run -p 6333:6333 qdrant/qdrant

# Qdrant Python 客户端
from qdrant_client import QdrantClient
client = QdrantClient(host="localhost", port=6333)
```

**生产注意事项：**

| 问题                                   | 解决                                                      |
| -------------------------------------- | --------------------------------------------------------- |
| ChromaDB 默认 SQLite，高并发写入性能差 | 换 Qdrant 或 Milvus                                       |
| ChromaDB 没有认证机制                  | 生产用 Qdrant（支持 API Key）/ Milvus（支持 RBAC）        |
| FAISS 不支持并发写（需要加锁）         | 写入用队列序列化，读取可并发                              |
| manifest 文件并发写入冲突              | 加文件锁（`fcntl.flock`）或用 SQLite 存 manifest          |
| ANN 索引（HNSW）参数需要调优           | `ef_construction`(质量) vs `ef_search`(速度) 根据场景调整 |

---

## 10. 与其他相关概念的关系

```
RAG 基础（Unit 12）— 内存版检索
        │
        │ "持久化 + 变更检测 + metadata 过滤"
        ▼
向量数据库工程化（Unit 13）
        │              │
        │ "引擎选型"    │ "数据库选型"
        ▼              ▼
     FAISS          ChromaDB / Qdrant / Milvus
（纯索引算法）     （完整数据管理系统）
        │
        │ "在 LangGraph 节点中使用"
        ▼
RAG Agent（Unit 14）= LangGraph 图 + 持久化向量检索节点
```

**关键关系：**

- `metadata_filter_match()` 的 `$and`/`$or`/`$gte`/`$in` 语法与 ChromaDB `.query(where={...})` 完全一致
- `diff_manifests()` + `needs_rebuild()` 是 Unit 14 RAG Agent 中"文档更新节点"的基础
- `choose_index_strategy()` 的阈值规则是经验值，实际生产要结合延迟测试（p95 / p99）决策

---

## 11. 学完后应该记住什么

### 三个核心心智模型

**1. 引擎 ≠ 数据库**

```
FAISS = 发动机（只管搜索速度）
需要自己解决：持久化、metadata 过滤、增量更新

ChromaDB = 整辆车（搜索 + 持久化 + metadata + CRUD）
适合：原型到中等规模，无需额外配置
```

**2. manifest + diff = 最轻量的变更检测**

```
文档库有变化 → 重建索引（代价高）
文档库无变化 → 跳过重建（省时间）
判断方式：SHA256 对比 → diff → needs_rebuild
```

**3. metadata 过滤的陷阱：过滤可能过于严苛**

```
RAG 答案为空 / 不准
  ├── 先去掉 metadata filter 验证检索是否本身有结果
  └── 再逐步加回 filter 条件缩小范围
```

### 高频问题速查

| 现象                           | 原因                          | 解决                         |
| ------------------------------ | ----------------------------- | ---------------------------- |
| 程序重启后索引重新建           | manifest 没持久化到磁盘       | JSON 文件持久化 manifest     |
| metadata filter 结果为空       | 条件过于严苛                  | 先不加 filter 验证，再逐步加 |
| `$and` 过滤同一字段两个值      | 逻辑错误（字段只有一个值）    | 换用 `$in`                   |
| diff 里 added/removed 语义颠倒 | 参数顺序写反                  | 确认 `(previous, current)`   |
| 大规模数据下检索变慢           | 用了线性扫描（`IndexFlatL2`） | 换 HNSW 索引或 Qdrant        |

---

> **关联单元**：[Phase 2 / Unit 13 — 向量数据库教程](../phase2/unit13-vectordb.md)
> **上游**：[RAG 基础](rag.md) | **下游**：Unit 14 RAG Agent
