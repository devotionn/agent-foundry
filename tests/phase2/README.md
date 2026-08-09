# Phase 2 验证说明

## 1. 默认离线验证

运行方式：

```bash
python -m unittest discover tests/phase2 -v
```

或者指定两个测试文件：

```powershell
cd C:\path\to\agent-foundry
.\.venv-course\Scripts\python.exe -m unittest tests.phase2.test_phase2_offline -v
```

这组测试**不依赖真实 LLM 请求**，当前覆盖：

- Unit 10 的手写 Prompt → LCEL 映射和结构化契约
- Unit 11 的状态路由和线程摘要
- Unit 12 的分块与检索
- Unit 13 的 metadata 过滤和持久化清单
- Unit 14 的检索路由和离线评测

---

## 2. 可选：真实框架 smoke 测试

### 什么时候运行

满足以下**所有条件**时才需要跑这一组：

1. 已经安装了 `langchain_core` 和 `langgraph`（Phase 2 依赖）
2. `.env` 文件已配置 `DASHSCOPE_API_KEY`、`BASE_URL`、`DEFAULT_MODEL`
3. 需要验证真实框架 import 和 runtime 模块能正常运行

> 纯离线学习时不需要运行，常规 CI 也只跑 `test_phase2_offline.py`。

### 安装依赖

```powershell
cd C:\path\to\agent-foundry
.\.venv-course\Scripts\python.exe -m pip install -c requirements/course-constraints.txt -r requirements/phase2.txt
```

### 运行方式

**Windows PowerShell：**

```powershell
# 在项目根目录运行（必须！shared/ 路径依赖根目录）
cd C:\path\to\agent-foundry
$env:RUN_PHASE2_LIVE='1'
.\.venv-course\Scripts\python.exe -m unittest tests.phase2.test_phase2_live_smoke -v
```

**Linux / macOS：**

```bash
cd ~/my-first-agent
RUN_PHASE2_LIVE=1 python -m unittest tests.phase2.test_phase2_live_smoke -v
```

> **不设置 `RUN_PHASE2_LIVE=1` 时，smoke 测试会自动跳过（skip），不会报错。**

### smoke 测试覆盖范围

这组测试**不调用外部模型 API**，但会真实 import 框架并运行 runtime 演示脚本：

| 测试                     | 对应文件                                     | 说明                                          |
| ------------------------ | -------------------------------------------- | --------------------------------------------- |
| Unit10 LangChain smoke   | `unit10-langchain/langchain_runtime_demo.py` | 真实 LangChain 链路（fake_model，离线）       |
| Unit11 LangGraph smoke   | `unit11-langgraph/langgraph_runtime_demo.py` | 真实 StateGraph 构建（fake node，离线）       |
| Unit14 RAG runtime smoke | `unit14-rag-agent/langgraph_rag_runtime.py`  | 真实 LangGraph RAG 图（真实 LLM，需 API Key） |

---

## 3. 完整运行命令（含 Phase 1）

```powershell
cd C:\path\to\agent-foundry
.\.venv-course\Scripts\python.exe -m unittest `
    tests.phase1.test_phase1_foundations_offline `
    tests.phase1.test_phase1_offline `
    tests.phase2.test_phase2_offline -v
```

课程版本 2026.08 的 pytest 基线：**260 passed，8 skipped（共收集 268 项）**。8 项为需要显式开启的 live smoke 路径。

Phase 1 + Phase 2 合并基线：**407 passed，8 skipped**。加上 Unit 17 的 Phase 3 离线契约后，课程总基线为 **411 passed，8 skipped**。

这些数字只证明完成示例的离线契约没有回归。Unit 11 和 Unit 14 的真实学习验收位于 `labs/`，还需要状态轨迹、故障诊断、指标反例和迁移任务。
