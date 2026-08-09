# Unit 13 — 向量数据库与检索工程化

> **一句大白话**：Unit 12 的 RAG 管道像一个草稿本——每次跑都要重新切块、重新向量化，关机数据全没。Unit 13 要把这个草稿本变成一个正式的"档案柜"——数据持久化存储，文档变了才重建索引，还能按标签精准过滤。
> **本节完全离线**：不调用任何 LLM API，不需要真实 Embedding 引擎，所有演示纯本地运行。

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

Unit 12 解决了"RAG 管道能跑通"。但跑通不等于工程化。

来看 Unit 12 留下的三个致命问题：

| 问题                   | 表现                   | 影响                                                  |
| ---------------------- | ---------------------- | ----------------------------------------------------- |
| **数据在内存**         | 程序一关，索引全没     | 每次重启都要重新切块向量化，100 篇文档得等几十秒      |
| **没有变更检测**       | 源文档改了，索引不知道 | 模型继续用旧内容回答，答案悄悄变错但你不知道          |
| **没有 metadata 过滤** | 全库搜索               | "只查最近30天的文档"做不到，"只查产品A相关文档"做不到 |

Unit 13 聚焦解决这三个问题，逐一拆开讲清楚：

### 这节课你会学到的三件事

| 能力                | 对应函数                                                           | 类比                                               |
| ------------------- | ------------------------------------------------------------------ | -------------------------------------------------- |
| **Metadata 过滤**   | `metadata_filter_match()` / `apply_metadata_filter()`              | 图书馆的分类标签，"只取 2024 年出版、计算机类的书" |
| **索引选型判断**    | `choose_index_strategy()`                                          | 买工具要看工作量：偶尔用拿螺丝刀，专业木工用电钻   |
| **清单 + 变更检测** | `build_source_manifest()` / `diff_manifests()` / `needs_rebuild()` | Git 的 commit hash：文件变了就知道，没变就跳过     |

---

## 2. 先建立整体认知

### 向量数据库 vs 向量检索引擎：傻傻分不清楚

这是本节最容易混淆的概念。

> **生活类比**：你去图书馆找书。
>
> - **向量检索引擎（如 FAISS）** = 图书馆的检索系统，用来快速查找"相关书"。但它不管书架、不管借阅记录、不管书被更换了没有。
> - **向量数据库（如 ChromaDB）** = 整个图书馆系统：有检索引擎 + 书架（持久化）+ 分类标签（metadata）+ 馆员管理系统（增删改查）。

技术对应：

| 特性          | FAISS（检索引擎）       | ChromaDB（向量数据库）  |
| ------------- | ----------------------- | ----------------------- |
| 相似度检索    | ✅ 极快                 | ✅ 够快                 |
| 持久化        | ❌ 需要自己序列化存盘   | ✅ 自动存到磁盘目录     |
| Metadata 过滤 | ❌ 需要额外准备         | ✅ 内置支持             |
| 增删改        | ❌ 很麻烦（要重建索引） | ✅ 支持 upsert / delete |
| 生产就绪      | 需要包装                | 原型到中小规模够用      |

**核心结论：两者不是高级 vs 低级，而是解决不同规模问题的工具。** Unit 13 帮你学会什么时候用哪个。

### 检索工程化的三步进化

```
Unit 12 的内存 RAG
  ├── 每次跑都从文件重新切块向量化
  ├── 程序关闭，索引消失
  └── 无 metadata，只能全库搜索

         ↓ Unit 13 解决

工程化 RAG
  ├── 持久化：向量数据写到磁盘，重启即用
  ├── 变更检测：比对 manifest，文档不变就不重建索引
  └── metadata 过滤：精准控制检索范围
```

---

## 3. 数据是怎么流动的

### `vectordb_basics_new.py` 的数据流

```
data/filter_cases.json
      │
      ▼ load_filter_cases()
[{case_id, metadata, filter, expected}]    ← 4 个测试用例
      │
      ▼ metadata_filter_match(metadata, filter_expr)
True / False                               ← 单条匹配结果，与 expected 对比
      │
      ▼ apply_metadata_filter(all_records, filter)
[命中的 records]                           ← 批量过滤（这里用 rag topic 过滤，2条命中）
      │
      ▼ choose_index_strategy(doc_count, update_freq)
{"engine": "FAISS", "reason": "..."}      ← 选型建议
```

### `persistent_rag.py` 的数据流

