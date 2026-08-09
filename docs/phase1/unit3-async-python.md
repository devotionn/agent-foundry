# Phase 1 / Unit 3 - Python 异步编程实战

**阶段**：Phase 1 重建基础  
**项目代码**：[phase1-foundations/unit3-async-python](../../projects/phase1-foundations/unit3-async-python/)  
**前置单元**：[Unit 1 - LLM API 基础](unit1-llm-api.md)、[Unit 2 - Prompt Engineering](unit2-prompt-engineering.md)

> **本单元目标**  
> 不是背出 `async` / `await` 的语法，而是建立一个能直接迁移到真实 Agent 项目的心智模型：  
> **LLM 调用大多数时候慢，不是因为模型在“计算”，而是因为程序在等网络。**  
> `asyncio` 的价值，就是把这些等待时间重叠起来，同时用超时、流控、容错把系统稳住。

---

## 1. 这次优化了什么

这版 `unit3` 不只是补文案，而是把教学骨架和代码结构一起重做了：

- 把纯逻辑抽到 `unit3_shared.py`，让“异步控制逻辑”和“真实网络请求”分层。
- 把示例数据和控制参数放进 `data/async_cases.json`，避免代码里到处散落魔法值。
- 给 `async_basics.py` 加了更明确的 API Key 校验和更稳定的共享 `Semaphore` 用法。
- 新增离线测试，覆盖速度计算、批量轮次估算、批量状态格式化、超时/异常降级路径。
- 文档和知识库改成“代码实现 -> 数据流 -> 测试验证 -> 排错方法”这一条主线。

如果你是零基础，这些改动的价值很直接：你看到的不再是一段“能跑”的示例，而是一套“能解释、能测试、能复用”的异步单元。

---

## 2. 先建立正确认知

### 2.1 什么叫“异步更快”

异步不等于 CPU 更强，也不等于真的多核并行。  
它真正做的是：**一个请求在等网络时，事件循环去推进别的请求。**

看一个最小心智模型：

```text
同步串行：
  请求A 等待服务器 -> 收到响应 -> 请求B -> 请求C
  总耗时 ~= A等待 + B等待 + C等待

异步并发：
  请求A、B、C 先一起发出去
  事件循环在它们等待响应时来回切换
  总耗时 ~= 最慢那个请求的等待时间
```

这就是为什么 LLM、数据库、HTTP API、文件下载这类 **IO 密集型** 任务很适合 `asyncio`。

### 2.2 什么场景不适合

如果你的代码主要时间花在本地 CPU 计算，比如：

- 大规模矩阵运算
- 图像处理
- 视频转码
- 密集的文本解析和压缩

那 `asyncio` 不会让它本身更快。此时更应该考虑：

- `multiprocessing`
- C/C++ 扩展
- NumPy / PyTorch / Rust 等底层加速

一句话记住：

> **IO 等待重叠，用 async；CPU 计算加速，用多进程或原生库。**

---

## 3. 项目结构和每个文件的职责

现在的 `unit3` 结构是：

```text
projects/phase1-foundations/unit3-async-python/
├─ async_basics.py
├─ unit3_shared.py
└─ data/
   └─ async_cases.json
```

对应职责：

- `async_basics.py`
  负责真实演示，里面有 `AsyncOpenAI`、`asyncio.gather()`、`asyncio.wait_for()`、流式输出、批量摘要。
- `unit3_shared.py`
  负责纯逻辑和教学辅助函数，不触网，适合做离线测试。
- `data/async_cases.json`
  负责案例文本、并发参数、超时参数、教学提示语。
- `tests/phase1/test_phase1_foundations_offline.py`
  负责离线验证 `unit3` 的关键逻辑，不依赖真实 API。
- `tests/phase1/data/foundations_fixtures.json`
  负责给测试提供固定输入，确保测试稳定可复现。

这套拆法很重要，因为它对应了真实工程里最常见的三层：

1. **控制层**：什么时候并发、什么时候限流、什么时候超时。
2. **调用层**：真正发请求到模型服务。
3. **数据层**：演示文本、配置参数、测试夹具。

---

## 4. 先看 4 条最关键的数据流

### 4.1 数据流 1：同步串行 vs 异步并发

入口函数：`demo_sync_vs_async()`

```text
season_prompts
   -> sync_call() 逐个调用
   -> 记录 sync_time

season_prompts
   -> asyncio.gather(async_call(...)) 并发调用
   -> 记录 async_time

sync_time + async_time
   -> compute_speedup()
   -> 输出速度对比
```

你真正该看到的不是“异步快了几倍”，而是：

