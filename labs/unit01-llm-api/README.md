# Unit 01 实验：API 边界而不是“成功调一次模型”

## 学习目标

- 构建合法的 system/user 消息；
- 从兼容 OpenAI 的响应字典中安全提取文本和 token 用量；
- 解释为什么模块 import 时不能创建外部客户端；
- 在换成另一个业务 Prompt 后保持消息契约不变。

## 先预测

运行测试前写下：缺少 `choices`、`content=None`、没有 `usage` 时程序应该返回什么，哪些情况必须抛错。

## 实验

完成 `starter/api_boundary.py` 中三个 TODO，然后运行：

```powershell
.\scripts\check-unit.ps1 01
```

## 故障实验

把客户端创建临时放到模块顶层，并在没有 API Key 或存在错误代理时 import 文件。记录错误发生在“导入、构造、请求”哪个阶段，再恢复延迟创建。不要提交密钥。

## 迁移挑战

增加 `build_translation_messages(text, target_language)`，要求调用方不能插入新的 system 指令，并为恶意输入编写测试。

## 评分

- 公共测试 40%；边界与错误信息 20%；import 根因分析 20%；迁移挑战 20%。

## 退出卡

为什么“API Key 已配置”不等于模块可以安全 import？响应解析为什么应与 SDK 客户端生命周期分开？
