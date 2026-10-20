# Implementation Plan: Case Generation Memory and Final Titles

> 2026-10-20 后续实现已扩展为全卷宗姓名校验、同 ID 指纹刷新与有界局部重试；现行验收见 [来源与网站事实复核](generation-source-and-site-facts.md)，下文保留原始增量计划。

## Architecture Decisions

- Use a local derived JSON index instead of a vector database. The app has a small local case archive and needs deterministic avoidance across recent metadata, not semantic retrieval across an unbounded corpus.
- Keep complete case JSON as the source of truth. The memory index is rebuildable and contains no API credentials or full solutions.
- Treat title refinement as progressive enhancement. A usable working title remains available if the title call fails.

## Task List

### Task 1: Build the compact memory index

**Acceptance criteria:**
- Memory records retain bounded non-spoiler fields needed for variation.
- The index rebuilds from existing case JSON files and returns at most eight newest records.
- Rendered avoidance context is bounded and includes titles, names, occupations, locations, and story fingerprints.

**Verify:** `python -m pytest tests/test_case_memory_service.py -q`

**Files:** `server/src/services/case_memory_service.py`, `server/tests/test_case_memory_service.py`

### Task 2: Keep memory synchronized with publication

**Acceptance criteria:**
- Saving a case updates its memory entry after successful validation.
- Deleting a case removes the entry; a missing/stale index remains recoverable from case files.

**Verify:** `python -m pytest tests/test_case_service.py tests/test_case_memory_service.py -q`

**Files:** `server/src/services/case_service.py`, `server/tests/test_case_service.py`

### Task 3: Inject memory and refine final titles

**Acceptance criteria:**
- Generation uses a bounded avoidance context before skeleton generation.
- A final-title request uses completed case data and retries exactly once for invalid/exact duplicate titles.
- A failed refinement preserves the working title and does not prevent a valid case from publishing.

**Verify:** `python -m pytest tests/test_case_generator.py -q`

**Files:** `server/src/agent/case_generator.py`, `server/src/agent/prompts/case_generation.py`, `server/tests/test_case_generator.py`

## Checkpoints

- After Task 1: memory-only tests pass.
- After Task 2: save/delete tests plus memory tests pass.
- After Task 3: full backend suite passes; run frontend lint/build only if the frontend contract changed.

## Risks and Mitigations

| Risk | Mitigation |
| --- | --- |
| Prompt growth | Limit records to eight and each field to fixed lengths. |
| Index corruption | Rebuild from case JSON when index loading fails. |
| Title service failure | Keep the validated skeleton working title. |
| Spoiler leakage | Do not inject full solutions; only short motive/method fingerprints. |
