# 可观测性与离线评测

> **对应课程**：Phase 1 / Unit 8  
> **知识层级**：原理性知识（不绑定具体实现，可迁移到 LangSmith / Prometheus / CI eval pipeline）

---

## 1. 问题的起点：为什么 Agent 项目最大的问题往往不是直接报错

传统后端服务出了问题通常会有明确的错误日志：HTTP 500、数据库连接失败、内存溢出。
但 AI Agent 项目的典型问题是**静默退化**：

- 模型换了版本，某类回答变差了，但程序没有报错
- 改了 System Prompt，一些使用场景意外变好，另一些变坏
- 网络偶尔不稳定，请求需要多次重试，但"最终成功了"所以没有任何告警

这类问题的共同特点：**代码逻辑是正确的，但系统行为已经偏移了**。

没有 observability，这种偏移是不可发现的。
没有 eval，偏移的方向（好转还是恶化）是不可量化的。

---

## 2. 什么是 Trace，什么是 Report

理解 observability 最关键的认知：**trace 和 report 是两种完全不同的工具，服务两种不同的需求**。

### Trace（事件流）

**目的**：记录单次行为的完整过程，供事后复盘。

```
一次请求的 trace event 序列：
  request_start   → {request_id, prompt}
  request_error   → {request_id, attempt=1, error="Timeout"}
  retry_scheduled → {request_id, attempt=1, wait_secs=1.0}
  request_ok      → {request_id, attempt=2, latency_ms=312, answer="..."}
  eval_case       → {request_id, case_id, passed=True, attempt=2}
```

trace 能回答的问题：

- "这次 exact_ack 第几次才成功？"
- "第一次失败的错误信息是什么？"
- "这个 request_id 对应的完整时间线是怎样的？"

trace 不能回答的问题：

- "改 Prompt 后，整体通过率有没有提升？"（这是 report 的职责）

### Report（聚合报告）

**目的**：量化一批 case 的整体表现，供系统版本对比。

```json
{
  "model": "qwen-plus",
  "pass_rate": 0.8333,
  "avg_latency_ms": 287.5,
  "retried_cases": 1,
  "failed_case_ids": ["no_code_explain"]
}
```

report 能回答的问题：

- "改 Prompt 前后，pass_rate 从 0.67 变成 0.83，值得合并吗？"
- "这批 case 的平均延迟有没有超过 500ms？"
- "有没有 case 退化？哪条？"

report 不能回答的问题：

- "某次具体失败是什么错误？"（这是 trace 的职责）

### 关键认知：trace 是"为了复盘单次行为"，report 是"为了比较系统版本变化"

混用的典型错误：

- 用 print 语句代替 trace → 没有结构化、没有 request_id、关掉终端就消失
- 用 trace 做版本对比 → trace 是流式增量数据，不适合直接比较两次运行
- 以为有了 report 就不需要 trace → report 是聚合结果，掩盖了个案细节
- 把 eval result 和 report 搞混 → eval result 是一条 case 的判决，report 是一批结果的统计

---

## 3. 为什么 Request Trace 和 Eval Report 必须分层

一个典型的错误设计：把"评测通过与否"直接写进请求日志里，把"请求延迟"直接写进评测报告里。

问题在于：

1. **颗粒度不同**：一条 trace event 对应"一次请求的一个阶段"，一条 eval result 对应"一个 case 的最终判决"
2. **消费者不同**：trace 给调试工具/告警系统消费，report 给工程师做版本决策
3. **生命周期不同**：trace 是流式追加的，report 是一次性聚合的
4. **字段含义不同**：trace 里的 `attempt` 是"第几次重试"，report 里的 `retried_cases` 是"有多少个 case 重试了"

将两者强行合并的结果：trace 变得过于复杂难以分析，report 变得过于细碎难以比较。

正确的分层：

```
原始请求日志（trace events）
    ↓  每次请求结束后
eval result（单 case 判决）
    ↓  批量运行结束后
aggregate report（整体统计）
```

---

## 4. 为什么"有日志"和"可观测"不是一回事

很多人以为"加了 print 或 logging 就叫 observability"，但这两者之间有几个关键差距：

| 维度   | print/logging                    | 真正的 observability                        |
| ------ | -------------------------------- | ------------------------------------------- |
| 结构   | 自由文本，人能读但程序不好解析   | 结构化 JSON，程序可直接查询                 |
| 可关联 | 每行日志孤立，不知道属于哪次请求 | request_id 把一次请求的所有事件串联         |
| 持久性 | 进程结束后通常消失               | 写入文件/数据库，永久可查                   |
| 可分析 | 统计困难（正则 parse 文本）      | 直接 JSON 解析、jq 过滤、脚本分析           |
| 契约   | 字段随意，格式不稳定             | 事件契约（REQUIRED_EVENT_FIELDS）强制一致性 |

可观测性的最低标准：

1. **持久化**：事件写入文件或存储，不依赖终端
2. **结构化**：每条记录是机器可解析的格式（JSON）
3. **可关联**：request_id 把一次操作的所有记录串联起来
4. **时序**：每条记录有 timestamp，可以重建时间线

Unit 8 的 trace_logger.py 满足以上 4 点，这就是从"有日志"到"可观测"的最小跨越。

---

## 5. 为什么 Retry 指标本身就是稳定性信号

一个容易忽视的认知：**成功率高不代表系统稳定**。

考虑两种情况：

