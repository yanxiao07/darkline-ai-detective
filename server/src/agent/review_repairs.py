"""Apply small review corrections to an isolated draft before another full review."""
from src.agent.generation_draft import GenerationDraft
from src.domain.case_validator import CaseValidationError
from src.domain.evidence_basis import evidence_basis_issues
from src.domain.verdict_rules import verdict_claim_issues


def repaired_draft(draft: GenerationDraft, edits: list, reachable: set[str]) -> GenerationDraft:
    failure = CaseValidationError(['story review proposed an invalid local correction'])
    if not isinstance(edits, list) or not 1 <= len(edits) <= 8:
        raise failure
    candidate = draft.model_copy(deep=True)
    fields = {'clues': {'analysis', 'description'}, 'timeline': {'description'},
              'deductions': {'reasoning', 'limitations'}, 'questionings': {'reasoning', 'limitations'},
              'verdict_claims': {'evidence_sets'}}
    seen = set()
    for edit in edits:
        if not isinstance(edit, dict) or set(edit) != {'section', 'id', 'field', 'value'}:
            raise failure
        section, key, field = (edit[k] for k in ('section', 'id', 'field'))
        if not all(isinstance(s, str) for s in (section, key, field)):
            raise failure
        path = (section, key, field)
        if field not in fields.get(section, ()) or path in seen:
            raise failure
        seen.add(path)
        row = next((r for r in getattr(candidate, section) if r.id == key), None)
        if row is None or (section == 'clues' and field == 'description' and row.tier < 2):
            raise failure
        if section == 'timeline' and (row.source_clue_id or row.source_excerpt):
            raise failure
        if section in {'deductions', 'questionings'}:
            row = row.evidence_basis
            if row is None:
                raise failure
        value = edit['value']
        if field != 'evidence_sets' and (not isinstance(value, str) or not 1 <= len(value.strip()) <= 1200):
            raise failure
        if getattr(row, field) == value:
            raise failure
        try:
            validated = type(row).model_validate({**row.model_dump(), field: value}, strict=True)
        except ValueError:
            raise failure from None
        setattr(row, field, getattr(validated, field))
    if (verdict_claim_issues(candidate.verdict_claims, candidate.clues, reachable, required=True)
            or evidence_basis_issues(candidate.clues, [*candidate.deductions, *candidate.questionings], required=True)):
        raise failure
    return candidate

