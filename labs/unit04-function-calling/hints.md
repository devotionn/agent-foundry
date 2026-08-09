# Unit 04 提示阶梯

## Step 0 — 导入边界

Step 0 只验证模块能离线导入以及三个边界函数存在。失败时先修环境或文件结构。

## Step 1 — JSON 参数

1. `json.loads()` 成功不代表结果适合 `handler(**arguments)`。
2. 数组、字符串、数字和 `null` 都是合法 JSON，但不是关键字参数对象。
3. 把 JSON 解码错误和“解码后不是 dict”统一转换成 `ValueError`，同时保留明确消息。

## Step 2 — Allow-list 与成功路径

1. 工具名只能从 `registry` 查找；未知名称不能触碰任何 handler。
2. 成功结果也要包装成稳定协议：`ok` 和 `result`。
3. 先取 `handler = registry.get(name)`，为空时立即返回，再执行 `handler(**arguments)`。

## Step 3 — 可恢复失败

1. 缺少或多余参数、工具内部 bug 都可能表现为 `TypeError`，因此不能只看异常类型。
2. 先用 `inspect.signature(handler).bind(**arguments)` 验证参数绑定；这里失败才归为 `invalid_arguments`。
3. 参数绑定通过后再调用工具；执行阶段的任何异常（包括内部 `TypeError`）归为 `tool_error`。两类错误都返回结构化 payload。

## Step 4 — Tool Message

1. 下一轮模型要靠 `tool_call_id` 把结果和之前的调用意图对应起来。
2. `content` 必须是 JSON 字符串，不是 Python 字典。
3. `json.dumps(payload, ensure_ascii=False)` 可以保留中文可读性；其余协议字段原样放入新字典。
