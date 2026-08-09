# Agent Foundry

Portfolio-ready open-source workspace for AI agent engineering.

English below. 中文版见后文。

`Agent Foundry` is a practical repository for learning, building, and showcasing AI agent systems end to end. It combines structured tutorials, reusable engineering patterns, and production-style workspaces in one place.

This is an open-source AI agent engineering repository for structured learning, real project work, and portfolio-ready delivery.

## Why This Repo Exists

- Learn agent engineering from fundamentals instead of only running demos.
- Build up from prompt engineering and tool calling to LangGraph, RAG, evaluation, and observability.
- Keep production-style projects in the same repo so the learning path connects directly to portfolio work.
- Maintain split-ready workspaces that can later become standalone repositories.

## What You'll Find

- Foundations: prompt engineering, async Python, function calling, memory, structured output, testing, and logging.
- Frameworks: LangChain, LangGraph, retrieval pipelines, vector databases, and evaluation loops.
- Workspaces: end-to-end projects with APIs, frontends, tests, docs, and deployment configs.
- Engineering practice: environment setup, fixtures, roadmap docs, and project structure that is suitable for real delivery.

## Repository Layout

| Path | Purpose |
| --- | --- |
| `docs/` | Learning notes, roadmap, capstone docs, and reference material |
| `projects/` | Phase-based tutorial units and progressively built examples |
| `labs/` | Learner-owned starters, failure labs, transfer challenges, and public feedback |
| `requirements/` | Shared dependency groups for different learning stages |
| `tests/` | Offline validation for the tutorial phases |
| `workspaces/` | Production-style AI agent projects that can later be split out |

## Featured Workspaces

| Workspace | Stack | Focus |
| --- | --- | --- |
| [`workspaces/smart-doc-agent`](workspaces/smart-doc-agent/README.md) | FastAPI, LangGraph, ChromaDB, Next.js | Document QA, grounded answers, citations, RAG workflow |
| [`workspaces/support-ops-agent`](workspaces/support-ops-agent/README.md) | FastAPI, LangGraph, evals, HITL console, Next.js | Ticket operations, review flows, audit trail, agent runtime, retrieval |
| [`workspaces/research-ops-agent`](workspaces/research-ops-agent/README.md) | FastAPI, LangGraph, MCP, evals, report workflows | Research planning, tool orchestration, evidence ledger, and report generation |

## Learning Path

1. **Phase 0**: environment setup, Python tooling, command line, and debugging basics.
2. **Phase 1**: single-agent fundamentals built from first principles.
3. **Phase 2**: LangChain, LangGraph, RAG, retrieval, and workflow orchestration.
4. **Phase 3**: portfolio packaging, interview preparation, and advanced directions.
5. **Workspaces**: production-style systems that turn the learning path into real projects.

Learning is evidence-based: reading a unit or running its completed example is preparation, not completion. Use the competency map and labs to prove implementation, diagnosis, transfer, and engineering judgment.

If you are new to the repo, start here:

- [`docs/phase0/environment-setup.md`](docs/phase0/environment-setup.md) — set up Python and pass the offline checks first
- [`labs/unit01-llm-api/README.md`](labs/unit01-llm-api/README.md) — complete one guided learning loop
- [`docs/ROADMAP.md`](docs/ROADMAP.md)
- [`docs/CURRICULUM_MAP.md`](docs/CURRICULUM_MAP.md)
- [`labs/README.md`](labs/README.md)

Treat `workspaces/` as later Capstone material, not as the first place to start.

## Quick Start

### 1. Create a virtual environment

Windows PowerShell:

```powershell
python -m venv .venv-course
.\.venv-course\Scripts\Activate.ps1
```

Linux / macOS:

```bash
python -m venv .venv-course
source .venv-course/bin/activate
```

### 2. Install shared dependencies

```bash
python -m pip install -c requirements/course-constraints.txt -r requirements.txt
```

The constraints file pins direct course dependencies and is the reviewed snapshot used by Windows and Ubuntu CI; `requirements/*.txt` still describe the allowed dependency families. It is not a full transitive, hash-locked environment, so the CI matrix is compatibility evidence rather than bit-for-bit reproducibility.

