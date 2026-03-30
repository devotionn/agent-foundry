# AI 工程师面试题库

## LangChain

- LCEL 的 | 管道符底层是什么原理？Runnable 接口定义了哪些方法？
- RunnableWithMessageHistory 和手动维护 history 有什么区别？什么场景用哪个？
- OutputParser 解析失败时应该怎么处理？有哪些容错策略？

## LangGraph

- create_react_agent 和手写 StateGraph 的适用场景各是什么？
- LangGraph 的 MemorySaver 和 SqliteSaver 有什么区别？生产中用哪个？
- 如何在 LangGraph 中实现并发调用多个工具后合并结果？
- 条件边 add_conditional_edges 和普通 add_edge 的区别？

## RAG

- chunk_size 和 chunk_overlap 如何影响 RAG 质量？你会怎么调优？
- MMR 检索和普通相似度检索的区别？MMR 适合什么场景？
- CRAG（自我纠错 RAG）的核心思路是什么？和普通 RAG 相比多了哪些步骤？
- 如何评估一个 RAG 系统的质量？有哪些量化指标？

## 向量数据库

- FAISS 的 IndexFlatL2、IndexIVFFlat、IndexHNSWFlat 分别适合什么规模？
- ChromaDB 的元数据过滤语法是什么？$and/$or 如何组合？
- 向量数据库和传统关系数据库的本质区别是什么？

## Python 异步

- asyncio.gather 和 asyncio.wait 有什么区别？分别用在什么场景？
- 如何用 asyncio.Semaphore 限制并发 API 调用数量？
- Python 的 GIL 对 asyncio 有影响吗？CPU 密集型任务该用什么？

## 系统设计

- 设计一个支持 10 万用户的企业知识库问答系统，架构是什么？
- RAG 系统出现幻觉，你会从哪些维度排查？
- 如何给 RAG Agent 加上权限控制，防止用户越权访问文档？

