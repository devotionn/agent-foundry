# LangChain LCEL（管道表达式语言）

LCEL（LangChain Expression Language）的核心不是"会写 `|` 符号"，而是把 Phase 1 里分散的三段逻辑统一成一条可组合的链路。

## 三个核心阶段

1. PromptTemplate（提示模板）：把变量填进模板，生成完整的 Prompt 字符串；Phase 1 里手写的 f-string 就是它的简化版
2. ChatModel（模型调用）：把 Prompt 发给 LLM，接收回复；Phase 1 里手写的 call_llm() 就是它的等价物
3. OutputParser（输出解析）：把模型返回的字符串解析成结构化数据；Phase 1 里手写的 parse_response() 就是它的等价物

## 为什么用管道表达式

LCEL 链写法是 `chain = prompt | model | parser`，然后用 `chain.invoke(inputs)` 运行整条链。相比手写多步函数调用，LCEL 的每个组件都是可替换的 Runnable，错误发生在哪个阶段一眼可见，流式输出和批量处理都自动支持。

## 适用场景

LCEL 最适合固定线性链路：PromptTemplate → ChatModel → OutputParser。如果需要条件分支、循环调用或跨轮状态管理，应该换用 LangGraph。LCEL 的每个组件都可以直接用在 LangGraph 的节点内部。
