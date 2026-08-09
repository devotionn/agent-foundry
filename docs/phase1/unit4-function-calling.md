# Phase 1 / Unit 4 - Function Calling 工具调用实战

**阶段**：Phase 1 重建基础  
**项目代码**：[phase1-foundations/unit4-function-calling](../../projects/phase1-foundations/unit4-function-calling/)  
**主动实验**：[从工具边界 starter 开始，不先复制完成示例](../../labs/unit04-function-calling/README.md)

**前置单元**：[Unit 2 - Prompt Engineering](unit2-prompt-engineering.md)、[Unit 3 - Python 异步编程](unit3-async-python.md)

> **本单元目标**  
> 不只是知道 “LLM 可以调工具”，而是要真正看懂：  
> **工具 Schema 是怎么定义的、模型是怎么产出调用意图的、你的代码是怎么执行工具并把结果写回对话历史的。**

---

## 1. 这次优化了什么

这版 `unit4` 不是只补几段说明，而是把 Function Calling 单元重构成了完整的教学闭环：

- 新增 `unit4_shared.py`，把工具实现、参数解析、注册校验、协议消息构造从演示脚本里拆出来。
- 修复 `tool_cases.json` 的编码和内容问题，并扩展为案例数据 + 演示问题 + 教学说明三层结构。
- 重写 `function_calling_basics.py`，让它只负责“演示协议流转”，而不是一边讲协议一边堆所有实现细节。
- 重写 `multi_tool_agent.py`，修复原来严重的编码损坏，并统一复用共享工具层。
- 离线测试补到协议层，覆盖参数解析、工具注册一致性、`role="tool"` 消息构造、文本统计和天气/计算工具逻辑。

所以这次优化的核心不是“代码更漂亮”，而是：

> **Function Calling 这件事终于被拆成了可理解、可测试、可迁移的工程结构。**

---

## 2. 先建立正确认知

### 2.1 Function Calling 到底是什么

Function Calling 不是 “LLM 自己去执行函数”。  
LLM 真正做的是输出一份**结构化调用意图**，其中包括：

- 调哪个工具
- 传什么参数
- 这次调用的唯一 `tool_call_id`

真正执行工具的是你的 Python 代码。

可以把它理解成这条链路：

```text
用户问题
  -> LLM 判断是否需要工具
  -> LLM 输出 tool_calls（结构化意图）
  -> 你的代码执行真实工具
  -> 你的代码把结果写回 messages
  -> LLM 基于工具结果生成最终自然语言回答
```

### 2.2 为什么它比 Prompt 更进一步

Prompt Engineering 解决的是：

- 回答风格
- 输出格式
- 任务约束
- 推理路径

Function Calling 解决的是：

- 精确计算
- 实时信息
- 外部 API
- 文件操作
- 搜索检索
- 工具编排

一句话：

> **Prompt 让模型“更会说”，Function Calling 让模型“能做事”。**

---

## 3. 项目结构和每个文件的职责

现在的 `unit4` 结构是：

```text
projects/phase1-foundations/unit4-function-calling/
├─ function_calling_basics.py
├─ multi_tool_agent.py
├─ unit4_shared.py
└─ data/
   └─ tool_cases.json
```

对应职责：

- `unit4_shared.py`
  负责工具实现、参数解析、消息构造、工具注册校验、数据加载与验证。
- `function_calling_basics.py`
  负责把 Function Calling 协议按 5 个演示讲清楚。
- `multi_tool_agent.py`
  负责演示一个带搜索、笔记工具的多轮 Agent。
- `data/tool_cases.json`
  负责测试用例、演示问题、教学说明、生产检查项。
- `tests/phase1/test_phase1_foundations_offline.py`
  负责离线验证共享层和协议辅助函数。

这比“所有东西都写在一个 `function_calling_basics.py` 里”强很多，因为它把单元拆成了三层：

1. **协议层**：Schema、`tool_call_id`、消息顺序。
2. **工具层**：计算器、天气、文本统计、搜索、笔记。
3. **演示层**：生命周期展示、并行工具、`tool_choice`、多轮 Agent。

---

## 4. 先看 4 条最关键的数据流

### 4.1 数据流 1：从用户问题到最终回答

入口函数：`run_with_tools()`

