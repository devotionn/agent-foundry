# Unit 5: 智能助手整合项目

> 目录：`projects/phase1-foundations/unit5-smart-assistant/`
>
> 目标：把前四个单元学到的 `messages`、Prompt、异步流式输出、Function Calling，真正收束成一个能跑、能讲清、能离线验证的 CLI 助手。

## 1. 这节课真正要学什么

Unit 5 不是“再加 10 个工具”这么简单。

真正的主线只有一条：

`user -> assistant(tool_calls) -> tool -> assistant`

如果你把这条消息流看懂了，后面不管是 LangChain Agent、LangGraph、还是你自己写服务端循环，本质上都是同一件事。

这一版重构后的 Unit 5，重点放在三件事：

1. 把运行时协议从 CLI 脚本里拆出来。
2. 把会话导出、工具参数解析、tool-call 拼接做成纯函数。
3. 让代码、数据、文档、离线测试保持同一个事实来源。

## 2. 当前目录结构

```text
unit5-smart-assistant/
├── assistant.py              # 运行时：流式输出 + tool loop + session export
├── tools.py                  # 工具实现、schema、registry、分发器
├── unit5_shared.py           # 纯函数：tool delta 拼接、session payload、stats
├── main.py                   # Rich CLI 入口
├── demo.py                   # 非交互自动演示
└── data/
    ├── assistant_cases.json  # 助手角色、命令清单、教学说明
    ├── demo_questions.json   # 自动演示问题
    ├── quotes.json           # 名言库
    ├── notes/                # 本地笔记
    └── sessions/             # 导出的会话 JSON
```

和旧版相比，最大的变化是多了 `unit5_shared.py` 与 `assistant_cases.json`。

这两个文件分别解决两个老问题：

- `unit5_shared.py`：把“协议逻辑”从交互层里拆出来，方便测试。
- `assistant_cases.json`：把 System Prompt、命令清单、教学要点从代码里拿出来，避免文档和代码漂移。

## 3. 四条数据流

### 3.1 用户输入流

```text
main.py
  -> SmartAssistant.chat(user_input)
  -> messages.append({role: user})
```

这是最简单的一条流，但也是所有后续状态转移的起点。

### 3.2 流式响应流

```text
assistant._one_round()
  -> AsyncOpenAI.stream=True
  -> delta.content 直接打印到终端
  -> delta.tool_calls 静默累积到 buffer
```

这里最容易让新手困惑的是：

- 文本 token 是实时展示的。
- tool call 不是实时执行的。
- tool call 需要先在 buffer 里拼完整，再统一执行。

### 3.3 工具调用流

```text
tool buffer
  -> compact_tool_call_buffer()
  -> append assistant/tool_calls message
  -> execute_tool(name, args)
  -> append role=tool message
  -> 再进下一轮 LLM
```

必须注意顺序：

1. 先把 `assistant + tool_calls` 这条消息放进 `messages`
2. 再把每个 `role=tool` 的结果放进去
3. 然后才允许下一轮模型继续生成

这个顺序一乱，Function Calling 协议就断了。

### 3.4 会话导出流

```text
messages
  -> visible_messages()
  -> build_session_payload()
  -> data/sessions/*.json
```

导出时只保留可见消息：`user` 和带正文的 `assistant`。

为什么不把 `tool` 消息也一起导出？

因为这节课先让你站在“用户能看见什么”的角度理解会话；等到 Unit 9/服务化阶段，再去看完整协议日志会更清晰。

## 4. 关键代码怎么分工

### 4.1 `unit5_shared.py`

这个文件现在是 Unit 5 的教学核心。

它负责：

- `fold_tool_call_delta()`：按 `index` 拼接 streaming tool-call 片段
- `compact_tool_call_buffer()`：把 buffer 变成最终的 `tool_calls` payload
- `parse_tool_arguments()`：防御式解析 JSON 参数
- `build_session_payload()`：统一会话导出格式
- `build_session_stats()`：统一统计口径
- `recent_visible_messages()`：给 `/history` 用的可见历史切片

如果这些逻辑还散落在 `assistant.py` 里，你几乎没法做稳定的离线测试。

### 4.2 `assistant.py`

这里只保留运行时职责：

- 发起流式请求
- 分流 `delta.content` 和 `delta.tool_calls`
- 控制最大工具轮次
- 执行工具后把结果写回 `messages`
- 导出会话

也就是说，`assistant.py` 现在是一个状态机，而不是“什么都往里塞”的大脚本。

### 4.3 `tools.py`

这个文件现在不只是“工具函数集合”，还显式承担了协议边界：

- `TOOL_SCHEMAS`
- `TOOL_REGISTRY`
- `validate_tool_registry()`
- `execute_tool()`
- `list_tools()`

好处是很直接的：

