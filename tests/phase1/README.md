# Phase 1 离线验证

运行方式：

```bash
python -m unittest discover tests/phase1 -v
```

这组测试不依赖真实 LLM 请求，当前覆盖两层内容：

- Unit 1-5 的输入装配、JSON 清洗、异步测速辅助逻辑、工具兜底、笔记生命周期
- Unit 6-9 的摘要兜底、schema 校验、规则评测、本地工具函数

对应测试文件：

- `tests/phase1/test_phase1_foundations_offline.py`
- `tests/phase1/test_phase1_offline.py`
