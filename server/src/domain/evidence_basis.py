"""Check reference ownership and literal excerpts, never certify entailment."""
from src.models.evidence import EvidenceBasis
from src.models.case import Clue, Deduction, Questioning


def bind_evidence_basis(raw, by_title: dict[str, Clue]) -> EvidenceBasis:
    if not isinstance(raw, dict) or set(raw) != {'facts', 'reasoning', 'limitations'} or not isinstance(raw['facts'], list):
        raise ValueError('evidence_basis requires facts, reasoning and limitations')
    facts = []
    for fact in raw['facts']:
        if not isinstance(fact, dict) or set(fact) != {'clue_title', 'excerpt'}:
            raise ValueError('evidence_basis facts require clue_title and excerpt')
        title = fact['clue_title']
        if not isinstance(title, str) or title not in by_title:
            raise ValueError('evidence_basis references an unknown clue title')
        facts.append({'clue_id': by_title[title].id, 'excerpt': fact['excerpt']})
    return EvidenceBasis(facts=facts, reasoning=raw['reasoning'], limitations=raw['limitations'])


def evidence_basis_issues(clues: list[Clue], rules: list[Deduction | Questioning], *, required: bool = False) -> list[str]:
    by_id = {clue.id: clue for clue in clues}
    issues = []
    for rule in rules:
        basis = rule.evidence_basis
        path = f'rule {rule.id} evidence_basis'
        if basis is None:
            if required:
                issues.append(f'rule {rule.id} requires evidence_basis')
            continue
        ids = [fact.clue_id for fact in basis.facts]
        if len(set(ids)) != len(ids) or set(ids) != set(rule.requires):
            issues.append(f'{path} must quote each actual input exactly once')
        for fact in basis.facts:
            source = by_id.get(fact.clue_id)
            if source is None or fact.excerpt not in source.description:
                issues.append(f'{path} excerpt is not in input {fact.clue_id} description')
    return issues