- schema 和实现不同步时，导入阶段就会报错
- `/tools` 和 Function Calling 共用同一套元数据
- 工具层能独立做回归测试

## 5. 这版为什么更适合新手

旧版最大的问题不是功能少，而是耦合太深：

- 交互 UI 和协议逻辑写在一起
- System Prompt 写死在代码里
- 统计口径不清楚
- 源码存在编码损坏，读文件本身就会误导学习者

这次重构后，学习路径更线性：

1. 先读 `assistant_cases.json` 看角色设定和命令清单。
2. 再读 `unit5_shared.py` 看协议和状态辅助函数。
3. 再读 `tools.py` 看工具层如何被注册和分发。
4. 最后读 `assistant.py` 看完整运行时循环。

这样顺序更符合“先理解数据，再理解状态，再理解运行时”的认知过程。

## 6. 最小运行方式

### 6.1 交互模式

```powershell
cd C:\path\to\agent-foundry
.\.venv-course\Scripts\Activate.ps1
python projects/phase1-foundations/unit5-smart-assistant/main.py
```

### 6.2 自动演示

```powershell
python projects/phase1-foundations/unit5-smart-assistant/demo.py
```

### 6.3 离线测试

```powershell
python -m unittest discover -s tests/phase1 -p test_phase1_foundations_offline.py -v
```

## 7. 新增的数据文件说明

### 7.1 `assistant_cases.json`

这个文件不是摆设。它现在承担三类课程数据：

- 助手角色与 System Prompt
- CLI 命令说明
- 教学重点与工具使用预期

这意味着你以后要改：

- 助手口吻
- `/help` 里的命令说明
- 课程里强调哪些工具应该在什么场景使用

都可以先改数据，再看代码是否需要改动。

### 7.2 `demo_questions.json`

它保留为单独文件，是为了让自动演示和主配置解耦。

好处：

- 自动演示问题可以独立迭代
- 课程讲解里可以直接把“烟雾测试数据”指向这个文件
- 以后做 CI 或批量演示时，不必碰 System Prompt 配置

## 8. 这节课最容易错的点

### 坑 1：把 tool call 当成普通文本处理

错法：

- 一边收 `delta.tool_calls`
- 一边就直接执行工具

为什么错：

因为参数字符串经常会被拆成多个 chunk，你提前执行拿到的是半截 JSON。

### 坑 2：消息顺序错

错法：

- 先 append `role=tool`
- 后 append `assistant/tool_calls`

为什么错：

因为 `tool_call_id` 的来源消息还没入账，后续协议就不成立。

### 坑 3：会话统计口径混乱

这版代码把几个概念分开了：

- `assistant_messages`：所有 assistant 消息
- `final_responses`：真正给用户看的 assistant 正文
- `tool_rounds`：assistant 发起工具调用的轮次
- `tool_calls`：最终写入的 `role=tool` 消息数

新手最容易把这些东西全部混成“AI 回复数”，然后越看越糊涂。

## 9. 你应该重点观察哪些文件

第一次阅读建议按这个顺序：

1. `projects/phase1-foundations/unit5-smart-assistant/data/assistant_cases.json`
2. `projects/phase1-foundations/unit5-smart-assistant/unit5_shared.py`
3. `projects/phase1-foundations/unit5-smart-assistant/tools.py`
4. `projects/phase1-foundations/unit5-smart-assistant/assistant.py`
5. `projects/phase1-foundations/unit5-smart-assistant/main.py`

如果你反过来直接冲进 `assistant.py`，很容易陷进 streaming 细节里，反而看不清整体结构。

## 10. 这一版的离线验证覆盖了什么

当前离线测试会覆盖：

- 计算器与单位换算
- 笔记创建 / 更新 / 读取 / 列表 / 删除
- 助手配置数据加载
- tool-call buffer 拼接与压缩
- 工具 registry 校验
- session payload 与 stats 的构造

这比旧版只测“某个工具能不能返回字符串”更接近真实工程质量。

## 11. 学完之后你应该能说清楚的话

如果这节课真的学会了，你应该能自己解释下面三句话：

1. 为什么 streaming 下要单独缓存 `tool_calls` 而不是立刻执行。
2. 为什么 `assistant/tool_calls` 消息必须先于 `role=tool` 进入历史。
3. 为什么会话导出要区分“协议层消息”和“用户可见消息”。

讲不清这三句，说明你还停留在“代码能跑”而不是“系统理解到位”的阶段。

## 12. 下一步怎么学

学完 Unit 5，下一步不是盲目加工具，而是进入两个方向：

- Unit 6：把“当前进程里的 messages”升级成真正的记忆系统
- Unit 9：把这个 CLI 循环抽成 API 服务，理解 session_id、日志和持久化边界

这时候你会发现：

CLI 助手、Web 助手、服务端 Agent，本质上共用的是同一个 runtime 思维模型。
