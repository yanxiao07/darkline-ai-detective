import json

import pytest
from pydantic import ValidationError

from src.domain.evidence_basis import bind_evidence_basis, evidence_basis_issues
from src.models.evidence import EvidenceBasis
from src.models.case import Clue, Deduction, SiteType


def sources():
    return [Clue(id='a', title='回单', description='2026-10-21 09:00，回单记载账户转账。', site_type=SiteType.BANK),
            Clue(id='b', title='门禁', description='2026-10-21 09:10，系统登记刷卡进入。', site_type=SiteType.BANK),
            Clue(id='c', title='日记', description='作者私有背景不应偷偷成为当前输入。', site_type=SiteType.BANK)]


def raw_basis():
    return {'facts': [{'clue_title': '回单', 'excerpt': '09:00，回单记载账户转账。'},
                      {'clue_title': '门禁', 'excerpt': '09:10，系统登记刷卡进入。'}],
            'reasoning': '两份记录分别显示转账和刷卡，提示需要核验账户与人员的对应关系。',
            'limitations': '记录先后不直接证明因果，也不独立证明操作人身份。'}


def rule():
    return Deduction(id='chain', requires=['a', 'b'], result_clue_id='result')


def test_author_titles_bind_to_stable_ids_and_survive_json_roundtrip():
    clues = sources()
    basis = bind_evidence_basis(raw_basis(), {clue.title: clue for clue in clues})
    assert [fact.clue_id for fact in basis.facts] == ['a', 'b']
    chain = rule().model_copy(update={'evidence_basis': basis})
    assert evidence_basis_issues(clues, [chain], required=True) == []
    restored = Deduction.model_validate_json(chain.model_dump_json())
    assert restored.evidence_basis == basis


@pytest.mark.parametrize('bad', ['empty', 'unknown_title', 'wrong_excerpt', 'duplicate', 'outside_inputs', 'missing_input'])
def test_invalid_grounds_cannot_be_smuggled_from_analysis_or_an_unused_source(bad):
    clues = sources()
    raw = raw_basis()
    if bad == 'empty': raw['reasoning'] = ' '
    if bad == 'unknown_title': raw['facts'][0]['clue_title'] = '作者掌握的秘密'
    if bad == 'wrong_excerpt':
        clues[0].analysis = '陈某亲自操作了账户并实施了杀害。'
        raw['facts'][0]['excerpt'] = clues[0].analysis
    if bad == 'duplicate': raw['facts'][1] = dict(raw['facts'][0])
    if bad == 'outside_inputs': raw['facts'][1] = {'clue_title': '日记', 'excerpt': clues[2].description}
    if bad == 'missing_input': raw['facts'].pop()
    try:
        basis = bind_evidence_basis(raw, {clue.title: clue for clue in clues})
    except (ValueError, ValidationError):
        return
    assert evidence_basis_issues(clues, [rule().model_copy(update={'evidence_basis': basis})], required=True)


def test_old_rules_are_compatible_but_new_rules_cannot_omit_their_basis():
    assert evidence_basis_issues(sources(), [rule()], required=False) == []
    assert 'requires evidence_basis' in evidence_basis_issues(sources(), [rule()], required=True)[0]


def test_short_or_unknown_fields_are_rejected_instead_of_silently_ignored():
    raw = {'facts': [{'clue_id': 'a', 'excerpt': 'x'}, {'clue_id': 'b', 'excerpt': 'y'}],
           'reasoning': '看起来可疑', 'limitations': '无', 'approved': True}
    with pytest.raises(ValidationError): EvidenceBasis.model_validate(raw)


def test_a_valid_basis_is_provenance_not_an_automatic_truth_certificate():
    basis = bind_evidence_basis(raw_basis(), {clue.title: clue for clue in sources()})
    assert 'approved' not in json.loads(basis.model_dump_json())


def test_even_unlocked_player_rules_do_not_expose_private_author_basis():
    from src.domain.player_visibility import player_case
    from src.models.investigation import InvestigationProgress
    from tests.test_case_validator import make_case
    case = make_case()
    case.clues = [*sources(), Clue(id='result', title='待核验事项', description='两条记录仍需进一步核验。', site_type=SiteType.BANK, tier=2)]
    basis = bind_evidence_basis(raw_basis(), {clue.title: clue for clue in case.clues})
    case.deductions = [rule().model_copy(update={'evidence_basis': basis})]
    projected = player_case(case, InvestigationProgress(case_id=case.id, discovered_clue_ids=['a', 'b', 'result']))
    assert projected['deductions']
    assert 'evidence_basis' not in json.dumps(projected)


def test_final_generated_gate_requires_basis_while_legacy_reading_remains_compatible():
    from src.domain.case_validator import validate_case, CaseValidationError
    from tests.test_deduction_validation import make_generated_case
    case = make_generated_case()
    for chain in [*case.deductions, *case.questionings]: chain.evidence_basis = None
    assert validate_case(case) == []
    with pytest.raises(CaseValidationError, match='requires evidence_basis'):
        validate_case(case, generated=True)


def test_invalid_provided_basis_is_rejected_even_for_a_legacy_archive():
    from src.domain.case_validator import validate_case, CaseValidationError
    from tests.test_deduction_validation import make_generated_case
    case = make_generated_case()
    case.clues[0].description = '这份记录的正文已经修改，原摘录失效。'
    with pytest.raises(CaseValidationError, match='excerpt is not in input'):
        validate_case(case)


def test_private_basis_notes_are_not_mistaken_for_a_public_testimony_leak():
    from src.domain.generated_investigation import generated_questioning_issues
    from tests.test_deduction_validation import make_generated_case
    case = make_generated_case()
    by_id = {clue.id: clue for clue in case.clues}
    response = case.questionings[0].response
    case.deductions[0].evidence_basis = EvidenceBasis(
        facts=[{'clue_id': key, 'excerpt': by_id[key].description} for key in case.deductions[0].requires],
        reasoning=response, limitations='这是私有作者审核笔记，不是玩家能看到的说法。')
    assert generated_questioning_issues(case) == []
    case.deductions[0].insight = response
    assert any('leaks' in issue for issue in generated_questioning_issues(case))


def test_new_generated_quotes_must_also_exist_in_the_actual_readable_source():
    from src.domain.case_validator import validate_case, CaseValidationError
    from tests.test_deduction_validation import make_generated_case
    case = make_generated_case()
    case.sites[0].content_blocks[0].raw_content = '这份网页没有提供任何所引用的记录原文。'
    with pytest.raises(CaseValidationError, match='readable source'):
        validate_case(case, generated=True)


def test_multiple_literal_quotes_from_one_input_compile_to_one_source_span():
    first, second, _ = sources()
    first.description = '原始记录的第一段正文。之间还有另一行。原始记录的第二段正文。'
    raw = raw_basis()
    raw['facts'][0]['excerpt'] = '原始记录的第一段正文。'
    raw['facts'].append({'clue_title': first.title, 'excerpt': '原始记录的第二段正文。'})
    basis = bind_evidence_basis(raw, {first.title: first, second.title: second})
    assert len(basis.facts) == 2
    assert basis.facts[0].excerpt == first.description
