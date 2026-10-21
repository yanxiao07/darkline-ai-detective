"""Read-only deterministic evaluation; no model, database, or publication imports."""
import hashlib
import json

from pydantic import ValidationError

from src.domain.case_validator import CaseValidationError, validate_case
from src.domain.character_availability import contact_unavailable_reason
from src.domain.player_visibility import player_site
from src.domain.evidence_basis import evidence_basis_issues, evidence_source_issues, unanchored_evidence_sources
from src.models.case import Case


EVALUATOR_VERSION = '3'


def _missing_ids(data) -> list[dict]:
    if not isinstance(data, dict):
        return []  # Pydantic reports the shape error without echoing the input.
    issues = []
    def check(row, path):
        if isinstance(row, dict) and (not isinstance(row.get('id'), str) or not row['id'].strip()):
            issues.append({'path': [*path, 'id'], 'type': 'missing_stable_id'})
    check(data, [])
    for field in ('characters', 'clues', 'sites', 'deductions', 'questionings', 'timeline'):
        rows = data.get(field)
        for index, row in enumerate(rows if isinstance(rows, list) else []):
            check(row, [field, index])
            blocks = row.get('content_blocks') if isinstance(row, dict) and field == 'sites' else None
            for block_index, block in enumerate(blocks if isinstance(blocks, list) else []):
                check(block, [field, index, 'content_blocks', block_index])
    return issues


def evaluate_case_bytes(payload: bytes, *, profile: str, require_local_verdict: bool = False) -> dict:
    if profile not in {'legacy', 'generated'}:
        raise ValueError('Unknown evaluation profile')
    report = {
        'schema_version': 1, 'evaluator_version': EVALUATOR_VERSION, 'profile': profile,
        'input_sha256': hashlib.sha256(payload).hexdigest(),
        'deterministic_passed': False, 'semantic_review': 'required', 'quality_approved': False,
        'checks': {},
    }
    try:
        missing_ids = _missing_ids(json.loads(payload))
    except (ValueError, UnicodeError):
        missing_ids = []  # The schema parser below provides a safe location.
    if missing_ids:
        report['checks']['schema'] = {'passed': False, 'issues': missing_ids}
        return report
    try:
        case = Case.model_validate_json(payload)
    except ValidationError as error:
        report['checks']['schema'] = {'passed': False, 'issues': [
            {'path': list(issue['loc']), 'type': issue['type']}
            for issue in error.errors(include_input=False, include_url=False)]}
        return report
    report.update(case_id=case.id, title=case.title)
    report['checks']['schema'] = {'passed': True, 'issues': []}
    try:
        validate_case(case, generated=profile == 'generated')
        issues = []
    except CaseValidationError as error:
        issues = sorted(error.issues)
    report['checks']['structure'] = {'passed': not issues, 'issues': issues}
    rules = [*case.deductions, *case.questionings]
    basis_issues = evidence_basis_issues(case.clues, rules, required=profile == 'generated')
    unanchored = unanchored_evidence_sources(case)
    if profile == 'generated':
        basis_issues.extend(evidence_source_issues(case))
    report['checks']['evidence_basis'] = {'passed': not basis_issues, 'issues': basis_issues}
    report['evidence'] = {
        'total_rules': len(rules),
        'covered_rule_ids': sorted(rule.id for rule in rules if rule.evidence_basis is not None and
                                  not evidence_basis_issues(case.clues, [rule])),
        'missing_rule_ids': sorted(rule.id for rule in rules if rule.evidence_basis is None),
        'source_unverified_rule_ids': sorted(unanchored),
        'invalid_rule_ids': sorted(rule.id for rule in rules if rule.evidence_basis is not None and
                                  evidence_basis_issues(case.clues, [rule])),
    }

    base = {clue.id: clue for clue in case.clues if clue.tier < 2}
    records = {clue_id: [] for clue_id in base}
    for site in case.sites:
        for block in player_site(case, site).content_blocks:
            for clue_id in block.linked_clue_ids:
                if clue_id in base and base[clue_id].site_type == site.site_type and block.raw_content.strip():
                    records[clue_id].append(block.raw_content)
    readable = {key for key, texts in records.items() if texts}
    divergent = sorted(key for key, texts in records.items() if texts and
                       not any(base[key].description.strip() in text for text in texts))
    reachable = set(readable)
    rounds = []
    chains = [*case.deductions, *case.questionings]
    unavailable = {person.name for person in case.characters if contact_unavailable_reason(case, person)}
    def can_unlock(chain):
        return (bool(chain.requires) and set(chain.requires) <= reachable and
                getattr(chain, 'speaker', None) not in unavailable)
    while True:
        unlocked = {chain.result_clue_id for chain in chains if can_unlock(chain)} - reachable
        if not unlocked:
            break
        rounds.append(sorted(unlocked))
        reachable.update(unlocked)
    missing = sorted(set(base) - readable)
    unreachable = sorted(clue.id for clue in case.clues if clue.tier >= 2 and clue.id not in reachable)
    blocked = sorted(chain.id for chain in chains if not can_unlock(chain))
    report['coverage'] = {
        'base_records': len(base), 'readable_source_ids': sorted(readable), 'missing_source_ids': missing,
        'divergent_source_ids': divergent, 'unlock_rounds': rounds,
        'unreachable_result_ids': unreachable, 'blocked_chain_ids': blocked,
    }
    source_issues = [f'missing_source:{key}' for key in missing]
    source_differences = [f'divergent_source:{key}' for key in divergent]
    if profile == 'generated':
        source_issues.extend(source_differences)
    report['review_notes'] = (source_differences + [f'unverified_evidence_source:{key}' for key in sorted(unanchored)]
                              if profile == 'legacy' else [])
    reachability_issues = [f'unreachable_result:{key}' for key in unreachable] + [f'blocked_chain:{key}' for key in blocked]
    report['checks']['sources'] = {'passed': not source_issues, 'issues': source_issues}
    report['checks']['reachability'] = {'passed': not reachability_issues, 'issues': reachability_issues}
    claims = case.solution.verdict_claims
    closure_claims = []
    for claim in claims:
        available, unavailable_sets = [], []
        for evidence in claim.evidence_sets:
            (available if set(evidence) <= reachable else unavailable_sets).append(list(evidence))
        closure_claims.append({'id': claim.id, 'category': claim.category,
                               'reachable_evidence_sets': available,
                               'unreachable_evidence_sets': unavailable_sets})
    closure_issues = [f'unreachable_verdict_claim:{claim["id"]}' for claim in closure_claims
                      if not claim['reachable_evidence_sets']]
    if require_local_verdict and not claims:
        closure_issues.append('local_verdict_required')
    report['checks']['closure'] = {'passed': not closure_issues, 'issues': closure_issues}
    report['deterministic_passed'] = all(check['passed'] for check in report['checks'].values())
    report['closure'] = {
        'mode': 'local' if claims else 'model',
        'deterministic_ready': bool(claims) and report['deterministic_passed'],
        'missing_categories': sorted({'identity', 'opportunity', 'result'} - {c.category for c in claims}),
        'claims': closure_claims,
    }
    return report
