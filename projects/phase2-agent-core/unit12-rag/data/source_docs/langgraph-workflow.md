# LangGraph 状态工作流

LangGraph 解决的是"流程不是一条直线"这个问题：当你需要条件分支、循环推理、跨轮状态管理时，手写 while True + if/else 会越来越难维护，LangGraph 把这些变成可维护的有向状态图。

## 四个核心概念

1. State（状态账本）：整个图共享的数据快照，所有节点读写的来源
2. Node（处理节点）：读取 State、做一步处理、返回 delta（变化量，而非完整 State）
3. Edge（有向边）：固定的"下一步去哪"，由图的结构决定
4. Router（条件路由）：根据当前 State 动态决定下一步走哪个分支

## Reducer 机制

Graph 把 Node 返回的 delta 合并进旧 State，合并规则叫 Reducer。最常见的是 messages 字段用追加策略（operator.add），其他字段用覆盖策略（last-write-wins）。

## 记忆与线程

MemorySaver（内存检查点）让同一个 thread_id 的多次调用共享 State，实现多轮记忆。不同 thread_id 的调用完全隔离。生产环境换用 SqliteSaver 或 PostgresSaver 实现跨进程持久化。

## 适用场景

当工作流需要工具调用循环、人工审核节点、多 Agent 协作或复杂条件分支时，选 LangGraph。固定线性链路用 LCEL 即可。LangGraph 的 Node 内部可以直接调用 LCEL 链。
