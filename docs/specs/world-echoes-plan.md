# Implementation Plan: World Echoes

> 2026-10-20 用户澄清后，旧案回声只引用已经侦破的案件；新闻、微博、朋友圈均可出现，但由程序编排，不进入本案证据和人物关系。现行规则见 [案卷隔离与已破回声](case-isolation-and-resolved-echoes.md)，下文 ongoing 与模型自由编排步骤是历史方案。

## Architecture Decisions

- Replace generator-local solved-case loading with a dedicated `WorldEchoService`, which is the sole spoiler boundary.
- Use parsed fictional case dates to determine chronology. Omit ambiguous records instead of deriving dates from file modification time.
- Generate echoes only as bounded news/social noise; they are never clues, deductions, or changes to prior case files.

## Task List

### Task 1: Build the visibility and chronology service

**Acceptance criteria:**
- `ongoing` records contain only public data; `resolved` records include the permitted short outcome.
- Records are filtered and ordered with the virtual-timeline rules.
- Solved-ID lookup works independently of Windows or POSIX path separators.

**Verify:** `python -m pytest tests/test_world_echo_service.py -q`

**Files:** `server/src/services/world_echo_service.py`, `server/tests/test_world_echo_service.py`

### Task 2: Inject world echoes into site generation

**Acceptance criteria:**
- The skeleton date determines eligible echoes before news/social generation.
- Only news/social prompts receive the bounded echo context.
- Prompt rules require unrelated noise blocks, empty clue links, reference metadata, and timeline consistency.

**Verify:** `python -m pytest tests/test_case_generator.py -q`

**Files:** `server/src/agent/case_generator.py`, `server/src/agent/prompts/case_generation.py`, `server/tests/test_case_generator.py`

### Checkpoint

- [ ] Full backend suite passes.
- [ ] Create one new case manually and inspect that any echo timestamps precede its virtual case date.

## Risks and Mitigations

| Risk | Mitigation |
| --- | --- |
| Historical cases use unparseable time text | Exclude them from echoes instead of guessing chronology. |
| LLM treats an echo as a clue | Require `noise` with empty `linked_clue_ids`; preserve validator checks. |
| Prompt bloat | Cap output at two resolved and one ongoing echo. |
