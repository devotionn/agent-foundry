# Agent Foundry

Portfolio-ready open-source workspace for AI agent engineering.

`Agent Foundry` is a practical repository for learning, building, and showcasing AI agent systems end to end. It combines structured tutorials, reusable engineering patterns, and production-style workspaces in one place.

这是一个同时服务于教程学习、工程实验和作品集展示的 AI Agent 仓库。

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
| `requirements/` | Shared dependency groups for different learning stages |
| `tests/` | Offline validation for the tutorial phases |
| `workspaces/` | Production-style AI agent projects that can later be split out |

## Featured Workspaces

| Workspace | Stack | Focus |
| --- | --- | --- |
| [`workspaces/smart-doc-agent`](workspaces/smart-doc-agent/README.md) | FastAPI, LangGraph, ChromaDB, Next.js | Document QA, grounded answers, citations, RAG workflow |
| [`workspaces/support-ops-agent`](workspaces/support-ops-agent/README.md) | FastAPI, LangGraph, evals, HITL console, Next.js | Ticket operations, review flows, audit trail, agent runtime, retrieval |

## Learning Path

1. **Phase 0**: environment setup, Python tooling, command line, and debugging basics.
2. **Phase 1**: single-agent fundamentals built from first principles.
3. **Phase 2**: LangChain, LangGraph, RAG, retrieval, and workflow orchestration.
4. **Phase 3**: portfolio packaging, interview preparation, and advanced directions.
5. **Workspaces**: production-style systems that turn the learning path into real projects.

If you are new to the repo, start here:

- [`docs/ROADMAP.md`](docs/ROADMAP.md)
- [`docs/phase0/environment-setup.md`](docs/phase0/environment-setup.md)
- [`workspaces/README.md`](workspaces/README.md)

## Quick Start

### 1. Create a virtual environment

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Linux / macOS:

```bash
python -m venv .venv
source .venv/bin/activate
```

### 2. Install shared dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure environment variables

```powershell
Copy-Item .env.example .env
```

Then fill in the required API key in `.env`.

### 4. Run the tutorial test suites

```bash
python -m unittest discover tests/phase1 -v
python -m unittest discover tests/phase2 -v
```

### 5. Explore the workspaces

Each workspace has its own setup and runtime instructions:

- [`workspaces/smart-doc-agent/README.md`](workspaces/smart-doc-agent/README.md)
- [`workspaces/support-ops-agent/README.md`](workspaces/support-ops-agent/README.md)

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