```
data/source_docs/*.md
      │
      ▼ read_source_documents()
[{id, source, content}]      ← 2 篇文档
      │
      ▼ build_source_manifest()
{"chroma-engineering.md": "sha256前16位...",
 "faiss-engineering.md":  "sha256前16位..."}     ← 文件名 → 内容 SHA256 哈希
      │
      ├── 场景1: diff_manifests({}, current)    ← 首次建索引（之前没有清单）
      ├── 场景2: diff_manifests(current, current) ← 没有变化（不重建）
      ├── 场景3: diff_manifests(original, modified) ← 一篇文档被修改
      └── 场景4: diff_manifests(current, extended)  ← 新增一篇文档
                │
                ▼ needs_rebuild(diff)
             True / False       ← 是否需要重建索引
```

---

## 4. Windows 环境准备

**本节完全离线，不需要 API Key，不需要安装任何额外包。**

`vectordb_basics_new.py` 只用 `shared.data_utils`（读 JSON）。
`persistent_rag.py` 只用 `shared.data_utils`（读 .md + SHA256 哈希）。

```powershell
# 确认 venv 已激活
cd C:\path\to\agent-foundry
.\.venv-course\Scripts\Activate.ps1

# 确认课程验证版本为 Python 3.11 或 3.12
python --version

# 不需要额外安装任何包！
# 后面 Unit 14 才会用到真实向量库，届时需要：
# pip install chromadb sentence-transformers
```

---

## 5. Linux 生产环境下的对应认知

| 维度          | 本节（学习版）                      | 生产推荐                                                 |
| ------------- | ----------------------------------- | -------------------------------------------------------- |
| Metadata 过滤 | 自实现 `metadata_filter_match()`    | ChromaDB `collection.query(where={...})` / Qdrant filter |
| 索引选型      | `choose_index_strategy()`（规则表） | 根据 QPS、数据量、更新频率实测选型                       |
| 变更检测      | SHA256 hash 对比 `diff_manifests()` | 同策略，加上 S3 ETags 或 DB row version                  |
| 清单存储      | Python dict（内存）                 | JSON 文件 / KV 数据库（Redis / SQLite）                  |
| 持久化向量库  | 本节教概念，无真实持久化            | ChromaDB PersistentClient / FAISS `.save_local()`        |

---

## 6. 项目文件说明

```
unit13-vectordb/
├── unit13_shared.py         ← 纯逻辑层（无 print，无 chromadb 依赖）
│                              FilterCase / IndexStrategyDecision / ManifestDiff / ChunkRecord
│                              所有可测试函数：filter / strategy / manifest / chunk
├── vectordb_basics_new.py   ← 演示入口1：metadata 过滤 + 索引选型（from unit13_shared import …）
├── persistent_rag.py        ← 演示入口2：清单 + 变更检测 + 可选 ChromaDB 流程
├── data/
│   ├── filter_cases.json    ← 16 个 metadata 过滤用例（覆盖 $eq/$in/$gte/$lte/$and/$or）
│   ├── strategy_cases.json  ← 7 个索引选型用例（验证 choose_index_strategy 分支）
│   ├── manifest_cases.json  ← 6 个 manifest 变更用例（验证 diff_manifests + needs_rebuild）
│   └── source_docs/
│       ├── chroma-engineering.md  ← 教学语料：ChromaDB 工程化要点（500+ 字）
│       └── faiss-engineering.md   ← 教学语料：FAISS 工程化要点（500+ 字）
│
projects/phase2-agent-core/shared/
├── local_embeddings.py      ← （本节不直接用，Unit 12 遗产）
└── data_utils.py            ← read_source_documents() + content_digest() + load_json()
```

**三层架构（重要！）：**

```
数据契约层  unit13_shared.py        ← 所有纯逻辑，可独立 import 可独立测试
演示层      vectordb_basics_new.py   ← 只负责加载数据 + 调用 shared + print 结果
            persistent_rag.py        ← 同上，另含 VocabEmbedder 和 ChromaDB 调用
数据文件层  data/*.json              ← 契约级数据，每条有 teaching_note
```

`unit13_shared.py` 不依赖 `chromadb`（`chromadb` 只在 `persistent_rag.py` 内部延迟导入）。

**`content_digest()` 是关键工具函数：**

```python
# data_utils.py
def content_digest(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()
```

把文本内容转成一个 64 字符的 SHA256 哈希值。内容一字不变则哈希相同，任何改动哈希即变。这就是变更检测的核心机制。

---

## 7. 先跑一个最小结果出来

### 预期输出 — `vectordb_basics_new.py`

