# Spec: Case Generation Memory and Final Titles

> 2026-10-20 更新：人物避重已改为全部保存案卷（含教程）的完整姓名硬校验，摘要不再承载人物关系；候选姓名是建议。现行规则见 [案卷隔离与已破回声](case-isolation-and-resolved-echoes.md)，不能仅按下文“最近摘要”判断避重完成。

## Objective

Prevent newly generated cases from reusing recent case titles, character names, occupations, locations, or central story patterns. Each published case contributes a compact, local long-term memory record. A final, case-aware title is generated only after the complete case has been assembled.

Success means a new case receives a bounded avoidance context before generation, its final title is derived from the completed case rather than the skeleton, and a failed title refinement never blocks a playable case from being published.

## Assumptions

1. Memory is scoped to one local installation and must not call an external embedding or vector database service.
2. Recent cases are the meaningful comparison set; the generation prompt has a fixed context budget.
3. A short additional LLM call for final title refinement is acceptable. It should use a small output budget and run once per completed case.
4. Existing case JSON files remain the source of truth and can be backfilled into the memory index without regeneration.

## Tech Stack

- Python 3.11, FastAPI, Pydantic 2, LangChain and LangGraph 1.x
- Case source data: `server/data/cases/*.json`
- Existing metadata: SQLite `cases` table
- Tests: pytest

## Commands

```powershell
Set-Location D:\coding\cursor_coding\detective-game\server
.\.venv\Scripts\python.exe -m pytest -q
Set-Location ..\client
npm run lint
npm run build
```

## Project Structure

```text
server/src/services/case_memory_service.py  # compact memory index and retrieval
server/src/services/case_service.py         # writes/removes memory with published cases
server/src/agent/case_generator.py          # injects avoidance context and refines final title
server/src/agent/prompts/case_generation.py # title-refinement prompt
server/data/case_memory.json                # local derived index, not the source of truth
server/tests/test_case_memory_service.py    # index/retrieval tests
server/tests/test_case_generator.py         # context and title behavior tests
docs/specs/                                 # feature specifications
```

## Design

### Long-Term Case Memory

On publication, write one compact record containing: case ID, final title, crime type, location, time period, character names, occupations, and bounded excerpts of briefing, motive, and method. Existing case JSON files are used to rebuild the index when it is absent or stale.

Before a new generation, retrieve at most eight most recent records. The prompt receives only an avoidance brief: titles, character names, occupations, locations, crime types, and short story fingerprints. It never receives case solutions verbatim.

The model must choose distinct names, title imagery, location/occupation combinations, motive, and method. Deterministic post-processing rejects exact normalized title/name collisions where possible; it does not attempt unconstrained semantic similarity scoring.

### Final Title Stage

The skeleton title is treated as a working title. After characters, timeline, clues, sites, and solution have been assembled, a title-refinement prompt receives the completed public case synopsis plus the title portion of the memory brief. It returns one concise Chinese title.

The result must be non-empty, trimmed, within 4-24 characters, and not exactly match an existing normalized title. A duplicate or malformed result gets one constrained retry. If refinement remains unavailable, keep the already generated working title so a valid case can still publish.

## Code Style

```python
memory = memory_service.build_avoidance_context(limit=8)
title = await generator.refine_title(case, memory)
case.title = title or case.title
```

Use typed Pydantic models for persisted memory records. Keep file I/O inside the memory service. Generation code consumes a rendered bounded context string rather than directly reading JSON files.

## Testing Strategy

- Unit test memory records extract and persist required fields without storing full solutions.
- Unit test retrieval returns newest records first and obeys the eight-record/context-length limits.
- Regression test an existing character name/title produces an avoidance context and exact title collision invokes one retry.
- Test title refinement uses the completed `Case`, not only the skeleton payload.
- Run the full backend test suite; frontend lint/build only if an API or UI surface changes.

## Boundaries

- Always: keep memory local, cap records and prompt size, validate LLM output, preserve existing case JSON compatibility, add regression tests.
- Ask first: add embedding/vector dependencies, introduce cloud storage, expose memory or case solutions through a new public API.
- Never: store API keys in memory, inject complete historical solutions into prompts, block publication solely because the optional final-title call is unavailable.

## Success Criteria

- [ ] Every newly published case creates or updates a compact memory record.
- [ ] Existing case files rebuild the memory index on first use.
- [ ] New case generation receives bounded avoidance constraints covering more than titles.
- [ ] Final title generation happens after complete-case assembly and avoids exact historical title duplication.
- [ ] Failure of memory/title refinement falls back safely without breaking case publication.
- [ ] Full backend tests pass.

## References

- LangGraph memory overview: https://docs.langchain.com/oss/python/concepts/memory
- Mem0 open-source overview: https://docs.mem0.ai/open-source/overview

## Open Questions

None for the first local implementation. Semantic/vector similarity can be added later when the case archive grows beyond the bounded recent-memory approach.
