# Unit 01 提示阶梯

先读当前 Step 的提示 1；仍然卡住再向下展开。提示的目的不是替你写代码，而是让你找到下一个可验证动作。

## Step 0 — 导入边界

Step 0 不要求改代码。若它失败，先检查 Python、路径和虚拟环境，不要开始实现 TODO。

## Step 1 — Messages 契约

1. 输出不是任意字典列表：顺序固定为 system → user，键固定为 `role` 和 `content`。
2. 校验应发生在构造消息之前；只含空白字符也属于空输入。
3. 可以先写一个“小型守卫函数”，专门判断值是不是非空字符串，再返回两个新字典。

## Step 2 — 响应文本边界

1. 先画路径：`response → choices[0] → message → content`。
2. 缺键、空列表、`None`、空白文本最终都应变成调用者能理解的同一种边界错误。
3. 在最外层捕获 `KeyError`、`IndexError`、`TypeError`，再单独校验 `content` 类型和 `strip()` 后是否为空。

## Step 3 — Usage 契约

1. streaming chunk 没有 `usage` 是允许的，因此返回 `None`。
2. 有 `usage` 时，三个字段都必须存在，且必须是非负整数；注意 Python 的 `bool` 也是 `int` 的子类。
3. 逐字段构造一个新字典，不要把服务商原字典未经验证地直接返回。
