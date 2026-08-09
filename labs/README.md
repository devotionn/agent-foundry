# 主动学习实验区

这里不是完成示例，而是学习者工作区。每个实验都遵循同一条学习循环：

1. 复制 `learning-log.template.md` 并写下预测；
2. 运行 Step 0，先证明环境和导入路径正常；
3. 一次只运行一个 Step，只修改一个概念；
4. 卡住时依次读取 `hints.md`，记录用了哪一级帮助；
5. 全部步骤通过后完成反例和迁移挑战；
6. 最后才对比 `reference/` 或 `projects/`，并解释设计差异。

Windows PowerShell：

```powershell
.\scripts\doctor.ps1
.\scripts\check-unit.ps1 01 -Step 0
.\scripts\check-unit.ps1 01 -Step 1
```

Linux、macOS 或不使用 PowerShell 时，直接运行同一组 pytest：

```bash
python -m pytest labs/unit01-llm-api/tests -q -k step0
python -m pytest labs/unit01-llm-api/tests -q -k step1
```

Step 0 应该直接通过；后续首轮失败是正常现象，因为 starter 保留了核心 TODO。若 Step 0 失败，先修环境，不要误改业务代码。

| 实验 | 核心能力 | 完成项目参考 |
| --- | --- | --- |
| Unit 01 | messages 契约、响应边界、import 安全 | `projects/phase1-foundations/unit1-llm-api` |
| Unit 04 | 工具参数校验、结果消息、可恢复失败 | `projects/phase1-foundations/unit4-function-calling` |
| Unit 11 | 状态路由、reducer、显式终止 | `projects/phase2-agent-core/unit11-langgraph` |
| Unit 14 | 评估指标、路由准确率、失败分类 | `projects/phase2-agent-core/unit14-rag-agent` |

当前只有这四个单元拥有完整评测实验，其余单元仍在扩展中。提交实验时一并提交 `learning-log.md`，记录预测、第一失败证据、心智模型变化、反例和迁移结果。
