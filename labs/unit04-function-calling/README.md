# Unit 04 实验：构建可恢复的工具边界

## 学习目标

- 安全解析模型产生的 JSON 参数；
- 验证工具是否注册，避免任意函数调用；
- 构造包含 `tool_call_id` 的结果消息；
- 把工具失败作为可观察结果返回给模型。

## 先预测并记录

先画出 `user → assistant(tool_call) → tool → assistant` 四步消息序列，并复制 `labs/learning-log.template.md`。预测非法 JSON、未知工具、缺失参数和工具内部异常分别属于哪种错误。

## 分步实验

| Step | 目标 | 关键区别 |
| --- | --- | --- |
| 0 | 离线导入 | 工具边界不创建模型客户端 |
| 1 | JSON object 参数 | “合法 JSON”不等于“合法关键字参数” |
| 2 | allow-list 与成功结果 | 未注册名称绝不能触发 handler |
| 3 | 错误分类 | 参数错误与工具内部故障必须可区分 |
| 4 | tool-role 消息 | `tool_call_id` 连接两轮协议 |

```powershell
.\scripts\check-unit.ps1 04 -Step 0
.\scripts\check-unit.ps1 04 -Step 1
```

跨平台：`python -m pytest labs/unit04-function-calling/tests -q -k step1`。卡住时使用 `.\scripts\check-unit.ps1 04 -Step 1 -Explain` 或按层阅读 [hints.md](hints.md)。

## 故障实验

分别注入非法 JSON、未知工具、缺失参数和工具内部异常。每个失败都应产生稳定错误类型，不得让 Agent 直接崩溃或执行未注册对象。

## 迁移挑战

新增订单状态查询工具。参数必须包含非空 `order_id`，结果不得泄露其他订单字段。为越权式参数编写测试。

## 评分与退出卡

公共测试 40%，错误分类 20%，消息序列解释 20%，迁移挑战 20%。解释 `tool_call_id` 为什么不能由工具自行生成，以及为什么不能直接 `globals()[name]()`。

完成自己的实现、反例和迁移后，才查看 `reference/tool_boundary.py`。参考实现由同一套公开测试在 CI 中维护，但它不是唯一合法写法。
