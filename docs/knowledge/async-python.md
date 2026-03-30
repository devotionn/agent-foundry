# Python 异步编程完全指南

> 关联单元：[Phase 1 / Unit 3 - Python 异步编程实战](../phase1/unit3-async-python.md)

---

## 1. 先把并发模型分清楚

Python 里常见的三种并发方案：

| 方案 | 本质 | 最适合的场景 | 典型模块 |
| --- | --- | --- | --- |
| 多线程 | 操作系统抢占调度 | 少量 IO 任务 | `threading` |
| 异步协程 | 主动让出控制权 | 大量 IO 任务 | `asyncio` |
| 多进程 | 真正多核并行 | CPU 密集型任务 | `multiprocessing` |

如果你的任务大部分时间在等：

- HTTP 请求
- 数据库响应
- 文件读写
- LLM 返回

那优先考虑 `asyncio`。

如果你的任务大部分时间花在算：

- 图像处理
- 模型推理
- 数值计算
- 压缩/解压

那优先考虑多进程或原生计算库。

---

## 2. 事件循环到底在干什么

`asyncio` 的核心不是语法，而是事件循环（Event Loop）。

可以把它理解成一个调度中心：

```text
事件循环：
- 看哪些任务现在可以继续执行
- 让它们跑到下一个 await
- 某个任务开始等网络时，先挂起它
- 去推进别的就绪任务
- 哪个网络请求先回来，就先恢复哪个任务
```

所以 `await` 的真正含义不是“神奇提速”，而是：

> 我这里要等外部结果了，先把执行权还给事件循环。

---

## 3. `async` / `await` 的最低限度理解

### 3.1 协程函数

```python
async def fetch_data():
    return "ok"
```

调用它不会立刻执行，而是得到一个协程对象。

### 3.2 真正执行要靠 `await`

```python
result = await fetch_data()
```

只有 `await` 之后，这个协程才会被事件循环推进。

### 3.3 什么地方能写 `await`

只能在：

- `async def` 里面
- 或者交给 `asyncio.run()` 作为异步入口

最常见写法：

```python
async def main():
    result = await fetch_data()

asyncio.run(main())
```

---

## 4. `gather()` 解决的到底是什么问题

`asyncio.gather()` 用来并发等待多个协程完成。

```python
results = await asyncio.gather(
    task_a(),
    task_b(),
    task_c(),
)
```

它有两个非常重要的性质：

- 会并发推进多个任务。
- 返回结果的顺序，和传入顺序一致。

这很适合：

- 一次并发请求多个 LLM prompt
- 并发请求多个检索源
- 并发处理一批文档

但要注意：

> 完成顺序可能乱，返回顺序不乱。

这就是 Unit 3 里 `demo_gather_and_order()` 想让你真正看懂的点。

---

## 5. 为什么 `Semaphore` 是生产必备

很多教程一讲异步，就只演示“尽量多并发”。这对真实系统是不够的。

因为真实系统还要考虑：

- API 配额限制
- 上游速率限制
- 单机资源占用
- 日志可读性
- 重试风暴

`Semaphore` 的作用就是给并发加闸门：

```python
sem = asyncio.Semaphore(3)

async def llm_call(prompt: str):
    async with sem:
        return await client.chat.completions.create(...)
```

这表示：

- 可以创建很多任务
- 但任意时刻只有 3 个任务能真正进入 API 调用区

### 一个经常被忽略的关键点

`Semaphore` 必须是**共享对象**。  
如果你每次请求都自己创建一个新的 `Semaphore(3)`，那这些信号量彼此独立，限流就形同虚设。

这也是 Unit 3 重构里专门修正的地方。

---

## 6. `wait_for()` 为什么比“裸调用”更安全

外部请求永远可能卡住，所以生产里不要直接：

```python
result = await async_call(prompt, sem)
```

更稳的做法：

```python
result = await asyncio.wait_for(async_call(prompt, sem), timeout=15.0)
```

这样做的好处：

- 单个请求卡住时，不会无限期拖住整批任务。
- 你可以明确做降级，比如返回 `[超时]`。
- 上层日志能更快定位问题是“网络太慢”还是“代码异常”。

---

## 7. 流式输出和普通异步请求有什么不同

