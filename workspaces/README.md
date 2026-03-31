# Workspaces

`workspaces/` contains production-style AI agent projects that sit on top of the tutorial path in the root repository.

These are not small lesson demos. Each workspace is intended to be a real project with its own docs, tests, runtime setup, and future split-out potential.

## What Belongs Here

- End-to-end agent systems with clear product scope
- Projects with their own API, data flow, tests, and deployment story
- Work that is portfolio-grade and can stand on its own outside the tutorial phases

## Current Workspaces

| Workspace | Status | Focus |
| --- | --- | --- |
| [`smart-doc-agent`](./smart-doc-agent/README.md) | Active | Document QA, retrieval, grounded answers, and citation-aware RAG |
| [`support-ops-agent`](./support-ops-agent/README.md) | Active | Support ticket operations, HITL review flows, audit trail, and operator console |
| [`research-ops-agent`](./research-ops-agent/README.md) | Scaffold | Research planning, multi-tool orchestration, evidence ledger, and report generation |

## Relationship to the Rest of the Repo

- `projects/` is the structured learning path.
- `workspaces/` is where those skills are turned into delivery-grade systems.
- A workspace should be able to evolve into its own standalone repository later.

## Public Repo Guidance

The source code, docs, tests, and reproducible configs for each workspace belong in Git.

Local-only items do not:

- `.env` files and secrets
- local databases and vector indexes
- `node_modules`, `.next`, virtual environments, and cache directories
- one-off generation scripts that are not part of the documented developer workflow
