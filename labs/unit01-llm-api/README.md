# Unit 01 实验：API 边界而不是“成功调一次模型”

## 学习目标

- 构建合法的 system/user 消息；
- 从兼容 OpenAI 的响应字典中安全提取文本和 token 用量；
- 解释为什么模块 import 时不能创建外部客户端；
- 在换成另一个业务 Prompt 后保持消息契约不变。

## 先预测

运行测试前写下：缺少 `choices`、`content=None`、没有 `usage` 时程序应该返回什么，哪些情况必须抛错。

先复制学习日志：

```powershell
Copy-Item labs/learning-log.template.md labs/unit01-llm-api/learning-log.md
```

## 分步实验

| Step | 目标 | 通过后你应该能解释 |
| --- | --- | --- |
| 0 | 导入与公开接口 | 为什么纯解析模块不需要 API Key |
| 1 | messages 契约 | role、顺序和非空校验为什么属于边界 |
| 2 | assistant 文本解析 | SDK 响应缺字段时为什么要转成稳定错误 |
| 3 | token usage | 为什么缺失 usage 与非法 usage 不是一回事 |

一次只运行一步：

```powershell
.\scripts\check-unit.ps1 01 -Step 0
.\scripts\check-unit.ps1 01 -Step 1
```

跨平台等价命令：

```bash
python -m pytest labs/unit01-llm-api/tests -q -k step1
```

卡住时运行 `.\scripts\check-unit.ps1 01 -Step 1 -Explain`，再逐级阅读 [hints.md](hints.md)。不要一开始运行全部测试，让三个 TODO 同时制造噪声。

## 故障实验

把客户端创建临时放到模块顶层，并在没有 API Key 或存在错误代理时 import 文件。记录错误发生在“导入、构造、请求”哪个阶段，再恢复延迟创建。不要提交密钥。

## 迁移挑战

增加 `build_translation_messages(text, target_language)`，要求调用方不能插入新的 system 指令，并为恶意输入编写测试。

## 评分

- 公共测试 40%；边界与错误信息 20%；import 根因分析 20%；迁移挑战 20%。

## 退出卡

为什么“API Key 已配置”不等于模块可以安全 import？响应解析为什么应与 SDK 客户端生命周期分开？

全部完成并写完日志后，才对比 `reference/api_boundary.py`。可用 `.\scripts\check-unit.ps1 01 -Reference` 验证参考实现；重点记录“为什么不同”，不要复制后把测试变绿当作学会。
