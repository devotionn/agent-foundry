# Unit 11 提示阶梯

## Step 0 — 框架之前的纯函数

Step 0 不需要 LangGraph。若失败，问题在导入或文件路径，不在图算法。

## Step 1 — State 契约

1. 路由可信的前提是状态形状可信；先验证再决策。
2. `messages`、`tool_calls` 是 list，`round_count` 是非负整数，`error` 是字符串或 `None`。
3. `bool` 不应被当作轮次数；缺失必需字段也应给出 `ValueError`。

## Step 2 — 路由与终止

1. 优先问“必须停止吗”，再问“下一步去哪里”。
2. 已有错误或达到最大轮次都返回 `error`；否则有 tool calls 去 `tools`，没有就 `end`。
3. 路由函数开头复用 `validate_state()`，避免两套状态规则漂移。

## Step 3 — Reducer

1. `append` 的教学重点不是 `+`，而是旧状态快照不能被修改。
2. 返回 `[*existing, *update]` 会创建新列表；不要对输入调用 `extend()`。
3. 输入类型错误应在 reducer 边界暴露，而不是在图运行更深处随机崩溃。
