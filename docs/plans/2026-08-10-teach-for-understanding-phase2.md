# Teaching-First P0/P1 Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Make every advertised teaching path runnable and turn the four existing labs into progressive, feedback-rich exercises that help learners explain what they built.

**Architecture:** Keep `projects/` as worked examples and `labs/` as learner exercises. Each lab gains step-labelled tests, a hint ladder, a maintained reference implementation, and a learning log. CI validates both learner-facing test contracts and the reference implementations. The course uses `.venv-course` as its single environment name, with live API access presented only after the offline path succeeds.

**Tech Stack:** Python 3.11/3.12, pytest, PowerShell, GitHub Actions, Markdown.

---

## Task 1: Make Unit 17's runnable graph truthful

**Files:**

- Modify: `tests/phase3/test_unit17_offline.py`
- Modify: `projects/phase3-landing/unit17-advanced/advanced_topics_real.py`

1. Add a regression test that constructs the real architecture graph with a fake model and invokes it offline.
2. Run the targeted test and confirm it fails because node names collide with state keys.
3. Rename the conflicting nodes without changing the learner-visible state schema.
4. Re-run the targeted test and confirm the graph completes.

## Task 2: Make the first learning path consistent and honest

**Files:**

- Modify: `README.md`
- Modify: `docs/phase0/environment-setup.md`
- Modify: `projects/phase0-prep/environment_check.py`
- Modify: `docs/phase2/unit12-rag.md`
- Modify: `docs/phase2/unit14-rag-agent.md`
- Modify: `docs/CAPABILITY_MAP.md`
- Modify: course Markdown files containing stale `.venv-course` or machine-specific paths

1. Put Phase 0 before maps and supplementary material in the first-start path.
2. Standardize the course environment name on `.venv-course` and target Python 3.11/3.12.
3. Make offline verification the default path; label API-key setup as the optional Live Track.
4. Replace machine-specific paths with repository-relative or placeholder paths.
5. Correct misleading vector-similarity claims and broken/absolute links.
6. State clearly that four units currently have assessed labs and show the rollout status for the rest.

## Task 3: Turn the four labs into learning loops

**Files:**

- Add: `labs/learning-log.template.md`
- Add: `labs/unit01-llm-api/hints.md`
- Add: `labs/unit01-llm-api/reference/api_boundary.py`
- Modify: `labs/unit01-llm-api/README.md`
- Modify: `labs/unit01-llm-api/tests/test_api_boundary.py`
- Add: `labs/unit04-function-calling/hints.md`
- Add: `labs/unit04-function-calling/reference/tool_boundary.py`
- Modify: `labs/unit04-function-calling/README.md`
- Modify: `labs/unit04-function-calling/tests/test_tool_boundary.py`
- Add: `labs/unit11-langgraph/hints.md`
- Add: `labs/unit11-langgraph/reference/state_machine.py`
- Modify: `labs/unit11-langgraph/README.md`
- Modify: `labs/unit11-langgraph/tests/test_state_machine.py`
- Add: `labs/unit14-rag-eval/hints.md`
- Add: `labs/unit14-rag-eval/reference/eval_contract.py`
- Modify: `labs/unit14-rag-eval/README.md`
- Modify: `labs/unit14-rag-eval/tests/test_eval_contract.py`
- Modify: `scripts/check-unit.ps1`
- Modify: `.github/workflows/course-ci.yml`

1. Label tests by learning step so students can get one focused failure at a time.
2. Add behavioral tests that prevent solutions from merely matching the happy path.
3. Add three-level hints that explain the next reasoning move without immediately revealing code.
4. Add reference implementations, clearly positioned for comparison after an attempt.
5. Add a learning-log template that requires prediction, evidence, explanation, and transfer.
6. Let the checker run a selected step or the reference implementation.
7. Validate all references in CI so answer code cannot silently decay.

## Task 4: Improve reproducibility and platform coverage

**Files:**

- Add or modify: course dependency lock/constraint files
- Modify: `.github/workflows/course-ci.yml`
- Modify: installation documentation

1. Pin or constrain the course verification environment.
2. Run the core course checks on both Ubuntu and Windows.
3. Document the dependency update process instead of allowing silent drift.

## Task 5: Verify, review, commit, and publish

1. Run all lab reference tests, focused starter steps, course tests, compile checks, and Markdown-link checks.
2. Review the diff specifically for teaching clarity and accidental answer leakage.
3. Request an independent code review and address important findings.
4. Commit only the teaching changes, leaving unrelated workspace files untouched.
5. Push `codex/teach-for-understanding` and report the exact commit and checks.