```
====================================================
Unit 13 / 离线工程化轨 -- vectordb_basics_new.py
====================================================
filter_cases: 16 条  strategy_cases: 7 条

[Demo 1] metadata_filter_match -- 逐案例验证
----------------------------------------------------
  [OK] fc01_simple_eq_match: filter={'topic': {'$eq': 'rag'}} -> True (expected=True)
  [OK] fc02_simple_eq_no_match: filter={'topic': {'$eq': 'rag'}} -> False (expected=False)
  [OK] fc03_shorthand_eq_match: filter={'topic': 'rag'} -> True (expected=True)
  [OK] fc04_in_match: filter={'topic': {'$in': ['rag', 'vectordb', 'langchain']}} -> True (expected=True)
  ... (共16条，全部 [OK])

【apply_metadata_filter 演示】
  过滤条件: {'topic': {'$eq': 'rag'}}
  总记录数: 4  命中数: 2
    case_id=simple_eq  topic=rag
    case_id=and_filter  topic=rag

【choose_index_strategy 演示】
  doc_count=500      update_freq=low   → InMemory/Chroma  (数据量小，优先简单可调试)
  doc_count=50000    update_freq=high  → ChromaDB  (需要频繁增删改查和持久化)
  doc_count=50000    update_freq=low   → FAISS  (读取多、写入少，优先速度)
  doc_count=500000   update_freq=low   → FAISS/HNSW or Milvus  (大规模检索，必须工程化索引)
```

**观察要点：**

- 4条 filter 测试全部 ✓，说明 `metadata_filter_match()` 逻辑正确
- `apply_metadata_filter` 从4条记录里找出2条 topic=rag 的
- `choose_index_strategy` 展示了规模/更新频率如何影响选型决策

### 预期输出 — `persistent_rag.py`

```
====================================================
Unit 13 / 持久化 RAG — 清单与变更检测
====================================================

【场景1：首次建索引（之前没有清单）】
  当前文档数: 2
    chroma-engineering.md: 2a228e321e10c237...
    faiss-engineering.md: caacefe8da9252ed...
  diff: {'added': ['chroma-engineering.md', 'faiss-engineering.md'], 'removed': [], 'changed': []}
  needs_rebuild → True  (首次全部文档都是 'added')

【场景2：文档没有变化（再次运行）】
  diff: {'added': [], 'removed': [], 'changed': []}
  needs_rebuild → False  (无变化，不需要重建)

【场景3：模拟一篇文档被修改】
  修改了: chroma-engineering.md
  diff: {'added': [], 'removed': [], 'changed': ['chroma-engineering.md']}
  needs_rebuild → True  (有文档变更，需要重建)

【场景4：模拟新增一篇文档】
  diff: {'added': ['new-doc.md'], 'removed': [], 'changed': []}
  needs_rebuild → True  (有新文档，需要重建)
```

**观察要点：**

- 场景1：首次建索引，所有文档都是 added，需要重建 ✓
- 场景2：文档无变化，`needs_rebuild = False`，省去重建开销 ✓
- 场景3：文档内容哈希变了，检测到 changed，需要重建 ✓
- 场景4：新增文档，检测到 added，需要重建 ✓

---

## 8. 安装与运行

```powershell
# 从项目根目录运行（必须！否则找不到 shared/）
cd C:\path\to\agent-foundry

# 激活虚拟环境
.\.venv-course\Scripts\Activate.ps1

# 演示1：metadata 过滤 + 索引选型
python projects\phase2-agent-core\unit13-vectordb\vectordb_basics_new.py

# 演示2：清单 + 变更检测 + needs_rebuild
python projects\phase2-agent-core\unit13-vectordb\persistent_rag.py
```

**Linux 对应写法：**

```bash
cd ~/my-first-agent
source .venv-course/bin/activate
python projects/phase2-agent-core/unit13-vectordb/vectordb_basics_new.py
python projects/phase2-agent-core/unit13-vectordb/persistent_rag.py
```

---

## 9. 核心代码讲解

### 9.1 `metadata_filter_match()` — 手工实现 Chroma 风格的过滤器

```python
def metadata_filter_match(metadata: dict[str, object], expr: dict[str, object] | None) -> bool:
    if not expr:
        return True                         # 没有过滤条件 → 所有文档通过
    if "$and" in expr:
        return all(metadata_filter_match(metadata, item) for item in expr["$and"])  # 全部满足
    if "$or" in expr:
        return any(metadata_filter_match(metadata, item) for item in expr["$or"])   # 任一满足

    for key, expected in expr.items():
        value = metadata.get(key)
        if isinstance(expected, dict):      # 运算符形式：{"score": {"$gte": 90}}
            for operator, target in expected.items():
                if operator == "$eq" and value != target:    return False
                if operator == "$in" and value not in target: return False
                if operator == "$gte" and (value is None or value < target): return False
                if operator == "$lte" and (value is None or value > target): return False
        elif value != expected:             # 简写形式：{"topic": "rag"}
            return False
    return True
```

