# Spec: World Echoes in News and Social Sites

> 2026-10-20 用户澄清后的现行规则见 [独立案卷与已侦破旧案回声](case-isolation-and-resolved-echoes.md)：新闻、微博、朋友圈均可讨论旧案，但必须已经侦破；下文 ongoing 规则仅保留历史设计记录，不再执行。

## Objective

Make generated cases feel like events in one persistent city rather than isolated dossiers. New cases may contain small, unrelated news and social-media echoes of earlier cases:

- Every published case may appear as an **ongoing public discussion** with public facts and competing guesses only.
- A case may appear as a **resolved echo** only after at least one local investigation has `solved=true`; resolved echoes may name the offender and describe the official outcome.

The feature must increase world continuity without turning historical cases into clues or leaking an unsolved case's solution.

## Existing Behavior and Gap

`CaseGenerator._build_sites_parallel` already has a solved-case easter-egg prompt for news and social noise blocks. It currently has three gaps:

1. It has no public, unresolved discussion state.
2. It directly couples solved-case loading to the generator rather than a spoiler-aware world-event contract.
3. Its path parsing uses `/`, so Windows case paths can fail to match solved investigation IDs and suppress all resolved echoes.

## Assumptions

1. This is a single local shared game world: once any local investigation solves a case, later generated cases may refer to that public resolution.
2. Echoes are generated only in newly created cases. Existing case website content is not retroactively regenerated.
3. News and social posts remain unrelated `noise` blocks, never carry `linked_clue_ids`, and cannot affect a new case's solution.
4. At most three historical echoes are injected into one new case, keeping the primary investigation readable and prompt cost bounded.

## Tech Stack

- Python 3.11, FastAPI, SQLAlchemy 2, Pydantic 2, LangChain/LangGraph 1.x
- Existing sources: case JSON, compact case-memory index, and `investigations.solved`
- Tests: pytest; frontend changes only if a visible echo marker is added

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
server/src/services/world_echo_service.py   # visibility-filtered historical event summaries
server/src/agent/case_generator.py          # requests and injects world-echo context
server/src/agent/prompts/case_generation.py # explicit news/social echo rules
server/tests/test_world_echo_service.py     # spoiler and ordering tests
server/tests/test_case_generator.py         # noise-only prompt injection tests
docs/specs/world-echoes.md                  # this specification
```

## Design

### Visibility Contract

`WorldEcho` is a derived event, never a second source of case truth.

| State | Source | Allowed fields | Forbidden fields |
| --- | --- | --- | --- |
| `ongoing` | Every published case without a solved investigation | title, broad location, public briefing excerpt, public concern/question | offender, motive, method, hidden clue, definitive language |
| `resolved` | Published case with any `investigations.solved=true` row | ongoing fields plus offender, short official outcome | complete solution, hidden clue chain, detailed method |

The service returns at most two newest resolved echoes and one newest ongoing echo. It excludes tutorials, malformed files, and the case currently being generated.

### News and Social Injection

Only `news` and `social` site generation receives the world-echo context.

- **News:** resolved echoes can be a short police follow-up or court/police bulletin; ongoing echoes can be a cautious continuing-coverage item.
- **Social:** resolved echoes can produce reactions, debate about the verdict, or concern for victims; ongoing echoes can produce theories, rumors, and “wait for official notice” replies.
- Every echo is a `noise` block with empty `linked_clue_ids` and metadata such as `world_echo=true`, `referenced_case_id`, and `echo_state`.
- The model may omit an echo if the site has insufficient noise capacity; it must never displace a required clue block.

### Persistence and Correctness

No extra permanent event database is required. At generation time, `WorldEchoService` combines compact case-memory records with the existing investigation table. This makes visibility immediately reflect a solved investigation and preserves rebuildability.

File IDs are derived from `Path.stem`, never string splitting, so Windows and POSIX paths behave identically.

### Virtual Timeline Rules

World echoes are ordered by the fictional `time_period`, never by the machine's generation timestamp.

1. The new case skeleton establishes its `time_period` before website content is generated.
2. An echo source is eligible only when its parsed virtual start date is earlier than the new case's parsed virtual start date.
3. An `ongoing` echo expires 21 virtual days after its source case starts, preventing stale “still unfolding” coverage.
4. A `resolved` echo becomes eligible one virtual day after the source case starts and only when the player has solved it in the local investigation record.
5. If either date cannot be safely parsed, the source is omitted rather than guessed. Site prompts may use the supplied relative timing note but must not invent conflicting absolute dates.

## Reference Pattern

The persistent-world goal follows the model demonstrated by *Shadows of Doubt*: its official store description describes a procedurally generated, persistent city in which NPC lives continue independently. This feature adopts the relevant principle at this app's smaller scale: prior events create bounded, readable consequences rather than an unlimited simulated feed.

The separate ongoing/resolved summaries follow long-term-memory separation: retrieve only task-relevant, visibility-filtered facts instead of inserting complete historical records into every prompt.

Sources:

- Shadows of Doubt official Steam page: https://store.steampowered.com/app/986130/Shadows_of_Doubt/
- LangGraph memory overview: https://docs.langchain.com/oss/python/concepts/memory

## Code Style

```python
echoes = await world_echo_service.recent_echoes(db, limit=3)
world_echo_context = world_echo_service.render_for_site(site_type, echoes)

# The prompt can only place the context in unrelated noise blocks.
```

Use Pydantic models for the derived event contract. Keep solution fields out of `ongoing` records by construction, not merely by prompt instruction.

## Testing Strategy

- Unit test that an unsolved case never exposes offender, motive, or method.
- Unit test that a solved case exposes only the permitted short outcome fields.
- Unit test `Path.stem` correctly matches Windows-style stored paths and solved IDs.
- Unit test virtual-time filtering excludes later cases, stale ongoing cases, and same-day resolutions.
- Generator test verifies echo instructions are sent only to news/social prompts and explicitly require noise blocks with empty clue links.
- Run the complete backend suite after the feature; run frontend lint/build only if metadata becomes visible in UI.

## Boundaries

- Always: enforce visibility in code, cap echoes at three, preserve required clue blocks, and add regression tests.
- Ask first: retroactively mutate existing case websites, add player accounts/individual visibility, or expose an archive UI of spoilers.
- Never: let an unresolved echo mention a culprit, motive, method, or hidden clue; treat an echo as evidence for the new case; pass complete historical solutions into the site prompt.

## Success Criteria

- [ ] New news/social sites contain occasional historical echoes as unrelated noise.
- [ ] Unsolved cases produce only public discussion with no hidden-answer data.
- [ ] Solved cases may produce a clear but short resolution echo.
- [ ] Resolved echo loading works on Windows paths.
- [ ] A new case's required clue coverage and validator result are unchanged.
- [ ] Full backend test suite passes.

## Open Questions

None for the first implementation. Per-player world timelines need authentication and are intentionally out of scope.