### 3. Pass the offline checks (no API key required)

```bash
python projects/phase0-prep/environment_check.py
python -m pytest labs/unit01-llm-api/tests -q -k step0
python -m pytest tests/phase1 tests/phase2 tests/phase3 -q
```

Windows PowerShell also provides guided wrappers:

```powershell
.\scripts\doctor.ps1
.\scripts\check-unit.ps1 01 -Step 0
```

### 4. Optional Live Track: configure a model provider

```powershell
Copy-Item .env.example .env
```

Only now, if you want to run the explicitly labelled live examples, fill in the provider API key in `.env`. The offline learning path and public tests do not require a key.

### 5. Continue one unit at a time

```bash
python -m pytest labs/unit01-llm-api/tests -q -k step1
```

Read the failure, make one small change in `starter/`, and run the same step again. Each workspace should keep its own virtual environment instead of installing its dependencies into `.venv-course`.

### 6. Explore the workspaces after the learning units

Each workspace has its own setup and runtime instructions:

- [`workspaces/smart-doc-agent/README.md`](workspaces/smart-doc-agent/README.md)
- [`workspaces/support-ops-agent/README.md`](workspaces/support-ops-agent/README.md)
- [`workspaces/research-ops-agent/README.md`](workspaces/research-ops-agent/README.md)

## Repo Policy

This repository intentionally keeps **source code, docs, fixtures, examples, and reproducible configs** in Git, while keeping **secrets, local environments, build outputs, runtime databases, and dependency caches** out of Git.

That means:

- Commit tutorial data, tests, prompts, docs, and lockfiles.
- Do not commit `.env`, API keys, local databases, vector indexes, `node_modules`, `.next`, `.venv`, or cache directories.
- Workspace-level local helper scripts that were only used to generate files once should stay local unless they are part of the documented developer workflow.

## Intended Audience

- Engineers moving from demos to production-style AI agent systems.
- Learners who want a structured progression instead of scattered notebooks.
- Recruiters, interviewers, or collaborators who want to inspect real project code and system thinking in one repo.

## Status

This is an actively evolving repository. The tutorials are the learning spine, and the `workspaces/` directory is the delivery layer.

---

## 中文版

`Agent Foundry` 是一个面向 AI Agent 工程的开源工作区仓库，用来同时承载系统化教程、工程实验和可以放进作品集的完整项目。

## 这个仓库是做什么的

- 从基础开始学习 Agent 工程，而不是只停留在 demo 层。
- 把提示词工程、工具调用、LangGraph、RAG、评测和可观测性串成一条完整学习路径。
- 把真实项目和教程放在同一个仓库里，让学习内容直接连接到作品输出。
- 保持 `workspaces/` 可拆分，后续可以独立演化为单独仓库。

## 这里有什么

- 基础能力：Prompt Engineering、异步 Python、Function Calling、Memory、Structured Output、测试与日志。
- 框架实践：LangChain、LangGraph、检索链路、向量数据库、评测闭环。
- 项目工作区：带 API、前端、测试、文档和部署配置的完整 Agent 项目。
- 工程化配套：环境配置、测试夹具、路线图文档、可持续扩展的仓库结构。

## 仓库结构

| 路径 | 说明 |
| --- | --- |
| `docs/` | 学习笔记、路线图、阶段文档、参考资料 |
| `projects/` | 分阶段教程代码和逐步搭建的示例 |
| `labs/` | 学习者 starter、故障实验、迁移挑战和公开反馈 |
| `requirements/` | 不同学习阶段共用的依赖清单 |
| `tests/` | 教程阶段对应的离线测试 |
| `workspaces/` | 更接近生产项目形态的 Agent 工作区 |

## 重点工作区

| 工作区 | 技术栈 | 关注点 |
| --- | --- | --- |
| [`workspaces/smart-doc-agent`](workspaces/smart-doc-agent/README.md) | FastAPI, LangGraph, ChromaDB, Next.js | 文档问答、基于证据的回答、引用与 RAG |
| [`workspaces/support-ops-agent`](workspaces/support-ops-agent/README.md) | FastAPI, LangGraph, evals, HITL console, Next.js | 工单处理、审核流、审计链路、Agent Runtime、检索 |