普通请求：

```python
resp = await client.chat.completions.create(...)
text = resp.choices[0].message.content
```

流式请求：

```python
stream = await client.chat.completions.create(..., stream=True)
async for chunk in stream:
    ...
```

区别在于：

- 普通请求：等完整结果返回后一次性处理。
- 流式请求：模型边生成，你边接收、边显示。

这对 Agent 产品非常重要，因为它决定了：

- 用户是否能看到“打字机效果”
- 页面是否能更早给到反馈
- 长回答是否能更平滑地呈现

---

## 8. 异步里最容易踩的 5 个坑

### 坑 1：协程里混入阻塞代码

```python
time.sleep(2)
requests.get(url)
```

这会卡住整个事件循环。  
在协程里优先使用异步版本的等待和客户端。

### 坑 2：忘记 `await`

```python
result = fetch_data()  # 错误：这里只是拿到了协程对象
```

你需要：

```python
result = await fetch_data()
```

### 坑 3：把同步原语放到错误的生命周期里

像 `Semaphore` 这类对象，应该在主协程里创建，再向下传。

### 坑 4：以为“开更多并发”总是更快

不是。  
过大的并发可能触发限流、增加失败率、让日志更难读。

### 坑 5：把异常直接往上抛，导致整批任务中断

如果你做批量处理，更稳的模式通常是：

- 单请求有超时
- 单请求异常转成可读结果
- 整批收集结果时允许部分失败
- 再统一做状态归类

---

## 9. LLM 场景下的推荐写法

一个比较稳的套路是：

1. 用共享 `Semaphore` 控并发。
2. 用 `wait_for()` 控单请求超时。
3. 用包装函数把异常转成统一降级文本。
4. 用 `gather()` 批量并发收集结果。
5. 用统一格式输出日志，方便后续分析。

这正是 Unit 3 现在的结构：

- `async_basics.py` 负责真实异步演示。
- `unit3_shared.py` 负责纯逻辑、状态格式化、配置校验。
- 测试只测纯逻辑和降级路径，不依赖真实网络。

这个拆法非常适合后续迁移到：

- RAG 检索并发
- Agent 工具并发调用
- LangGraph 节点超时控制
- CrewAI / AutoGen 批量任务编排

---

## 10. Jupyter 和脚本环境的区别

在普通脚本里：

```python
asyncio.run(main())
```

通常没问题。

在 Jupyter Notebook 里，经常已经有一个运行中的事件循环。此时再调 `asyncio.run()` 可能报错。  
Notebook 里常见做法是：

```python
await main()
```

所以你要分清：

- **脚本模式**：`asyncio.run(main())`
- **Notebook 模式**：直接 `await main()`

---

## 11. 为什么要把异步单元做成可离线测试

很多人一看到异步代码，就默认“这东西只能连真 API 才能测”。这是工程思维不够成熟的表现。

正确做法是把系统拆成两层：

- 纯控制逻辑：可离线测试
- 真实网络调用：在线验证

在 Unit 3 里，可离线测试的部分包括：

- 速度计算
- 批量轮次估算
- 消息构造
- 数据契约校验
- 超时和异常路径
- 批量状态格式化

这样你就能把“网络是否可用”和“控制逻辑是否正确”分开判断。

---

## 12. 一个面向生产的最小检查清单

如果你把异步调用写进真实 Agent 系统，至少检查这几项：

- 是否给每个外部请求加了超时。
- 是否限制了最大并发数。
- 是否允许批量任务局部失败。
- 是否把日志做成统一格式。
- 是否把配置参数外置，而不是写死在代码里。
- 是否给纯逻辑补了离线测试。

满足这 6 条，你的异步代码才算开始具备工程质量。

---

## 13. 最后一句话总结

异步编程最容易被误解成“背语法题”。  
但在真实 AI 系统里，它其实是在解决一个非常朴素的问题：

> **外部调用很慢，系统不能傻等。**

你学 `asyncio`，本质上是在学：

- 如何让等待时间重叠
- 如何让批量任务更快
- 如何让系统在超时和异常下仍然可控
- 如何把这些控制逻辑做成可测试、可解释、可扩展的代码

这才是 Unit 3 最重要的价值。
