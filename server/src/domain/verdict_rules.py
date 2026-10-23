"""Bind untrusted author titles to explicit, private local-verdict evidence sets."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from src.models.case import Clue, Deduction, Questioning, VerdictClaim


CLAIM_TITLES = {
    'identity': '责任人物与证据对应',
    'opportunity': '实际行为与接触机会',
    'result': '行为与案件结果',
}


class AuthorVerdictClaim(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, str_strip_whitespace=True)
    category: Literal['identity', 'opportunity', 'result']
    evidence_sets: list[list[str]] = Field(min_length=1, max_length=6)


def verdict_claim_issues(claims: list[VerdictClaim], clues: list[Clue], reachable: set[str],
                         *, required: bool = False) -> list[str]:
    if not claims:
        return ['generated cases require verdict_claims'] if required else []
    issues = []
    if len({claim.id for claim in claims}) != len(claims) or any(not claim.id.strip() for claim in claims):
        issues.append('verdict claim ids must be nonempty and unique')
    if {claim.category for claim in claims} != set(CLAIM_TITLES):
        issues.append('verdict categories must cover identity, opportunity and result')
    if required and (len(claims) != 3 or any(claim.id != claim.category for claim in claims)):
        issues.append('generated verdict requires exactly three claims with ids equal to their categories')
    by_id = {clue.id: clue for clue in clues}
    for claim in claims:
        prefix = f'verdict claim {claim.id}'
        if not claim.title.strip():
            issues.append(f'{prefix} requires a title')
        if not claim.evidence_sets:
            issues.append(f'{prefix} requires nonempty evidence sets')
        if required and (len(claim.evidence_sets) > 6 or len({frozenset(s) for s in claim.evidence_sets}) != len(claim.evidence_sets)):
            issues.append(f'{prefix} requires 1-6 distinct evidence sets')
        for evidence in claim.evidence_sets:
            if not 1 <= len(evidence) <= 3:
                issues.append(f'{prefix} evidence set requires 1-3 clues')
            if len(set(evidence)) != len(evidence):
                issues.append(f'{prefix} requires distinct clues')
            for clue_id in evidence:
                if clue_id not in by_id:
                    issues.append(f'{prefix} references missing clue {clue_id}')
                elif clue_id not in reachable:
                    issues.append(f'{prefix} references unreachable clue {clue_id}')
                elif by_id[clue_id].is_red_herring:
                    issues.append(f'{prefix} cannot use a red herring')
    return issues


def bind_verdict_claims(raw, clues: list[Clue], deductions: list[Deduction],
                        questionings: list[Questioning]) -> list[VerdictClaim]:
    from src.domain.case_validator import CaseValidationError

    try:
        declarations = TypeAdapter(list[AuthorVerdictClaim]).validate_python(raw)
    except ValidationError as error:
        paths = ['.'.join(map(str, issue['loc'])) for issue in error.errors(include_input=False)]
        raise CaseValidationError([f'verdict_claims has invalid fields at {", ".join(paths)}']) from error
    by_title = {clue.title.strip(): clue for clue in clues}
    if len(by_title) != len(clues):
        raise CaseValidationError(['verdict_claims require unique clue titles'])
    claims = []
    for declaration in declarations:
        evidence_sets = []
        for titles in declaration.evidence_sets:
            if any(title not in by_title for title in titles):
                raise CaseValidationError(['verdict_claims reference an unknown exact clue title'])
            evidence_sets.append([by_title[title].id for title in titles])
        claims.append(VerdictClaim(id=declaration.category, category=declaration.category,
                                  title=CLAIM_TITLES[declaration.category], evidence_sets=evidence_sets))
    reachable = {clue.id for clue in clues if clue.tier < 2}
    while True:
        expanded = reachable | {rule.result_clue_id for rule in [*deductions, *questionings]
                                if rule.requires and set(rule.requires) <= reachable}
        if expanded == reachable:
            break
        reachable = expanded
    issues = verdict_claim_issues(claims, clues, reachable, required=True)
    if issues:
        raise CaseValidationError(issues)
    return claims
