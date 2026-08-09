# 主动学习实验区

这里不是完成示例，而是学习者工作区。建议顺序：先读实验 README，写下预测，独立修改 `starter/`，再运行公开测试；遇到失败时先记录证据，最后才对照 `projects/`。

Windows PowerShell：

```powershell
.\scripts\doctor.ps1
.\scripts\check-unit.ps1 01
```

首轮测试失败是正常现象：starter 中保留了需要学习者实现的核心 TODO。不要把整个完成示例复制进来。

| 实验 | 核心能力 | 完成项目参考 |
| --- | --- | --- |
| Unit 01 | messages 契约、响应边界、import 安全 | `projects/phase1-foundations/unit1-llm-api` |
| Unit 04 | 工具参数校验、结果消息、可恢复失败 | `projects/phase1-foundations/unit4-function-calling` |
| Unit 11 | 状态路由、reducer、显式终止 | `projects/phase2-agent-core/unit11-langgraph` |
| Unit 14 | 评估指标、路由准确率、失败分类 | `projects/phase2-agent-core/unit14-rag-agent` |

提交实验时一并提交 `learning-log.md`，记录预测、失败证据、修复和迁移结果。