- 同步：每次都阻塞在网络上。
- 异步：等待 A 的时候，程序已经把 B、C、D 也发出去了。
- `compute_speedup()` 被单独抽出来，意味着“比较速度”这件事是可测试的，而不是只藏在打印逻辑里。

### 4.2 数据流 2：`gather` 为什么能保序

入口函数：`demo_gather_and_order()`

```text
gather_questions
   -> fetch_answer(question1)
   -> fetch_answer(question2)
   -> fetch_answer(question3)
   -> asyncio.gather(...)
   -> [result1, result2, result3]
```

关键点：

- 任务完成顺序可能是 2、1、3。
- 但 `gather` 返回结果的顺序还是 1、2、3。
- 这对批量任务非常关键，因为你通常需要把“第 N 个输入”和“第 N 个输出”稳定对应起来。

### 4.3 数据流 3：为什么 `Semaphore` 一定要共享

当前实现里，`async_call(prompt, sem)` 强制要求外部传入 `sem`。这是本次重构里最重要的代码修正之一。

错误认知是：

```python
# 错误思路：每个请求自己创建一个 Semaphore
async def async_call(prompt, sem=None):
    async with (sem or asyncio.Semaphore(10)):
        ...
```

这看起来像是“默认限制 10 并发”，实际不是。  
因为如果每个请求都新建一个 `Semaphore(10)`，那它们彼此根本不共享，等于没有真正限流。

正确认知是：

```python
sem = asyncio.Semaphore(3)
await asyncio.gather(*[async_call(prompt, sem) for prompt in prompts])
```

这时所有任务进入的是**同一个闸门**，并发上限才真的存在。

### 4.4 数据流 4：批量容错和超时降级

入口函数：`demo_batch_with_error_handling()`

```text
batch_tasks
   -> safe_llm_call(task, sem, timeout)
   -> asyncio.wait_for(async_call(...), timeout)
   -> 成功 / 超时 / 异常
   -> format_batch_result()
   -> 输出稳定日志
```

这里你要学到的不是“怎么写一层 try/except”，而是：

- `asyncio.wait_for()` 负责控制单请求最长等待时间。
- `safe_llm_call()` 把底层异常转成可读的降级文本，避免整批任务直接崩掉。
- `format_batch_result()` 把日志标准化，方便后续排查和自动测试。

这三步加在一起，才接近真实生产代码。

---

## 5. 运行前准备

### 5.1 Windows 本地运行

在仓库根目录打开 PowerShell：

```powershell
cd C:\path\to\agent-foundry
.venv-course\Scripts\Activate.ps1
```

确认环境变量能读到：

```powershell
python -c "from dotenv import load_dotenv; load_dotenv(); import os; print(bool(os.getenv('DASHSCOPE_API_KEY'))); print(os.getenv('DEFAULT_MODEL', 'qwen-plus'))"
```

应该看到：

```text
True
qwen-plus
```

如果第一行是 `False`，先别跑代码，优先检查 `.env`。

### 5.2 最小运行命令

```powershell
python projects\phase1-foundations\unit3-async-python\async_basics.py
```

它会依次演示：

1. 同步 vs 异步速度对比
2. `gather` 并发和结果保序
3. 流式输出
4. 带超时保护的批量调用
5. 多风格并发摘要

---

## 6. 代码里最值得你反复看的函数

### 6.1 `load_async_cases()`

位置：`unit3_shared.py`

它不只是读取 JSON，还顺手做了数据校验：

- 必须有 `season_prompts`
- 必须有 `demo_settings`
- `streaming_case` 必须包含 `system_prompt` 和 `user_prompt`
- `production_checklist` 不能是空的

这一步的教学价值是：

> 示例数据不该只是“拿来用”，而应该先验证它是不是满足当前单元的契约。

### 6.2 `estimate_batch_rounds()`

位置：`unit3_shared.py`

它回答的是一个很多新手其实没想清楚的问题：

> 7 个任务，`Semaphore(3)`，至少要分几轮才能全部进到 API 调用区？

答案是 3 轮。  
这个函数看起来简单，但它把“限流到底在控制什么”讲清楚了，所以非常适合单独测试。

### 6.3 `safe_llm_call()`

位置：`async_basics.py`

```python
async def safe_llm_call(prompt: str, sem: asyncio.Semaphore, timeout: float = 15.0) -> str:
    try:
        result = await asyncio.wait_for(async_call(prompt, sem), timeout=timeout)
        return result
    except asyncio.TimeoutError:
        return f"[超时：{timeout}s 内未响应]"
    except Exception as error:
        return f"[错误：{type(error).__name__}: {str(error)[:80]}]"
```

它的设计意图很明确：