**这段代码做什么：** 实现了一个支持 `$and`/`$or`/`$eq`/`$in`/`$gte`/`$lte` 的递归过滤器，语法和 ChromaDB、MongoDB 完全一致。

**为什么要自己实现而不直接用 ChromaDB？**

让你先理解过滤器的内部逻辑，知道 `{"$and": [...]}` 合法、`{"$and": {...}}` 合法、`{"key": "value"}` 也合法——这样以后用真实向量库时，你知道为什么这样写而不是死记语法。

**支持的四种过滤语法：**

| 语法                                  | 含义               | 示例                        |
| ------------------------------------- | ------------------ | --------------------------- |
| `{"topic": "rag"}`                    | 字段等于值（简写） | topic 必须是 "rag"          |
| `{"score": {"$gte": 90}}`             | 字段 >= 值         | score 必须 >= 90            |
| `{"topic": {"$in": ["rag", "lcel"]}}` | 字段在列表中       | topic 是其中之一            |
| `{"$and": [filter1, filter2]}`        | 两个条件都满足     | 同时满足 filter1 和 filter2 |
| `{"$or": [filter1, filter2]}`         | 任一条件满足       | filter1 或 filter2 任一满足 |

**递归在哪？** `$and`/`$or` 里面的每个 item 又是一个完整的 filter expr，可以层层嵌套。

### 9.2 `apply_metadata_filter()` — 批量过滤

```python
def apply_metadata_filter(
    records: list[dict[str, object]],
    expr: dict[str, object] | None,
) -> list[dict[str, object]]:
    return [record for record in records if metadata_filter_match(record, expr)]
```

**这段代码做什么：** 对一个文档列表批量过滤，返回符合条件的子集。

**一句话：** 把"单条判断"的 `metadata_filter_match()` 包装成"批量过滤"。大多数向量数据库的 `.query(where={...})` 底层做的就是这件事——先检索 TopK 相似向量，再用 metadata filter 进一步筛选。

### 9.3 `choose_index_strategy()` — 索引选型决策树（返回 `IndexStrategyDecision`）

```python
@dataclass
class IndexStrategyDecision:
    engine: str
    reason: str
    doc_count: int
    update_frequency: str
    persistence_notes: str = ""

    def summary(self) -> str:
        return f"{self.engine} ({self.reason})"


def choose_index_strategy(doc_count: int, update_frequency: str) -> IndexStrategyDecision:
    if doc_count < 5_000:
        return IndexStrategyDecision(
            engine="InMemory/Chroma",
            reason="数据量小（<5k），优先简单、可调试",
            ...)
    if doc_count < 200_000:
        if update_frequency == "high":
            return IndexStrategyDecision(engine="ChromaDB", ...)
        return IndexStrategyDecision(engine="FAISS", ...)  # 低/中更新频率
    return IndexStrategyDecision(engine="FAISS/HNSW or Milvus", ...)  # ≥200k
```

**这段代码做什么：** 把"该用什么向量存储"的决策逻辑变成显式代码，而不是让你靠玄学拍脑袋。

**返回值是 dataclass（不是 dict）：** 可以用 `decision.engine`、`decision.reason` 访问，类型检查友好；`decision.summary()` 可生成简洁的单行说明。

**四档规则的背后逻辑：**

| 条件              | 推荐                 | 原因                                                   |
| ----------------- | -------------------- | ------------------------------------------------------ |
| < 5000 条         | InMemory/Chroma      | 数量小，内存放得下，Chroma 零配置最省事                |
| < 20万 + 频繁更新 | ChromaDB             | Chroma 的 upsert/delete 方便，FAISS 更新要重建索引     |
| < 20万 + 少更新   | FAISS                | FAISS 读取速度更快，数据量在内存范围内                 |
| > 20万            | FAISS/HNSW 或 Milvus | 大规模下内存搜索太慢，需要 ANN 索引；分布式需要 Milvus |

**为什么不是越高级越好？** Milvus 要单独部署数据库服务，配置复杂，本地学习完全没必要用。ChromaDB 一行代码 `chromadb.PersistentClient("./db")` 搞定。选型要匹配当前规模，不要过度工程化。

### 9.4 `build_source_manifest()` — 构建文档指纹清单

```python
def build_source_manifest(documents: list[dict[str, str]]) -> dict[str, str]:
    return {
        document["source"]: content_digest(document["content"])
        for document in documents
    }
```

**运行结果：**

```python
{
    "chroma-engineering.md": "2a228e321e10c2370f36fbde5f5a9f56...",
    "faiss-engineering.md":  "caacefe8da9252edf0e327b57cbda82f..."
}
```