- 系统 A：10 条 case 全部第一次成功（pass_rate=100%, retried_cases=0）
- 系统 B：10 条 case 全部第二次才成功（pass_rate=100%, retried_cases=10）

两个系统的 pass_rate 完全一样，但系统 B 的实际稳定性远低于 A：

- 系统 B 消耗了 20 次请求来完成 10 条 case 的工作
- 系统 B 的实际延迟是系统 A 的约 2 倍（每条 case 都等待了一次）
- 系统 B 在高并发场景下更容易资源耗尽

**retry count（重试次数）是稳定性的一维信号**。在 report 里单独记录 `retried_cases`，
就是为了让这个信号可见。

更进一步：

- `retried_cases / total` → 不稳定 case 的比例
- `total_attempts / total` → 平均每条 case 耗费的请求次数
- 这两个比率结合 `pass_rate`，才能真正判断"系统是否健康"

---

## 6. 为什么"有几条 case"和"有评测闭环"不是一回事

很多人知道应该写 eval case，但写出来的 case 没有诊断价值，原因通常是：

1. **case 太容易**：must_include 里的词模型总是能满足，永远 100% 通过
2. **case 太宽泛**：max_chars=10000，几乎不可能失败
3. **case 没有分类**：不知道是"长度问题"还是"指令遵守问题"还是"幻觉问题"
4. **没有回归纪律**：case 写了但改 Prompt 后不跑

**有评测闭环**意味着：

- case 具有**诊断能力**：某类改动导致某类 case 失败，原因可追溯
- case 具有**回归纪律**：每次改动前后都跑同一套 case，结果可比较
- case 具有**覆盖度**：不同 category（幻觉 / 指令遵守 / 长度 / 输出格式）都有 case
- case 具有**可维护性**：新增/修改 case 不需要改代码，只改 JSON 文件

Unit 8 的 eval_cases.json 在 4 个 category 里各有至少一条 case，
这是"最小可用评测集"应该有的覆盖度。

---

## 7. 关键词规则评测虽然简单，但对 Phase 1 非常有价值

常见的误解：

> "关键词匹配太简单了，不够准确，我应该直接用 LLM-as-a-Judge。"

这个想法在 Phase 1 阶段有几个问题：

1. **LLM-as-a-Judge 的评测结果本身也会退化**：当被评测的模型升级时，用来评测的模型也可能给出不同结果，你就失去了稳定的参照系
2. **关键词规则更可测试**：你可以写单元测试验证判决逻辑，LLM-as-a-Judge 难以做到这一点
3. **关键词规则的失败原因是精确的**：`缺少关键词：'无法获取实时天气'` 比 `LLM 评分：7/10，原因略` 更直接
4. **先建立闭环，再提升精度**：有了基础评测闭环，之后升级为 LLM-as-a-Judge 才有基准可比

**规则评测的正确定位**：用于"检测明确的有/无"类问题（有没有代码块、有没有关键词、是否超长），它不适合评估"表达是否准确"或"风格是否合适"——那些才是 LLM-as-a-Judge 的场景。

---

## 8. 改 Prompt 后必须跑回归 case

这是一条工程纪律，而不是可选项。

以下任何改动都可能导致某些 case 退化：

| 改动类型               | 可能影响的 case category                          |
| ---------------------- | ------------------------------------------------- |
| 修改 System Prompt     | 所有 category                                     |
| 修改 temperature       | 输出稳定性（exact_output / json_format）          |
| 升级模型版本           | 所有 category（有时好转有时退化）                 |
| 修改 max_tokens        | length_constraint                                 |
| 添加 must_include 词汇 | 其他 category（可能增加输出长度导致 length 失败） |

不跑回归的代价：

- 你只知道改动后"某条 case 能跑了"，不知道"哪条 case 被改坏了"
- 多次改动累积后，系统整体行为可能漂移，但每次改动时都觉得"没改坏"

跑回归的流程：

```text
改动前：运行 eval_runner.py → 保存 report_before.json
做改动（改 Prompt / 改模型 / 改解析逻辑）
改动后：运行 eval_runner.py → 保存 report_after.json
对比：pass_rate / avg_latency / failed_case_ids 的变化
决策：改动对于全部 category 的影响是否可接受
```

---

## 9. 手写 Trace/Eval 与生产级监控的对应关系

Unit 8 建立的是**最小可理解版本**，生产环境有一套对应的成熟工具：

| Unit 8 实现               | 生产级对应                                  |
| ------------------------- | ------------------------------------------- |
| `trace_logger.py` (JSONL) | LangSmith / Jaeger / OpenTelemetry Tracing  |
| `build_report_payload()`  | MLflow Experiment Tracking / W&B            |
| `eval_cases.json`         | LangSmith Datasets / Braintrust Datasets    |
| `judge_answer()` (规则)   | LangSmith Evaluator / Promptfoo Judge       |
| `run()` 的手动评测流程    | CI/CD 中自动运行的 eval pipeline            |
| `retried_cases` 指标      | Prometheus `llm_request_retries_total` 指标 |

理解 Unit 8 的目的不是学这套最小实现本身，而是：

1. 先理解每层的**职责和边界**（trace/eval/report 分工）
2. 再理解每层的**数据契约**（事件字段、报告字段）
3. 然后才能真正理解生产级工具在"解决什么问题"

直接跳到生产工具，往往知道"怎么用"，不知道"为什么需要"。
Unit 8 建立的是认知基础，后续所有生产监控工具都是这套认知的扩展版本。
