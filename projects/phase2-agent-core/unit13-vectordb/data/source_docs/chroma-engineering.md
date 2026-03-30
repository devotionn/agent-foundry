# ChromaDB 工程化要点

ChromaDB 是一个离线可用、自带持久化的向量数据库，适合教学和中小规模生产环境。

## 主要特性

1. PersistentClient：数据保存到本地目录，重启进程后数据不丢失
2. metadata 过滤：query 时支持 where={'field': {'$eq': 'value'}}，突破全库搜索限制
3. upsert API：支持增量写入，无需重建整个索引
4. collection 隔离：不同知识库用独立 collection_name 隔离

## 为什么适合模型原型和教学

Chroma 的接入门槛最低：只需 pip install chromadb，无需连接远程服务。
这让学习者能专注于理解持久化和 metadata 过滤的概念，而不是被环境配置阻断。

## 持久化的后果

工程化 RAG 的分水岭就是持久化。一个具备持久化索引的系统：

- 重启不需要重新切块和向量化
- 可以存储十万篇文档的展开切块
- 通过 manifest diff 判断是否需要 upsert

## 生产升级路径

当文档超过 20 万条时，建议迁移到 Qdrant 或 Milvus 分布式部署。ChromaDB 的单节点架构在更高并发检索时会遇到性能瓶颈。