## 学习路径

1. **Phase 0**：环境准备、Python 工具链、命令行和调试基础。
2. **Phase 1**：不依赖框架，从原理层搭建单 Agent 基础能力。
3. **Phase 2**：进入 LangChain、LangGraph、RAG、检索工程和工作流编排。
4. **Phase 3**：作品集包装、面试准备和进一步进阶方向。
5. **Workspaces**：把学习路径沉淀为可以展示和扩展的真实项目。

课程采用能力证据制：读完文档或运行完成示例只算准备，不算通过。学习者需要通过实验提交代码正确性、故障诊断、陌生场景迁移和工程决策证据。

如果你第一次进入这个仓库，建议从这里开始：

- [`docs/phase0/environment-setup.md`](docs/phase0/environment-setup.md) —— 先配置 Python 并通过离线检查
- [`labs/unit01-llm-api/README.md`](labs/unit01-llm-api/README.md) —— 完成第一个引导式学习闭环
- [`docs/ROADMAP.md`](docs/ROADMAP.md)
- [`docs/CURRICULUM_MAP.md`](docs/CURRICULUM_MAP.md)
- [`labs/README.md`](labs/README.md)

`workspaces/` 是后期 Capstone 材料，不是新手第一站。

## 快速开始

### 1. 创建虚拟环境

Windows PowerShell：

```powershell
python -m venv .venv-course
.\.venv-course\Scripts\Activate.ps1
```

Linux / macOS：

```bash
python -m venv .venv-course
source .venv-course/bin/activate
```

### 2. 安装共享依赖

```bash
python -m pip install -c requirements/course-constraints.txt -r requirements.txt
```

约束文件固定课程的直接依赖，是 Windows 与 Ubuntu CI 共用、经过评审的版本快照；`requirements/*.txt` 仍负责表达允许范围。它不是包含全部传递依赖和哈希的完整锁文件，因此 CI 矩阵提供的是兼容性证据，不代表逐字节复现。

### 3. 先通过离线检查（不需要 API Key）

```bash
python projects/phase0-prep/environment_check.py
python -m pytest labs/unit01-llm-api/tests -q -k step0
python -m pytest tests/phase1 tests/phase2 tests/phase3 -q
```

Windows PowerShell 还可以使用引导脚本：

```powershell
.\scripts\doctor.ps1
.\scripts\check-unit.ps1 01 -Step 0
```

### 4. 可选 Live Track：配置模型服务

```powershell
Copy-Item .env.example .env
```

只有准备运行明确标记为 live 的示例时，才需要在 `.env` 中填写服务商 API Key。离线学习主线和公开测试不需要密钥。

### 5. 一次只推进一个学习步骤

```bash
python -m pytest labs/unit01-llm-api/tests -q -k step1
```

阅读这一步的失败信息，只在 `starter/` 中做一小处修改，然后重跑同一步。每个 workspace 使用自己的虚拟环境，不要把其依赖安装进课程环境 `.venv-course`。

### 6. 完成学习单元后再进入工作区

每个工作区都有自己的安装、启动和运行说明：

- [`workspaces/smart-doc-agent/README.md`](workspaces/smart-doc-agent/README.md)
- [`workspaces/support-ops-agent/README.md`](workspaces/support-ops-agent/README.md)

## 仓库上传原则

这个仓库会保留源码、文档、测试、示例数据和可复现配置，但不会把本地环境和敏感数据提交到 Git。

也就是说：

- 应该提交：源码、教程资料、测试、提示词、文档、锁文件、`.env.example`
- 不应提交：`.env`、真实 API Key、本地数据库、向量索引、`node_modules`、`.next`、`.venv`、缓存目录
- 一次性本地脚本如果不属于正式开发流程，也应当保留在本地，不进入公开仓库

## 适合谁看

- 想从 demo 过渡到工程化 Agent 系统的开发者
- 想系统学习而不是零散看笔记的学习者
- 想快速了解项目能力、工程思路和实现深度的面试官、招聘方或协作者

## 当前状态

这个仓库会持续演进。教程是主干，`workspaces/` 是可交付项目层。
