"""Check reference ownership and literal excerpts, never certify entailment."""
from src.models.evidence import EvidenceBasis
from src.models.case import Case, Clue, Deduction, Questioning


def bind_evidence_basis(raw, by_title: dict[str, Clue]) -> EvidenceBasis:
    if not isinstance(raw, dict) or set(raw) != {'facts', 'reasoning', 'limitations'} or not isinstance(raw['facts'], list):
        raise ValueError('evidence_basis requires facts, reasoning and limitations')
    excerpts_by_title: dict[str, list[str]] = {}
    for fact in raw['facts']:
        if not isinstance(fact, dict) or set(fact) != {'clue_title', 'excerpt'}:
            raise ValueError('evidence_basis facts require clue_title and excerpt')
        title = fact['clue_title']
        if not isinstance(title, str) or title not in by_title:
            raise ValueError('evidence_basis references an unknown clue title')
        excerpt = fact['excerpt']
        if not isinstance(excerpt, str) or not excerpt.strip():
            raise ValueError('evidence_basis excerpt must be readable text')
        excerpts_by_title.setdefault(title, []).append(excerpt.strip())
    facts = []
    for title, excerpts in excerpts_by_title.items():
        source = by_title[title]
        excerpt = excerpts[0]
        if len(excerpts) > 1:
            starts = [source.description.find(item) for item in excerpts]
            if min(starts) < 0:
                raise ValueError('evidence_basis excerpt is not in its input description')
            end = max(start + len(item) for start, item in zip(starts, excerpts, strict=True))
            excerpt = source.description[min(starts):end]
        facts.append({'clue_id': source.id, 'excerpt': excerpt})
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


def unanchored_evidence_sources(case: Case) -> dict[str, list[str]]:
    """Find base-record quotes absent from what the player can actually read."""
    from src.domain.player_visibility import player_site
    base = {clue.id: clue for clue in case.clues if clue.tier < 2}
    texts = {key: [] for key in base}
    for site in case.sites:
        for block in player_site(case, site).content_blocks:
            for key in block.linked_clue_ids:
                if key in base and base[key].site_type == site.site_type:
                    texts[key].append(block.raw_content)
    unanchored = {}
    for rule in [*case.deductions, *case.questionings]:
        if rule.evidence_basis is None:
            continue
        missing = sorted({fact.clue_id for fact in rule.evidence_basis.facts if fact.clue_id in base and
                          not any(fact.excerpt in text for text in texts[fact.clue_id])})
        if missing:
            unanchored[rule.id] = missing
    return unanchored


def evidence_source_issues(case: Case) -> list[str]:
    return [f'rule {rule_id} evidence_basis input {key} is not quoted in a readable source'
            for rule_id, keys in unanchored_evidence_sources(case).items() for key in keys]