- 把不可控的外部请求包起来。
- 保证调用者拿到的是“可处理结果”，而不是随机炸掉的异常。
- 给上层一个统一的降级格式。

这就是为什么测试里专门覆盖了：

- 正常返回
- 超时返回
- 异常返回

### 6.4 `format_batch_result()`

位置：`unit3_shared.py`

这个函数不是“为了好看”，而是为了把日志格式做成稳定协议：

- `[OK]`：正常成功
- `[WARN]`：有降级，比如超时或错误文本
- `[ERR]`：直接拿到了异常对象

等你后面做 Agent 调度、批量评测、异步工作流时，这种“日志先规范化”的习惯会非常有用。

---

## 7. 为什么要把数据放进 `async_cases.json`

这次重构后，`async_cases.json` 不再只是放几条 prompt，而是放三类信息：

### 7.1 演示输入

比如：

- `season_prompts`
- `gather_questions`
- `batch_tasks`
- `summary_article`
- `summary_styles`

### 7.2 控制参数

比如：

- `sync_vs_async_concurrency`
- `main_concurrency`
- `batch_timeout_seconds`

### 7.3 教学说明

比如：

- `core_goal`
- `gather_order_rule`
- `semaphore_reason`
- `production_checklist`

这意味着：

- 课程代码不用埋一堆魔法数字。
- 文档可以直接围绕这些配置解释系统行为。
- 测试也能验证数据结构有没有被破坏。

这才是“课程工程化”的起点。

---

## 8. 离线测试现在在测什么

运行命令：

```powershell
python -m unittest discover -s tests/phase1 -p test_phase1_foundations_offline.py -v
```

Unit 3 相关测试当前覆盖：

- `compute_speedup()` 的正常和除零场景
- `load_async_cases()` 的基本结构
- `estimate_batch_rounds()` 的轮次估算
- `build_summary_messages()` 的消息构造
- `format_batch_result()` 的状态分类
- `validate_async_cases()` 的缺字段报错
- `safe_llm_call()` 的正常、超时、异常三条路径

这组测试有两个教学价值：

1. 它证明“异步教程”也可以做离线验证，不必所有东西都依赖真实 API。  
2. 它迫使我们把真正关键的控制逻辑抽成可测试函数，而不是全部塞进打印和网络调用里。

---

## 9. 新手最容易踩的坑

### 坑 1：把 `Semaphore` 放到模块顶层

如果你写：

```python
SEM = asyncio.Semaphore(3)
```

它可能在多次 `asyncio.run()` 或不同事件循环之间出问题。  
这类同步原语应该在主协程里创建，再传给下游函数。

### 坑 2：每个请求自己 new 一个 `Semaphore`

这次重构已经把这个坑直接修掉了。  
如果每个请求都新建信号量，实际上就没有共享流控。

### 坑 3：在协程里做阻塞操作

比如：

```python
time.sleep(2)
requests.get(url)
```

这会把整个事件循环卡住。协程里应该优先使用：

- `await asyncio.sleep(...)`
- 异步 HTTP 客户端
- `AsyncOpenAI`

### 坑 4：觉得 `return_exceptions=True` 就等于做好容错了

不是。  
它只是保证 `gather()` 不会因为一个任务抛错就把整批直接打断。真正的容错还要包括：

- 单请求超时
- 异常文本可读
- 状态分类清晰
- 日志里能定位是哪一个任务出的问题

---

## 10. 本单元真正想让你学会什么

学完 `unit3` 后，你至少应该能回答下面这些问题：

1. 为什么 LLM 调用适合用 `asyncio`？
2. 为什么 `gather()` 返回顺序和完成顺序不一定一样？
3. 为什么 `Semaphore` 必须共享而不是每次新建？
4. 为什么 `safe_llm_call()` 要把异常转成可读结果？
5. 为什么要把配置和案例放进 JSON，而不是写死在代码里？
6. 为什么异步单元也值得做离线测试？

如果这些问题你都能用自己的话讲清楚，那你就不只是“看过异步代码”，而是真的入门了。

---

## 11. 下一步怎么学

推荐顺序：

1. 先自己跑一遍 `async_basics.py`，观察控制台输出顺序。
2. 再读 `unit3_shared.py`，搞清楚哪些逻辑是纯函数。
3. 然后跑离线测试，看看测试到底在保护什么契约。
4. 最后进入 Unit 4，把这种“控制层 + 调用层 + 数据层”的思路迁移到工具调用场景。

如果你继续往 Agent 系统走，`unit3` 的价值会在后面越来越明显，因为几乎所有真实 Agent 平台都会遇到：

- 批量工具调用
- 并发检索
- 超时保护
- 局部失败降级
- 流式输出

这些，本质上都是这里的延伸。
