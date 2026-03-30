# Assistant Runtime

`Unit 5` 的核心不是某个具体工具，而是 assistant runtime 这套状态转换。

## 1. 最小状态机

一个最小可运行的智能助手，至少要经历下面四个状态：

```text
user input
  -> assistant decides
  -> tool result
  -> assistant final answer
```

翻译成 `messages` 更精确：

```text
user
assistant(tool_calls)
tool
assistant
```

如果你把这四步拆不清，后面不管是 LangGraph 还是自研 Agent，都只会停留在“能跑但讲不明白”。

## 2. Streaming 和 Tool Calls 为什么要分开

在 streaming 模式下：

- `delta.content` 是给用户看的文本流
- `delta.tool_calls` 是给运行时消费的协议流

这两类数据虽然都从同一个 API stream 里来，但职责完全不同。

工程上必须这样处理：

1. `content` 直接打印
2. `tool_calls` 先缓存
3. 流结束后再看 `finish_reason`
4. 只有 `finish_reason == "tool_calls"` 时才执行工具

否则你会在参数还没拼完整时就提前执行工具。

## 3. 为什么 `assistant/tool_calls` 不能省略

很多新手会误以为：

- 反正我已经知道要调用哪个工具了
- 直接执行工具，然后把结果塞回去不就行了

这在协议上是错误的。

`assistant/tool_calls` 这条消息不是装饰，它在账本里声明了：

- 哪个工具被调用了
- 每个工具调用的 `tool_call_id` 是什么
- 这些调用属于哪一轮 assistant 决策

后面的 `role=tool` 消息，只是在逐条结算这个账本。

## 4. 为什么要把协议函数抽成纯函数

在教学和工程上，这一步都很关键。

如果你把下面这些逻辑直接写死在 `assistant.py` 里：

- tool-call buffer 拼接
- 参数 JSON 解析
- session payload 构造
- 会话统计口径

会立刻出现两个问题：

1. 无法做稳定的离线测试
2. 文档描述很快和实现漂移

所以 Unit 5 把这些逻辑统一放进 `unit5_shared.py`，让 runtime 保持“调度层”，让纯函数层负责“协议层”。

## 5. 用户可见消息 vs 协议层消息

这是课程里最值得讲清楚的一层区别。

用户可见消息：

- `user`
- 有正文的 `assistant`

协议层消息：

- `assistant(tool_calls)`
- `tool`

为什么要区分？

因为两者服务的目标不同：

- 可见消息用于历史预览、会话导出、用户理解
- 协议层消息用于下一轮模型推理、审计和调试

如果你把这两类消息混在一起输出给新手，他们通常会先被协议细节淹没，反而抓不住主线。

## 6. 生产视角下至少要补的东西

课程版 runtime 解决的是核心机制，不是完整生产方案。

上线时至少还要再补：

- 请求级日志和 trace id
- 工具超时与重试
- 工具白名单和权限控制
- session_id 维度的持久化存储
- 更完整的错误分类
- 针对 streaming 中断的恢复策略

所以正确的理解是：

`Unit 5` 交付的是最小可讲清的 runtime 骨架，而不是最终生产成品。