```text
user_message
  -> client.chat.completions.create(..., tools=TOOLS)
  -> finish_reason == "tool_calls"
  -> safe_load_tool_args()
  -> execute_tool()
  -> build_tool_result_message()
  -> 再次请求 LLM
  -> finish_reason == "stop"
  -> 最终自然语言回答
```

这就是整个 Function Calling 的最小闭环。

你真正要记住的不是 while 循环，而是这个协议次序：

1. 先让模型做决策。
2. 如果它发出 `tool_calls`，先把这条 assistant 消息保存下来。
3. 执行工具。
4. 以 `role="tool"` 的形式把结果写回。
5. 再让模型整合结果。

### 4.2 数据流 2：为什么 `tool_call_id` 一定不能乱

`build_tool_result_message()` 的作用非常简单：

```python
{
    "role": "tool",
    "tool_call_id": tool_call_id,
    "content": str(result),
}
```

它的意义是：**把某一次工具结果，精确绑定到某一次工具请求上。**

如果这个 ID 不对，API 就没法判断：

- 这条 tool result 到底对应哪一个 tool call？
- 这是不是模型刚刚要求执行的那个工具？

所以最常见的 400 错误，本质不是“API 不稳定”，而是协议没有对齐。

### 4.3 数据流 3：为什么要单独做工具注册校验

`validate_tool_registry()` 这次被单独抽了出来，它检查的是：

- Schema 里声明的工具名，是否都在 `TOOL_MAP` 里有实现。
- `TOOL_MAP` 里暴露的工具，是否都在 Schema 里有声明。

这一步非常工程化，因为很多真实 bug 根本不是模型错了，而是你自己把：

- Schema 写成了 `getTime`
- Python 函数却叫 `get_current_time`

模型按 Schema 调，分发器按 `TOOL_MAP` 找，自然就崩。

### 4.4 数据流 4：状态型 Agent 和一次性工具循环的区别

`function_calling_basics.py` 里的 `run_with_tools()` 是一次性执行环。  
`multi_tool_agent.py` 里的 `MultiToolAgent.chat()` 是状态型执行环。

区别在于：

- `run_with_tools()`：每次调用都新建消息历史，适合教协议本身。
- `MultiToolAgent`：保留对话历史，适合演示真实 Agent 的多轮上下文。

这也是为什么 `multi_tool_agent.py` 里额外加了：

- `reset()`
- `show_history()`
- `MAX_TOOL_ROUNDS`

这些都不是“花活”，而是进入真实 Agent 系统后的基础能力。

---

## 5. 运行前准备

### 5.1 Windows 本地运行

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

### 5.2 最小运行命令

基础协议演示：

```powershell
python projects\phase1-foundations\unit4-function-calling\function_calling_basics.py
```

进阶多工具 Agent：

```powershell
python projects\phase1-foundations\unit4-function-calling\multi_tool_agent.py
```

---

## 6. 代码里最值得反复看的函数

### 6.1 `safe_load_tool_args()`

位置：`unit4_shared.py`

它解决的是一个很多人会忽略的问题：  
模型返回的 `tc.function.arguments` 是字符串，不是 dict，而且有时还可能带额外文本或坏 JSON。

这次实现做了两层防守：

1. 直接 `json.loads()`。
2. 如果失败，尝试从文本里提取 `{...}` 再解析。

如果还是失败，就返回 `{}`，而不是直接让整个流程崩掉。

这代表一个很重要的工程观点：

> 工具参数解析属于边界层，边界层要优先兜底，而不是优先报错炸流程。

### 6.2 `execute_tool()`

位置：`unit4_shared.py`

这次改完后，所有工具分发都通过一个统一入口：

- 未知工具：返回 `[工具错误] 未知工具...`
- 参数不匹配：返回 `[工具错误] 参数不匹配...`
- 工具内部异常：返回 `[工具错误] 执行失败...`

这样做的价值是：上层循环永远拿到稳定字符串，而不是随机异常对象。

### 6.3 `run_with_tools()`

位置：`function_calling_basics.py`

它是本单元最核心的协议范式：

- 请求模型
- 判断 `finish_reason`
- 处理 `tool_calls`
- 回写 tool result
- 继续循环直到 `stop`

你后面在 LangChain、LangGraph、OpenAI Responses API、Agent SDK 里看到的很多“工具循环”，本质都还是这条路径。