**这段代码做什么：** 把每篇文档的内容压缩成一个 64 字符的 SHA256 哈希值，形成"指纹清单"。

**SHA256 是什么？** 把任意长度的文本变成固定 64 字符的"数字指纹"。内容一字不改，指纹不变；任何一个字符改变，指纹完全不同。这是做变更检测最便宜的方式——不需要保存文档全文，只需要保存指纹。

**类比：** 就像一个人的指纹（SHA256）可以唯一标识这个人（文档内容）。换了身体（内容改了），指纹也会不一样——当然这个类比夸张了一点，现实中指纹是身体的一部分，但你理解了意思就好。

### 9.5 `diff_manifests()` — 比对新旧清单发现变化（返回 `ManifestDiff`）

```python
@dataclass
class ManifestDiff:
    added: list[str]
    removed: list[str]
    changed: list[str]

    def has_changes(self) -> bool:
        return bool(self.added or self.removed or self.changed)

    def total_changes(self) -> int:
        return len(self.added) + len(self.removed) + len(self.changed)


def diff_manifests(
    previous: dict[str, str],
    current: dict[str, str],
) -> ManifestDiff:
    previous_keys = set(previous)
    current_keys = set(current)
    added   = sorted(current_keys - previous_keys)     # 新增的文件
    removed = sorted(previous_keys - current_keys)     # 删除的文件
    changed = sorted(
        key for key in previous_keys & current_keys    # 都有但哈希变了
        if previous[key] != current[key]
    )
    return ManifestDiff(added=added, removed=removed, changed=changed)
```

**这段代码做什么：** 把两份清单做集合运算，找出新增、删除、修改的文件名列表。

**返回值是 dataclass（不是 dict）：** 访问方式从 `diff["added"]` 改为 `diff.added`，并提供 `diff.has_changes()` 和 `diff.total_changes()` 便捷方法。`needs_rebuild()` 同时接受 `ManifestDiff` 和旧格式 dict（向后兼容）。

**核心集合运算：**

- `current - previous` = 当前有、之前没有 = **新增**
- `previous - current` = 之前有、当前没有 = **删除**
- 两者都有但哈希值不同 = **修改**（内容变了）

**为什么没有"移动文件"这个类型？** 文件重命名在这套逻辑里会显示为"删了旧名 + 加了新名"。这是有意设计——对索引来说，旧 ID 的向量需要删除，新 ID 的向量需要添加，本质上就是一删一增。

### 9.6 `needs_rebuild()` — 明确决策点（接受 dataclass 或 dict）

```python
def needs_rebuild(diff: ManifestDiff | dict[str, list[str]]) -> bool:
    if isinstance(diff, ManifestDiff):
        return diff.has_changes()
    # 向后兼容：dict 格式
    return any(diff.get(key) for key in ("added", "removed", "changed"))
```

**这段代码做什么：** 把"是否需要重建索引"的判断变成一个显式函数而非散落在代码各处的 if。

**为什么要把这个逻辑单独提出来？**

方便测试：能单独传 diff 结果进来验证逻辑，不需要真正有文件系统变化。

方便扩展：生产环境可能还要考虑"文档删除时只增量删除不全量重建"，只需要改这一个函数。

---

## 10. 关键数据 / 配置 / 输入输出讲解

### 10.1 `filter_cases.json` — metadata 过滤测试用例（16条）

扩展后共 **16 条**，每条带 `teaching_note` 说明测试意图：

```json
{
  "case_id": "fc01_simple_eq_match",
  "metadata": { "topic": "rag", "level": "phase2", "score": 92 },
  "filter": { "topic": { "$eq": "rag" } },
  "expected": true,
  "teaching_note": "$eq 精确匹配：topic='rag' 与 filter 一致，返回 True"
}
```

**16条用例覆盖的语法范围：**

| case_id 前缀 | 运算符              | 测试场景                               |
| ------------ | ------------------- | -------------------------------------- |
| fc01–fc02    | `$eq`               | 精确匹配命中 / 不命中                  |
| fc03         | 简写 `{key: value}` | 等价于 `{"$eq": value}`                |
| fc04–fc05    | `$in`               | 列表命中 / 不命中                      |
| fc06–fc07    | `$gte`              | 大于等于命中 / 不命中                  |
| fc08         | `$lte`              | 小于等于命中                           |
| fc09–fc10    | `$and`              | 全部满足 / 部分失败                    |
| fc11–fc13    | `$or`               | 第一条件满足 / 第二条件满足 / 全不满足 |
| fc14         | 缺失字段            | 字段不存在视为不匹配                   |
| fc15         | null filter         | 空过滤器始终返回 True                  |
| fc16         | `$and` 嵌套 `$or`   | 复合嵌套用例                           |

