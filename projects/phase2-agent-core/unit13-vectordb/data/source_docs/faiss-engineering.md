# FAISS 工程化要点

FAISS（Facebook AI Similarity Search）是向量检索引擎，不是完整的向量数据库。

## 引擎 vs 数据库

FAISS 是引擎：它专门解决"如何快速查找最相似向量"这一个问题。
它不替你管理持久化、metadata、增删改查。

## 三种主要索引类型

1. IndexFlatL2：暴力穷举索引，精确但慢
2. IndexIVFFlat：将向量分群，假设相似向量在相同群组，百万尺度下速度提升 10-100x
3. IndexHNSW：居间图近似最近邻，天花板较高但查询最快

## 必须自己解决的问题

- 持久化：需要手动调用 faiss.write_index() / read_index()
- metadata 过滤：需自己建立并维护一个并行的 id-to-metadata 知识库
- 增量写入：通常需要建立定期全量重建策略

## 何时选 FAISS

- 文档量 5000 到 20 万之间、以读为主、写入少的场景
- 需要极致的检索速度（比 ChromaDB 快 3-5 倍）
- 已有 embedding 模型，只需要一层快速检索层

## 为什么它适合讲 engine vs database 的区别

FAISS 是第一个这个区别的典型案例：它只做一件事，但极致。学习者通过 FAISS 可以清楚地看到：持久化、过滤、生命周期管理都是需要额外工程师工作的。