### 6.4 `MultiToolAgent.chat()`

位置：`multi_tool_agent.py`

它展示的是更接近真实产品的一层：

- 带系统提示词
- 带多轮历史
- 带最大工具轮次限制
- 最后一轮可强制 `tool_choice="none"` 逼出文本回答

这和单次工具循环最大的区别是：**状态被保留了**。

---

## 7. 为什么 `tool_cases.json` 现在更重要了

这次重构后，`tool_cases.json` 不只是测试数据，而是三层内容同时承载：

### 7.1 工具逻辑测试用例

比如：

- `calculator_cases`
- `weather_cases`
- `tool_arg_cases`

### 7.2 演示输入

比如：

- `demo_questions.lifecycle`
- `demo_questions.parallel`
- `agent_demo_questions`

### 7.3 教学提示和检查项

比如：

- `core_goal`
- `protocol_rule`
- `tool_choice_rule`
- `production_checklist`

这意味着：

- 文档可以围绕同一份数据解释代码行为。
- 测试可以验证数据契约没有被破坏。
- 演示脚本不再到处散落魔法字符串。

---

## 8. 离线测试现在在测什么

运行命令：

```powershell
python -m unittest discover -s tests/phase1 -p test_phase1_foundations_offline.py -v
```

Unit 4 相关测试当前覆盖：

- `safe_load_tool_args()` 的正常/容错解析
- `calculator()`、`get_weather()` 的基础逻辑
- `validate_tool_registry()` 的注册一致性
- `build_tool_result_message()` 的协议消息构造
- `text_stats_payload()` 的结构化输出
- `validate_tool_cases()` 的缺字段报错
- `normalize_math_expression()` 的符号归一化

这套测试的意义非常大，因为 Function Calling 最常见的问题往往发生在：

- Schema 和实现没对齐
- 参数解析不稳定
- tool result 消息格式不对

这些问题完全没必要等到连真实 API 才发现。

---

## 9. 新手最容易踩的坑

### 坑 1：忘记把 `choice.message` 先追加回历史

顺序错了就会出 400。  
必须先 append assistant/tool_calls 消息，再 append role=tool 消息。

### 坑 2：`tool_call_id` 没对上

哪怕工具结果是对的，只要 ID 不匹配，协议还是错的。

### 坑 3：Schema 名和函数名不一致

模型会按照 Schema 里的 `name` 调工具，分发器会按 `TOOL_MAP` 查函数。两边不一致就是硬错。

### 坑 4：把坏参数直接交给工具函数

工具参数来自模型，不应该假设永远完美。  
所以先有 `safe_load_tool_args()`，再有 `execute_tool()`。

### 坑 5：Agent 没有最大工具轮次

如果模型反复调用工具、反复失败，没有上限就可能进入死循环。  
这就是 `MAX_TOOL_ROUNDS` 的意义。

---

## 10. 本单元真正想让你学会什么

学完 `unit4` 后，你应该能回答这些问题：

1. Function Calling 里，到底是谁执行工具？
2. `tool_call_id` 为什么必须严格对应？
3. 为什么工具 Schema 和 `TOOL_MAP` 必须做一致性校验？
4. 为什么参数解析和工具执行都要做兜底？
5. 一次性工具循环和状态型 Agent 有什么区别？
6. 为什么这类协议层逻辑值得做离线测试？

如果这些问题你都能自己讲清楚，那你就不只是“会用 tools 参数”，而是已经开始具备 Agent 工程视角了。

---

## 11. 下一步怎么学

建议顺序：

1. 先跑 `function_calling_basics.py`，看懂完整协议闭环。
2. 再读 `unit4_shared.py`，看工具实现、Schema、分发器和消息构造是怎么分层的。
3. 然后跑离线测试，确认你理解的不是“打印效果”，而是协议契约本身。
4. 最后进入 Unit 5，把 Function Calling 升级成真正的工具型智能助手。

后面你不管进入：

- LangChain Tools
- LangGraph ToolNode
- OpenAI Agent SDK
- CrewAI / AutoGen 的工具调用

底层都绕不开这里学到的这些东西：

- Schema
- tool result message
- 工具分发
- 协议对齐
- 失败兜底
- 循环退出条件

这就是 Unit 4 的真正价值。
