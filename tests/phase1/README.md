# Phase 1 离线验证

运行方式：

```bash
python -m pytest tests/phase1 -q
```

这组测试不依赖真实 LLM 请求，当前覆盖两层内容：

- Unit 1-5 的输入装配、JSON 清洗、异步测速辅助逻辑、工具兜底、笔记生命周期
- Unit 6-9 的摘要兜底、schema 校验、规则评测、本地工具函数

对应测试文件：

- `tests/phase1/test_phase1_foundations_offline.py`
- `tests/phase1/test_phase1_offline.py`

课程版本 2026.08 基线：**147 passed**。测试默认不创建真实 API 客户端，也不需要网络。

这些测试验证课程完成示例的代码契约，不等于学习者已经掌握。学习能力验收请进入 `labs/`，完成 starter、故障实验和迁移挑战。
