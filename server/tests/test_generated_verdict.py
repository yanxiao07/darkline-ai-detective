"""Explicit author closure rules must bind exact titles before expensive downstream calls."""
from copy import deepcopy

import pytest

from src.domain.case_validator import CaseValidationError
from src.domain.verdict_rules import bind_verdict_claims, verdict_claim_issues
from src.models.case import Clue, Deduction, Questioning


def records():
    clues = [Clue(id=key, title=title, description='A readable source record.', site_type='email', tier=tier)
             for key, title, tier in [('a', '原始A', 1), ('b', '原始B', 1), ('c', '原始C', 1),
                                      ('d', '联想D', 2), ('q', '证词Q', 2)]]
    deductions = [Deduction(id='d1', requires=['a', 'b'], result_clue_id='d')]
    questions = [Questioning(id='q1', title='核对经历', speaker='林岚', site_type='email',
        statement='原说法', response='仅说明亲历的交接情况，不代替其他人作证。', requires=['d', 'c'], result_clue_id='q')]
    return clues, deductions, questions


def declarations():
    return [
        {'category': 'result', 'evidence_sets': [['证词Q'], ['联想D', '原始C']]},
        {'category': 'identity', 'evidence_sets': [['原始A', '原始B']]},
        {'category': 'opportunity', 'evidence_sets': [['联想D']]},
    ]


def test_exact_title_binding_includes_deduction_and_terminal_testimony_without_mutation():
    clues, deductions, questions = records()
    raw = declarations()
    before = deepcopy((clues, deductions, questions, raw))
    claims = bind_verdict_claims(raw, clues, deductions, questions)
    by_id = {c.id: c for c in claims}
    assert set(by_id) == {'identity', 'opportunity', 'result'}
    assert by_id['result'].evidence_sets == [['q'], ['d', 'c']]
    assert by_id['identity'].evidence_sets == [['a', 'b']]
    assert by_id['opportunity'].evidence_sets == [['d']]
    assert all(c.title and c.title not in {'原始A', '原始B', '联想D', '证词Q'} for c in claims)
    assert (clues, deductions, questions, raw) == before


@pytest.mark.parametrize('defect', ['missing', 'object', 'short', 'extra', 'duplicate_category', 'bad_category',
    'empty_sets', 'too_many_sets', 'empty_set', 'four_inputs', 'duplicate_input', 'unknown_title',
    'runtime_id', 'duplicate_set', 'scalar_set', 'non_string'])
def test_bad_author_claims_are_rejected_without_mutating_any_record(defect):
    clues, deductions, questions = records()
    raw = declarations()
    if defect == 'missing': raw = None
    if defect == 'object': raw = {'category': 'identity'}
    if defect == 'short': raw.pop()
    if defect == 'extra': raw[0]['title'] = 'PRIVATE_ANSWER_IN_TITLE'
    if defect == 'duplicate_category': raw[0]['category'] = 'identity'
    if defect == 'bad_category': raw[0]['category'] = 'motive'
    if defect == 'empty_sets': raw[0]['evidence_sets'] = []
    if defect == 'too_many_sets': raw[0]['evidence_sets'] *= 4
    if defect == 'empty_set': raw[0]['evidence_sets'] = [[]]
    if defect == 'four_inputs': raw[0]['evidence_sets'] = [['原始A', '原始B', '原始C', '联想D']]
    if defect == 'duplicate_input': raw[0]['evidence_sets'] = [['原始A', '原始A']]
    if defect == 'unknown_title': raw[0]['evidence_sets'] = [['不存在']]
    if defect == 'runtime_id': raw[0]['evidence_sets'] = [['q']]
    if defect == 'duplicate_set': raw[0]['evidence_sets'] = [['原始A', '原始B'], ['原始B', '原始A']]
    if defect == 'scalar_set': raw[0]['evidence_sets'] = ['原始A']
    if defect == 'non_string': raw[0]['evidence_sets'] = [[True]]
    before = deepcopy((clues, deductions, questions, raw))
    with pytest.raises(CaseValidationError, match='verdict'):
        bind_verdict_claims(raw, clues, deductions, questions)
    assert (clues, deductions, questions, raw) == before


@pytest.mark.parametrize('defect', ['red_herring', 'unreachable', 'duplicate_title'])
def test_existing_but_ineligible_sources_cannot_become_local_verdict_evidence(defect):
    clues, deductions, questions = records()
    if defect == 'red_herring': clues[0].is_red_herring = True
    if defect == 'unreachable': deductions[0].requires = ['q', 'b']
    if defect == 'duplicate_title': clues[1].title = clues[0].title
    with pytest.raises(CaseValidationError, match='verdict'):
        bind_verdict_claims(declarations(), clues, deductions, questions)


def test_old_model_case_can_have_no_claims_while_generated_contract_cannot():
    clues, _, _ = records()
    assert verdict_claim_issues([], clues, set(), required=False) == []
    assert verdict_claim_issues([], clues, set(), required=True)