### 10.2 `strategy_cases.json` — 索引选型验证用例（7条）

```json
{
  "case_id": "strat01_tiny_low",
  "doc_count": 500,
  "update_frequency": "low",
  "expected_engine": "InMemory/Chroma",
  "teaching_note": "<5k 文档，数量小优先最简单方案"
}
```

覆盖：tiny-low / tiny-high / medium-high / medium-low / medium-medium / large-low / large-high 七种组合。

### 10.3 `manifest_cases.json` — 变更检测用例（6条）

```json
{
  "case_id": "man01_first_build",
  "previous": {},
  "current": { "a.md": "hash1", "b.md": "hash2" },
  "expected_needs_rebuild": true,
  "expected_added_count": 2,
  "expected_removed_count": 0,
  "expected_changed_count": 0,
  "teaching_note": "首次构建：所有文档都是 added"
}
```

覆盖：first_build / no_change / one_changed / new_doc_added / doc_removed / mixed_changes 六种场景。

### 10.2 source_docs 教学语料

| 文件                    | 主题            | 作用                       |
| ----------------------- | --------------- | -------------------------- |
| `chroma-engineering.md` | Chroma 适用场景 | 变更检测演示用的"真实文档" |
| `faiss-engineering.md`  | FAISS 适用场景  | 同上                       |

**文档非常短（各约100字）** 是故意的——让你能清楚看到 SHA256 哈希对应哪篇文档，便于理解清单机制。

---

## 11. 关键概念速览

| 概念                  | 一句大白话                             | 代码体现                                              | 最容易犯的错                            |
| --------------------- | -------------------------------------- | ----------------------------------------------------- | --------------------------------------- |
| **向量检索引擎**      | 快速找相似向量的算法（如 FAISS）       | `choose_index_strategy()` 里的 FAISS 选项             | 以为它等同于向量数据库                  |
| **向量数据库**        | 检索引擎 + 持久化 + metadata + CRUD    | 代码中的 Chroma/Milvus 概念                           | 以为所有向量库都一样                    |
| **Metadata 过滤**     | 先按标签删除不相关文档，再做相似度检索 | `metadata_filter_match()` / `apply_metadata_filter()` | 忘了过滤器会把正确答案过滤掉            |
| **Source Manifest**   | 每个文档的"指纹档案"，文件名→SHA256    | `build_source_manifest()`                             | 只存文件名不存哈希，检测不到内容变化    |
| **变更检测（diff）**  | 对比新旧 manifest，找出新增/删除/修改  | `diff_manifests()`                                    | 以为文档更新后索引自动同步              |
| **索引重建判断**      | 有任何差异就标记"需要重建"             | `needs_rebuild()`                                     | 每次都重建（浪费）或从不重建（过期）    |
| **SHA256**            | 把文本内容变成64字符指纹               | `content_digest()`                                    | 哈希相同 ≠ 内容一定相同（极小概率碰撞） |
| **ANN（近似最近邻）** | 牺牲一点精度换极大速度提升的检索算法   | `choose_index_strategy()` 大规模选择                  | 以为 ANN 和精确搜索结果完全一样         |

---

## 12. 为什么这么设计

### Q1：为什么要手工实现 `metadata_filter_match()` 而不直接用 ChromaDB？

先理解底层再用框架，遇到过滤结果不对时才能排查。如果从来只用 ChromaDB 的封装，当 metadata filter 过滤掉正确文档时，你不知道是 filter 写错了还是 ChromaDB 的 bug。

### Q2：`diff_manifests()` 的参数顺序 `(previous, current)` 反了会怎样？

```python
# ✅ 正确
diff = diff_manifests(previous_manifest, current_manifest)
# added = 当前新增的文件, removed = 之前有但现在没有的

# ❌ 反了，语义完全颠倒
diff = diff_manifests(current_manifest, previous_manifest)
# added 变成了"旧文档里有的", removed 变成了"当前还有的"
# needs_rebuild 可能仍然返回 True，但 diff 内容语义错误，后续增量操作会出错
```

### Q3：为什么 `choose_index_strategy()` 把阈值设在 5000 / 200000 这两个点？

- **5000 以下**：单次全量相似度计算（线性扫描）完全可以在 100ms 内完成，Chroma 内存模式够了。
- **200000 以上**：百万向量用 FAISS 的 `IndexFlatL2`（精确）仍可接受，但超过百亿就要 HNSW 或分布式（Milvus/Qdrant）。
- 这两个阈值是**经验值，不是金科玉律**。实际选型必须结合你的机器内存、延迟要求和更新频率实测。

### Q4：`needs_rebuild()` 为什么不做增量更新（只更新变化的部分）？

