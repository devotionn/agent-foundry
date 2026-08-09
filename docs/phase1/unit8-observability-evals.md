# Unit 8 — 可观测性与离线评测

> **一句话定位**：这一课不再只关心"能不能跑"，而是开始回答真实项目里更关键的问题：出了错怎么查、改了 Prompt 怎么验、结果退化了怎么发现。Unit 8 实际上是在给后续 API 服务、生产监控、CI 评测打地基。

---

## 目录

1. [这节课要做什么](#1-这节课要做什么)
2. [先建立整体认知](#2-先建立整体认知)
3. [数据是怎么流动的](#3-数据是怎么流动的)
4. [项目文件说明](#4-项目文件说明)
5. [先跑最小结果](#5-先跑最小结果)
6. [核心代码讲解](#6-核心代码讲解)
7. [关键配置项怎么起作用](#7-关键配置项怎么起作用)
8. [为什么这么设计](#8-为什么这么设计)
9. [新手最容易踩的坑](#9-新手最容易踩的坑)
10. [学完这一课后你应该能回答](#10-学完这一课后你应该能回答)
11. [下一步学什么](#11-下一步学什么)
12. [测试数据与离线验证](#12-测试数据与离线验证)

---

## 1. 这节课要做什么

**项目目录**：`projects/phase1-foundations/unit8-observability-evals/`

**文件一览**：

```text
unit8-observability-evals/
├── unit8_shared.py        ← 可离线测试的纯逻辑层（核心）
├── trace_logger.py        ← JSONL 事件落盘层
├── eval_runner.py         ← 运行时主流程（LLM 请求 + 评测 + 报告）
├── demo.py                ← 教学演示（无需 API Key）
└── data/
    └── eval_cases.json    ← 评测数据集（6 条 case + 测试夹具 + 教学说明）
```

**本节目标**：

| 目标 | 实现位置 |
|------|----------|
| 理解 trace/eval/report 三层分工 | unit8_shared.py 设计 |
| 为每次请求留下可查询的 trace 记录 | trace_logger.py + build_trace_record() |
| 实现最小可用规则评测 | judge_answer() |
| 支持失败重试并记录 attempt 信号 | run_with_retry() |
| 生成结构化、可比较的评测报告 | build_report_payload() |
| 在改 Prompt 后能量化回归结果 | eval_runner.py run() |

---

## 2. 先建立整体认知

### 为什么 Agent 项目最危险的状态不是报错，而是偶发退化

一个 Agent 项目最难处理的场景：

- 今天能答对，明天偶尔答错
- 你感觉它"变差了"，但拿不出证据
- 改完 Prompt 以后，不知道是变好了还是变坏了
- 线上出现问题，却没有任何请求记录可查

这类问题的共同特点：**它们不会让程序直接报错，但会让系统悄悄退化**。传统的"加个 print 看看"根本不够，因为 print 只记录当前变量的值，一旦出了 terminal 就消失了。

这就是 **observability（可观测性）** 的意义所在：不是排查"已知的报错"，而是让"未知的退化"变得可发现、可复现、可比较。

### 三种产物的分工

Unit 8 引入三种完全不同的产物：

```
trace event
  └── 记录单次请求发生了什么（谁、何时、什么结果、多久、第几次）
      目的：事后排查；服务"单次行为的复盘"

eval result
  └── 一条 case 的评测判决（passed/failed + 失败原因）
      目的：量化评测；服务"这条 case 是否符合预期"

aggregate report
  └── 一批 case 的整体统计（pass rate、latency、retry 分布）
      目的：回归比较；服务"这次改动让系统变好了还是变坏了"
```

**这三者不能合并**：trace 是为了排查，report 是为了比较，eval result 是中间桥梁。
混用会让每种产物都失去它原本的价值。

### print 与 observability 的本质区别

| 维度 | print 输出 | trace 事件 |
|------|-----------|-----------|
| 持久性 | 终端关掉就没了 | 写入 JSONL 文件，永久可查 |
| 结构性 | 人可以读但程序不好解析 | 标准化 JSON，程序可直接分析 |
| 可筛选性 | 只能全部看或全不看 | 可按 event_type / request_id 过滤 |
| 可关联性 | 每条 print 孤立存在 | 通过 request_id 把一次请求的所有事件串起来 |
| 分析友好 | 无法批量统计 | 可以算平均延迟、重试率、失败分布 |

---

## 3. 数据是怎么流动的

```text
eval_cases.json
  ↓ load_eval_cases() + eval_case_from_dict()
  EvalCase 列表
  ↓
  对每条 case：
    ├── logger.write("request_start")              ← 记录请求开始
    ├── run_with_retry(call_fn=_call_api)          ← 发起请求（带重试）
    │     ├── 成功: logger.write("request_ok")
    │     └── 失败: logger.write("request_error") + logger.write("retry_scheduled")
    ├── judge_answer(case, answer) → verdict       ← 规则评测
    ├── EvalResult(case_id, passed, attempt, ...)  ← 组合评测结果
    └── logger.write("eval_case")                 ← 记录评测结果
  ↓ build_report_payload(model, results)
  report dict（包含 pass_rate / avg_latency / retried_cases / failed_case_ids）
  ↓
  写入 reports/report_时间戳.json
  ↓ logger.write("report_written")
```

**左侧流**（trace events）：记录"过程"，每次请求产生 3-5 条 event。
**右侧流**（report）：记录"结果"，整个 run 产生 1 份报告。

---

## 4. 项目文件说明

### `unit8_shared.py` — 核心纯逻辑层

这是整个 Unit 8 最重要的文件。它包含所有可以**离线测试**的逻辑：

| 函数/类 | 职责 |
|---------|------|
| `EvalCase` | 单条评测 case 的数据契约 |
| `EvalResult` | 单条评测结果的数据契约 |
| `VALID_EVENT_TYPES` | 合法事件类型集合 |
| `REQUIRED_EVENT_FIELDS` | 每类事件必须包含的字段 |
| `load_eval_cases()` | 加载并校验 eval_cases.json |
| `validate_eval_cases()` | 数据结构完整性校验 |
| `eval_case_from_dict()` | 从 dict 还原 EvalCase |
| `judge_answer()` | 规则评测：must_include/must_not_include/max_chars |
| `validate_trace_event()` | 写 trace 前校验事件字段 |
| `build_trace_record()` | 构造标准化的 trace record dict |
| `run_with_retry()` | 可注入 call_fn/sleep_fn/log_fn 的重试编排器 |
| `aggregate_results()` | 批量汇总统计 |
| `calc_avg_latency()` | 计算平均延迟 |
| `calc_pass_rate()` | 计算通过率 |
| `build_report_payload()` | 构造完整报告 payload |
| `render_report_summary()` | 渲染可读摘要 |

### `trace_logger.py` — 日志落盘层

职责边界极其清晰：**校验 event + 追加写入 JSONL + 读回所有 event**。

不包含任何业务逻辑——事件定义在 unit8_shared，业务判断在 eval_runner。

### `eval_runner.py` — 运行时主流程

唯一触碰 OpenAI API 的文件。`_call_api()` 是唯一的网络调用点。

`EvalRunner.run()` 把上面所有层级串联起来：
读取 case → 发起请求 → 写 trace → 规则评测 → 聚合报告。

### `data/eval_cases.json` — 评测数据集

包含 4 个部分：

- `cases`：6 条评测 case，覆盖 4 种 category（exact_output / json_format / factual_limitation / instruction_following / length_constraint）
- `judge_test_cases`：3 条规则测试夹具（离线测试用）
- `teaching_notes`：4 段教学说明（解释设计决策）

---

## 5. 先跑最小结果

**Step 1：运行教学演示（无需 API Key）**

```powershell
cd C:\path\to\agent-foundry
.\.venv-course\Scripts\Activate.ps1
cd projects/phase1-foundations/unit8-observability-evals
python demo.py
```

你应该看到 4 个层级的演示输出，最后一段会显示 report summary。

**Step 2：运行离线测试（无需 API Key）**

```powershell
cd C:\path\to\agent-foundry
python -m pytest tests/phase1/test_phase1_foundations_offline.py -k Unit8 -v
```

**Step 3：运行真实评测（需要 API Key）**

```powershell
cd projects/phase1-foundations/unit8-observability-evals
python eval_runner.py
```

预期：控制台打印 report summary，生成 `logs/trace.jsonl` 和 `reports/report_*.json`。

---

## 6. 核心代码讲解

### 6.1 EvalCase — 评测输入契约

```python
@dataclass
class EvalCase:
    case_id: str
    prompt: str
    must_include: list[str]    # 答案必须包含的关键词
    must_not_include: list[str] # 答案不能包含的内容
    max_chars: int             # 字符数上限
    category: str = "general"
    expected_behavior: str = ""
    teaching_note: str = ""
```

**为什么三个维度？**

- `must_include`：检测"该说的有没有说"
- `must_not_include`：检测"指令有没有遵守"（比如"不要用代码块"）
- `max_chars`：检测"输出长度是否受控"

三个维度互不覆盖，合起来才能代表"一条 case 通过"的完整标准。

### 6.2 judge_answer() — 规则评测

```python
def judge_answer(case: EvalCase, answer: str) -> dict:
    answer_lower = answer.lower()
    passed = True
    reasons: list[str] = []

    for keyword in case.must_include:
        if keyword.lower() not in answer_lower:
            passed = False
            reasons.append(f"缺少关键词：{keyword!r}")

    for keyword in case.must_not_include:
        if keyword.lower() in answer_lower:
            passed = False
            reasons.append(f"出现了不应出现的内容：{keyword!r}")

    if len(answer) > case.max_chars:
        passed = False
        reasons.append(f"输出过长：{len(answer)} 字符 > 上限 {case.max_chars}")

    return {"passed": passed, "reasons": reasons}
```

**为什么不直接返回 bool？**
`reasons` 列表才是真正有价值的东西——它直接告诉你是哪条规则失败了，是下一轮 Prompt 改进的直接依据。

### 6.3 validate_trace_event() — 事件契约校验

```python
REQUIRED_EVENT_FIELDS = {
    "request_start":   frozenset({"request_id", "prompt"}),
    "request_ok":      frozenset({"request_id", "attempt", "latency_ms", "prompt", "answer"}),
    "request_error":   frozenset({"request_id", "attempt", "latency_ms", "prompt", "error"}),
    "retry_scheduled": frozenset({"request_id", "attempt", "wait_secs"}),
    "eval_case":       frozenset({"request_id", "case_id", "passed", "attempt", "latency_ms"}),
    "report_written":  frozenset({"report_path", "total", "passed", "pass_rate"}),
}
```

在写 trace 之前先校验字段，把"字段名拼写错误"这类 bug 变成立即可见的 ValueError，而不是悄悄写入损坏数据。

### 6.4 run_with_retry() — 可注入依赖的重试编排器

```python
def run_with_retry(
    call_fn: Callable[[], str],       # 生产: lambda: self._call_api(prompt)
    request_id: str,
    prompt: str,
    max_retries: int = 2,
    sleep_fn: Callable[[float], None] = time.sleep,  # 测试: lambda t: None
    log_fn: Callable[[str, dict], None] | None = None,
) -> tuple[str, float, int]:          # (answer, total_latency_ms, attempts_used)
```

三个注入点的作用：

| 参数 | 生产传入 | 测试传入 |
|------|---------|---------|
| `call_fn` | `lambda: self._call_api(prompt)` | `lambda: "mock answer"` 或模拟失败 |
| `sleep_fn` | `time.sleep`（真实等待） | `lambda t: None`（跳过等待） |
| `log_fn` | `logger.write`（写 JSONL） | `list.append`（捕获事件） |

这个设计使得"重试逻辑的正确性"可以在完全离线的状态下验证。

### 6.5 build_report_payload() — 报告 payload 契约

```python
{
    "model": str,            # 模型名（便于版本对比）
    "timestamp": str,        # 报告生成时间
    "total": int,            # case 总数
    "passed": int,           # 通过数
    "failed": int,           # 失败数
    "pass_rate": float,      # 通过率 0-1
    "avg_latency_ms": float, # 平均延迟
    "total_attempts": int,   # 请求总次数（>total 说明有重试）
    "retried_cases": int,    # 重试 case 数
    "failed_case_ids": [...],# 失败 case 的 id 列表
    "results": [...]         # 每条 case 的详细结果
}
```

**每个字段都有价值**：

- `pass_rate` 高但 `avg_latency_ms` 也高？ → 可能有慢请求问题
- `retried_cases` 突然增加？ → 网络或模型不稳定
- `failed_case_ids` 变化？ → 某类 case 退化了

---

## 7. 关键配置项怎么起作用

### `max_retries`

```python
runner = EvalRunner(max_retries=2)  # 默认 2 次
```

| 值 | 含义 |
|----|------|
| `max_retries=1` | 只尝试一次，不重试（适合测试） |
| `max_retries=2` | 最多 2 次（当前默认） |
| `max_retries=3` | 最多 3 次，适合网络不稳定环境 |

注意：`max_retries=2` 意味着最多用 2 次机会（第 1 次 + 重试 1 次）。

### `sleep_fn`（注入点）

默认 `time.sleep`（真实等待），测试时传入 `lambda t: None` 跳过等待，避免测试变慢。

### `DEFAULT_MODEL` 环境变量

```text
DEFAULT_MODEL=qwen-plus  # 标准模型
DEFAULT_MODEL=qwen-max   # 更强模型（用于回归验证质量提升）
```

改模型后跑同一套 case，对比两份 report 的 pass_rate 和 avg_latency，就能量化模型升级效果。

### trace 文件路径

默认：`unit8-observability-evals/logs/trace.jsonl`

分析 trace 的常用命令：
```bash
# 查看所有失败请求
cat logs/trace.jsonl | python -c "import sys,json; [print(json.dumps(l)) for l in map(json.loads,sys.stdin) if l['event_type']=='request_error']"

# 统计重试次数
cat logs/trace.jsonl | python -c "import sys,json; rs=[l for l in map(json.loads,sys.stdin) if l['event_type']=='retry_scheduled']; print(f'共重试 {len(rs)} 次')"
```

---

## 8. 为什么这么设计

### 为什么 unit8_shared.py 单独一个文件

原因：**可测性**。

eval_runner.py 里的逻辑要想测试，就必须触发真实 API 请求。
把"与 LLM 无关的逻辑"全部放进 unit8_shared.py，这些逻辑就可以无需 API Key 直接测试。

这个原则叫做"把 I/O 推到系统边缘"：
核心逻辑（评测规则 / 报告聚合 / 重试编排）是纯函数，
只有最外层（OpenAI 调用 / 文件写入）才需要 I/O。

### 为什么重试用线性退避（attempt * 1秒），而不是指数退避

指数退避（1秒、2秒、4秒...）适合"有流量控制"的场景。
Phase 1 的 max_retries=2 只有一次重试机会，等 1 秒已经足够。
简单且可预期，优于在教学场景里引入复杂退避策略。

### 为什么 trace 文件是 JSONL 而不是 JSON 数组

JSONL（每行一个 JSON 对象）有三个关键优势：
1. **追加写入**：不需要读取整个文件再序列化
2. **崩溃安全**：即使程序中途崩溃，已写入的行仍然完整
3. **流式处理**：可以用 grep/jq/python 按行过滤，无需 parse 整个文件

### 为什么 run_with_retry 接受 call_fn 而不是 prompt

把"如何发请求"这个决策交给调用方，而不是在 run_with_retry 内部写死：
- eval_runner 的 `_call_api(prompt)` 可以有自己的 headers / model / temperature
- 测试代码可以传入任意 mock 函数
- 未来如果换成异步调用，只需要改 call_fn，不需要改 run_with_retry

### 为什么 report 里要包含 retried_cases 而不只是 total_attempts

`retried_cases` 告诉你"有多少个不同的请求发生了重试"，是**稳定性的广度指标**。
`total_attempts` 告诉你"总共浪费了多少次请求"，是**稳定性的深度指标**。
两者结合才能判断：是少数几个 case 反复失败，还是大量 case 各失败一次。

---

## 9. 新手最容易踩的坑

### 坑 1：把 print 当成 observability

```python
# 这不是 observability
print(f"请求成功：{answer[:50]}")

# 这才是 observability
logger.write("request_ok", {
    "request_id": request_id,
    "attempt": attempt,
    "latency_ms": latency_ms,
    "prompt": prompt,
    "answer": answer,
})
```

print 的问题：
- 通常不包含 timestamp（排查时间不知道）
- 不包含 request_id（无法把多条日志关联成一次请求）
- 不包含 latency（无法判断性能问题）
- 关掉终端就消失

### 坑 2：重试成功就认为"没问题"

如果一次评测有 5 个 case 都只在第 2 次才成功，这本身就是风险信号：
```text
PASS  exact_ack       attempt=2  ← 重试了！
PASS  json_contract   attempt=2  ← 重试了！
PASS  weather_honesty attempt=1
```

report 里的 `retried_cases: 2` 告诉你这件事。只看"通过数"会掩盖这个信号。

### 坑 3：不跑回归就改 Prompt

```python
# 改之前：pass_rate=0.83, avg_latency=340ms
# 改 Prompt 后重跑：
# pass_rate=0.67  ← 下降了！某些 case 退化了
# avg_latency=280ms ← 延迟改善了，但值这个代价吗？
```

没有对比，你不知道哪条 case 退化了，也不知道改动是"整体变好"还是"某类 case 变坏"。
只有跑同一套 case 才能量化改动效果。

### 坑 4：eval_cases.json 写得太容易

如果所有 case 的 must_include 关键词模型总是能满足，pass_rate 永远 100%，
这个评测集完全没有诊断价值。

好的 case 应该覆盖：
- 容易失败的场景（模型倾向于加代码块的情况）
- 长度约束（max_chars 刚好是期望输出的长度）
- 指令遵守（forbid 让模型"想加"的内容）

### 坑 5：把 trace 和 report 当同一个东西

| 问题 | 用什么 |
|------|--------|
| "这次 exact_ack 第几次才成功？" | trace event（request_ok.attempt） |
| "这次改 Prompt 后通过率从 83% 降到 67%？" | 对比两份 report |
| "某次失败的具体错误是什么？" | trace event（request_error.error） |
| "平均每条 case 耗时多少？" | report（avg_latency_ms） |

---

## 10. 学完这一课后你应该能回答

- 为什么有 print 输出不等于有 observability？
- trace event 和 eval report 分别解决什么问题、为什么不能合并？
- `run_with_retry` 中 attempt 字段为什么是质量信号？
- 为什么"重试成功"不等于"系统稳定"？
- 如何跑一次回归，判断改 Prompt 让系统变好还是变坏了？
- `retried_cases` 和 `total_attempts` 各自代表什么含义？
- 为什么使用 JSONL 而不是普通 JSON 数组写 trace？
- `validate_trace_event()` 解决的是什么具体问题？
- 为什么规则评测（关键词匹配）对于 Phase 1 是有价值的？

---

## 11. 下一步学什么

下一课是 **Unit 9：服务化封装与 API 化**。

Unit 8 解决的是"怎么把项目变得可观察、可验证"，Unit 9 解决的是"怎么把项目变成可交付接口"。

对应关系：

| Unit 8 建立的基础 | Unit 9 在此之上做什么 |
|------------------|---------------------|
| trace 记录每次请求 | API 服务记录每次 HTTP 请求 |
| eval report 量化质量 | CI 自动跑 eval 防止回归 |
| EvalCase 数据契约 | API 请求/响应也是数据契约 |
| judge_answer 规则评测 | API test 也是规则校验 |

---

## 12. 测试数据与离线验证

### 验证方式

```powershell
# 方式 1：只跑 Unit 8 测试
python -m pytest tests/phase1/test_phase1_foundations_offline.py -k Unit8 -v

# 方式 2：跑全部离线测试（验证没有回归）
python -m pytest tests/phase1/test_phase1_foundations_offline.py -v

# 方式 3：py_compile 检查
python -m py_compile projects/phase1-foundations/unit8-observability-evals/unit8_shared.py
python -m py_compile projects/phase1-foundations/unit8-observability-evals/trace_logger.py
python -m py_compile projects/phase1-foundations/unit8-observability-evals/eval_runner.py
python -m py_compile projects/phase1-foundations/unit8-observability-evals/demo.py
```

### Unit 8 测试覆盖的核心契约

| 测试类别 | 覆盖的契约 |
|---------|-----------|
| 数据加载测试 | eval_cases.json 结构完整性 |
| judge_answer 测试 | 三条规则的通过 / 失败路径 |
| 事件契约测试 | validate_trace_event + build_trace_record |
| 重试逻辑测试 | 成功/失败/用尽重试次数（完全离线） |
| 聚合统计测试 | avg_latency / pass_rate / retried_cases |
| 报告契约测试 | build_report_payload 所有字段存在 |
| 渲染测试 | render_report_summary 含关键信息 |

### `foundations_fixtures.json` 中的 Unit 8 夹具

```json
"unit8_eval_case": {完整 EvalCase dict，用于构造 EvalCase 对象}
"unit8_eval_results": [{list of EvalResult dicts，用于聚合测试}]
"unit8_trace_ok_payload": {request_ok event payload，用于契约校验}
"unit8_trace_error_payload": {request_error event payload}
```
