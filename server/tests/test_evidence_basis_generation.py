import asyncio
from copy import deepcopy
import json

import pytest

from src.agent.case_generator import CaseGenerator
from src.domain.case_validator import CaseValidationError
from src.models.case import Character, CharacterRole, Difficulty
from tests.test_evidence_basis import raw_basis, sources
from tests.test_generation_recipe_gate import offline_generator


def compile_raw(raw, clues, *, required=True):
    person = Character(id='person', name='林岚', age=30, occupation='管理员', role_in_case=CharacterRole.SUSPECT)
    return CaseGenerator.__new__(CaseGenerator)._build_investigation_rules(
        raw, [], clues, [person], ['bank'], require_evidence=required)


def recipe():
    return {'requires': ['回单', '门禁'], 'evidence_basis': raw_basis(),
            'result': {'title': '需核验操作人', 'description': '账户与刷卡记录的主体身份仍需进一步核验。', 'site_type': 'bank', 'tier': 2}}


def test_basis_is_bound_before_mutating_original_inputs():
    clues = sources()
    raw = recipe()
    raw['evidence_basis']['facts'][1]['clue_title'] = '日记'
    raw['evidence_basis']['facts'][1]['excerpt'] = clues[2].description
    original = deepcopy(clues)
    with pytest.raises(CaseValidationError, match='actual input'):
        compile_raw([raw], clues)
    assert clues == original


def test_new_compile_requires_basis_but_legacy_helper_remains_explicitly_compatible():
    raw = recipe()
    raw.pop('evidence_basis')
    with pytest.raises(CaseValidationError, match='requires evidence_basis'):
        compile_raw([raw], sources())
    assert compile_raw([raw], sources(), required=False)[0]


@pytest.mark.parametrize('repair', [False, True])
def test_missing_evidence_stops_before_expensive_sites_and_uses_only_existing_local_retry(repair):
    generator, calls, prompts = offline_generator()
    original = generator._agenerate
    async def respond(system, user, *, stage='', **kwargs):
        response = await original(system, user, stage=stage, **kwargs)
        if stage.startswith('clues') and not (repair and stage == 'clues:retry'):
            data = json.loads(response)
            data['deductions'][0].pop('evidence_basis', None)
            return json.dumps(data)
        return response
    generator._agenerate = respond
    if repair:
        case = asyncio.run(generator.generate_case(Difficulty.EASY))
        assert case.deductions[0].evidence_basis
        assert case.questionings[0].evidence_basis
        assert 'evidence_basis' in prompts['clues:retry']
    else:
        with pytest.raises(CaseValidationError, match='requires evidence_basis'):
            asyncio.run(generator.generate_case(Difficulty.EASY))
        assert not any(stage.startswith('site:') for stage in calls)
        assert 'validate' not in calls
    assert calls.count('skeleton') == calls.count('characters') == calls.count('timeline') == 1
    assert calls.count('clues') == calls.count('clues:retry') == 1


def test_cross_type_forward_basis_references_survive_a_private_checkpoint_roundtrip():
    from src.agent.generation_draft import GenerationDraft
    clues = sources()
    response = '我之前的说法遗漏了转账与门禁时间，需要重新核验操作人。'
    question = {'title': '核对记录', 'speaker': '林岚', 'site_type': 'bank', 'statement': '两条记录与我无关。',
                'requires': ['回单', '门禁'], 'response': response, 'evidence_basis': raw_basis(),
                'result': {'title': '更正说法', 'description': response, 'site_type': 'bank', 'tier': 2}}
    raw = recipe()
    raw['requires'] = ['更正说法', '日记']
    raw['evidence_basis']['facts'] = [{'clue_title': '更正说法', 'excerpt': response},
                                     {'clue_title': '日记', 'excerpt': clues[2].description}]
    person = Character(id='person', name='林岚', age=30, occupation='管理员', role_in_case=CharacterRole.SUSPECT)
    deductions, questions = CaseGenerator.__new__(CaseGenerator)._build_investigation_rules(
        [raw], [question], clues, [person], ['bank'], require_evidence=True)
    draft = GenerationDraft(difficulty=Difficulty.EASY, clues=clues, deductions=deductions, questionings=questions)
    restored = GenerationDraft.model_validate_json(draft.model_dump_json())
    assert restored.deductions[0].evidence_basis.facts[0].clue_id == questions[0].result_clue_id
    assert restored.questionings[0].evidence_basis == questions[0].evidence_basis