增量更新更高效，但更复杂：

- 删除一个向量后需要重新压缩 FAISS 索引（`remove_ids` 操作效率差）
- ChromaDB 支持增量 upsert 和 delete，不需要全量重建
- 本节先讲"检测是否需要重建"这个核心判断，增量更新属于进阶工程实践

---

## 13. 本地学习写法 vs Linux 生产写法

| 维度          | 本节学习版                       | 生产写法                                                      |
| ------------- | -------------------------------- | ------------------------------------------------------------- |
| metadata 过滤 | 自实现 `metadata_filter_match()` | ChromaDB: `collection.query(where={"topic": {"$eq": "rag"}})` |
| 向量存储      | 无（只演示概念）                 | `chromadb.PersistentClient("./chroma_db")`                    |
| manifest 存储 | Python dict（内存，重启丢失）    | JSON 文件持久化或 SQLite / Redis                              |
| 变更检测触发  | 手动模拟4个场景                  | 定时任务（cron）或文件监听（watchdog）                        |
| 索引重建      | `needs_rebuild()` 返回 bool      | 返回 True 后触发实际重建（`collection.delete/upsert`）        |

**生产最小实现（将本节概念接入 ChromaDB，使用新版 ManifestDiff API）：**

```python
import json, chromadb
from pathlib import Path
from unit13_shared import (
    build_source_manifest, diff_manifests, needs_rebuild,
    load_unit13_source_documents,
)

# 持久化初始化
client = chromadb.PersistentClient(path="./chroma_db")
collection = client.get_or_create_collection("my_docs")

# 保存 manifest 到磁盘
manifest_path = Path("./manifest.json")
previous = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}

# 读取当前文档
docs = load_unit13_source_documents("./source_docs")
current = build_source_manifest(docs)

# 变更检测（diff 是 ManifestDiff dataclass）
diff = diff_manifests(previous, current)
if needs_rebuild(diff):
    # 增量更新（注意：属性访问 diff.removed，而不是 dict 的 diff["removed"]）
    if diff.removed + diff.changed:
        collection.delete(ids=diff.removed + diff.changed)
    for doc in docs:
        if doc["source"] in diff.added + diff.changed:
            collection.upsert(
                ids=[doc["source"]],
                documents=[doc["content"]],
                # embeddings=[...],  # 实际用真实 Embedding
            )
    # 保存新 manifest
    manifest_path.write_text(json.dumps(current))
```

---

## 14. 一个最小可运行完整示例

下面这段代码演示了本节三个核心概念，可以直接复制粘贴到任何 Python 文件里运行：

```python
"""Unit 13 最小示例：metadata 过滤 + 变更检测，纯标准库，无需安装额外包。"""
import hashlib

# ── 1. SHA256 指纹 ───────────────────────────────────────────
def digest(text): return hashlib.sha256(text.encode()).hexdigest()

# ── 2. Metadata 过滤 ─────────────────────────────────────────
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

# ── 3. 变更检测 ──────────────────────────────────────────────
def build_manifest(docs): return {d["name"]: digest(d["content"]) for d in docs}
def diff(prev, curr):
    return {
        "added":   sorted(set(curr) - set(prev)),
        "removed": sorted(set(prev) - set(curr)),
        "changed": sorted(k for k in set(prev) & set(curr) if prev[k] != curr[k]),
    }
def needs_rebuild(d): return any(d[k] for k in ("added", "removed", "changed"))

# ── 演示 ─────────────────────────────────────────────────────
records = [
    {"name": "rag.md",   "topic": "rag",   "score": 92},
    {"name": "lcel.md",  "topic": "lcel",  "score": 80},
    {"name": "graph.md", "topic": "graph", "score": 70},
]
print("=== metadata 过滤 ===")
hits = [r for r in records if filter_match(r, {"score": {"$gte": 80}})]
print(f"score >= 80 的文档: {[r['name'] for r in hits]}")

print("\n=== 变更检测 ===")
docs_v1 = [{"name": "rag.md", "content": "version 1"}]
docs_v2 = [{"name": "rag.md", "content": "version 2"}, {"name": "new.md", "content": "new"}]
d = diff(build_manifest(docs_v1), build_manifest(docs_v2))
print(f"diff: {d}")
print(f"needs_rebuild: {needs_rebuild(d)}")
```

---

## 15. 新手检查清单

学完本节后，确认自己能回答：

- [ ] 向量检索引擎（FAISS）和向量数据库（ChromaDB）的核心区别是什么？
- [ ] Metadata 过滤的作用是什么？没有它会有什么问题？
- [ ] `$and` 和 `$or` 过滤语法各自的语义是什么？
- [ ] `build_source_manifest()` 存的是什么？为什么存哈希而不是文件名？
- [ ] `diff_manifests({}, current)` 的结果和 `diff_manifests(current, current)` 的结果分别是什么？
- [ ] `needs_rebuild()` 什么时候返回 False？返回 False 意味着什么？
- [ ] `choose_index_strategy()` 中，`doc_count=50000 + update_frequency="high"` 为什么推荐 ChromaDB 而非 FAISS？
- [ ] 如果 `diff_manifests()` 的参数顺序写反了，会发生什么？

---

## 16. 常见问题与排错指南

### Q: `ModuleNotFoundError: No module named 'shared'`

同 Unit 12——必须从项目根目录运行：

```powershell
# ❌ 错误
cd projects\phase2-agent-core\unit13-vectordb
python vectordb_basics_new.py

# ✅ 正确
cd C:\path\to\agent-foundry
python projects\phase2-agent-core\unit13-vectordb\vectordb_basics_new.py
```

### Q: filter_cases 里 `or_filter` 的 expected 是 True，怎么理解？

`or_filter` 的 metadata 是 `{"topic": "langgraph", "score": 70}`，过滤条件是 `{"$or": [{"topic": {"$eq": "rag"}}, {"score": {"$lte": 75}}]}`。

- `topic == "rag"` → False（topic 是 langgraph，不是 rag）
- `score <= 75` → True（score 是70，确实 <= 75）

因为是 `$or`，任一满足即可，所以整体结果是 **True**。✓

### Q: 为什么 `apply_metadata_filter` 演示里只命中了2条？

总共4条记录，`filter: {"topic": {"$eq": "rag"}}` 只有 `simple_eq` 和 `and_filter` 的 topic 是 "rag"，其他两条 topic 分别是 "langgraph" 和 "langchain"，不匹配。

### Q: RAG 系统文档更新后，我怎么知道什么时候需要重建索引？

使用本节的 manifest 机制：

```python
# 定期运行（或文件变更时触发）
current  = build_source_manifest(load_source_documents())
previous = load_saved_manifest()    # 从上次保存的 JSON 文件读取
diff     = diff_manifests(previous, current)
if needs_rebuild(diff):
    rebuild_index()
    save_manifest(current)
```

### 常见错误速查表

| 错误 / 现象                              | 原因                                      | 解决                                       |
| ---------------------------------------- | ----------------------------------------- | ------------------------------------------ |
| `ModuleNotFoundError: shared`            | 从错误目录运行                            | 从项目根目录运行                           |
| filter 过滤结果不对                      | `$and` / `$or` 语义写反                   | 检查 `$and` = 全部满足，`$or` = 任一满足   |
| `needs_rebuild` 总是 True                | 每次都传空 dict 作为 previous             | 把上次的 manifest 持久化存盘，下次读出来用 |
| `diff_manifests` 结果 added/removed 反了 | 参数顺序写反（current, previous）         | 确认顺序是 `(previous, current)`           |
| metadata 过滤把正确文档去掉了            | filter 条件写得太严（如 `$and` 条件过多） | 逐步拆解 filter，单独测试每个条件          |

---

## 17. 学完后的下一步学习路径

**Unit 13 解决了：** 检索系统工程化的三个核心机制（metadata 过滤 + 变更检测 + 索引选型）。

**但还有一件事没做：** 本节用的 `LocalEmbeddings`（词频余弦）还不是真实的语义向量化。Unit 13 演示了机制，但 data/source_docs 里的文档仍然用 `shared/local_embeddings.py` 做词频检索。

**Unit 14（RAG Agent）引入的新能力：**

| 新能力              | 解决的问题                 |
| ------------------- | -------------------------- |
| 真实 Embedding 模型 | 语义检索，同义词能找到     |
| ChromaDB 持久化存储 | 重启后索引仍在             |
| LangGraph 路由节点  | Agent 动态决定"要不要检索" |
| 检索失败兜底        | 检索结果为空时怎么办       |

**学完 Unit 13 你已经能：**

- ✅ 说清楚 FAISS（引擎）和 ChromaDB（数据库）的区别
- ✅ 手写 `$and`/`$or`/`$gte`/`$in` 的 metadata filter
- ✅ 用 SHA256 manifest 机制检测文档变化、决定是否重建索引
- ✅ 根据数据量和更新频率选择合适的索引策略
- ✅ 知道 Unit 12 的"内存 RAG"如何演进到持久化、可维护的生产系统

**下一步：** [Unit 14 — RAG Agent](unit14-rag-agent.md)（把本节的索引工程化和 LangGraph 结合，让 Agent 智能决策何时检索）
