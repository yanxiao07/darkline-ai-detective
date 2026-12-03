import asyncio
import json

import pytest

from src.agent.case_generator import _parse_json_response
from src.domain.case_validator import CaseValidationError
from src.models.case import Difficulty
from tests.test_generation_recipe_gate import offline_generator


@pytest.mark.parametrize('prefix', ['以下是案件线索：\n', '说明[仅供阅读]：\n```json\n'])
def test_prefaced_object_preserves_every_top_level_section(prefix):
    payload = {'clues': [{'title': '原始记录', 'description': '引号内的 ] 和 } 不是容器边界'}],
               'deductions': [], 'questionings': [], 'timeline_sources': []}
    response = prefix + json.dumps(payload, ensure_ascii=False) + '\n```'
    assert _parse_json_response(response) == payload


def test_incomplete_outer_object_never_becomes_a_complete_nested_array():
    with pytest.raises(ValueError, match='incomplete'):
        _parse_json_response('{"clues": [{"title": "原始记录"}], "deductions": [')


@pytest.mark.parametrize('payload', ['"secret text"', 'true', '123', 'null'])
def test_scalar_json_is_rejected_without_printing_the_provider_content(payload):
    with pytest.raises(ValueError) as error:
        _parse_json_response(payload)
    assert 'secret text' not in str(error.value)


@pytest.mark.parametrize('payload', [
    {'clues': [], 'nested': {'quotes': 'escape \\" and brackets []{}'}},
    [{'timestamp': '2026-10-22 09:00', 'description': '合法的时间线数组'}],
])
def test_pure_or_fenced_json_still_preserves_object_and_array_roots(payload):
    encoded = json.dumps(payload, ensure_ascii=False)
    assert _parse_json_response(encoded) == payload
    assert _parse_json_response('```json\n' + encoded + '\n```') == payload


def test_prefaced_clue_object_completes_the_actual_pipeline_without_a_paid_rewrite():
    generator, calls, _ = offline_generator()
    original = generator._agenerate
    async def prefaced(system, user, **kwargs):
        response = await original(system, user, **kwargs)
        return '以下为完整草稿：\n' + response if kwargs.get('stage', '').startswith('clues') else response
    generator._agenerate = prefaced
    case = asyncio.run(generator.generate_case(Difficulty.EASY))
    assert case.deductions and case.questionings
    assert calls.count('clues') == 1
    assert 'clues:retry' not in calls


def test_truncated_clues_fail_boundedly_before_websites():
    generator, calls, _ = offline_generator()
    original = generator._agenerate
    async def truncated(system, user, **kwargs):
        response = await original(system, user, **kwargs)
        return response[:-1] if kwargs.get('stage', '').startswith('clues') else response
    generator._agenerate = truncated
    with pytest.raises(CaseValidationError, match='incomplete'):
        asyncio.run(generator.generate_case(Difficulty.EASY))
    assert all(calls.count(stage) == 1 for stage in ('clues', 'clues:sources', 'clues:sources:retry'))
    assert not any(stage.startswith('site:') for stage in calls)


def test_redundant_questioning_closer_does_not_require_a_model_rewrite():
    generator, calls, _ = offline_generator()
    original = generator._agenerate
    async def extra_closer(system, user, **kwargs):
        response = await original(system, user, **kwargs)
        if kwargs.get('stage', '').startswith('clues'):
            marker = '"timeline_sources":'
            start = response.index(marker)
            response = response[:start].rstrip().removesuffix(',') + '], ' + response[start:]
        return response
    generator._agenerate = extra_closer
    case = asyncio.run(generator.generate_case(Difficulty.EASY))
    assert case.questionings and case.deductions
    assert calls.count('clues') == 1 and 'clues:retry' not in calls
    assert generator.json_repairs[0]['removed_closers'] == 1


def test_participant_arrays_in_source_frames_do_not_force_a_clue_rewrite():
    generator, calls, _ = offline_generator()
    original = generator._agenerate
    async def array_participants(system, user, **kwargs):
        response = await original(system, user, **kwargs)
        if kwargs.get('stage', '').startswith('clues'):
            payload = json.loads(response)
            payload['clues'][0]['source_metadata'] = {'participants': ['Lin Mei', 'Pat Chen']}
            response = json.dumps(payload)
        return response
    generator._agenerate = array_participants
    case = asyncio.run(generator.generate_case(Difficulty.EASY))
    assert case.clues[0].source_metadata['participants'] == 'Lin Mei, Pat Chen'
    assert calls.count('clues') == 1 and 'clues:retry' not in calls


def test_invalid_evidence_excerpts_remain_rejected_with_author_field_paths():
    generator, calls, prompts = offline_generator()
    original = generator._agenerate
    async def invalid_excerpt(system, user, **kwargs):
        response = await original(system, user, **kwargs)
        if kwargs.get('stage', '').startswith('clues'):
            payload = json.loads(response)
            payload['deductions'][0]['evidence_basis']['facts'][0]['excerpt'] = '这个摘录不在输入原文中，不能假装它是证据。'
            response = json.dumps(payload)
        return response
    generator._agenerate = invalid_excerpt
    with pytest.raises(CaseValidationError, match=r'deductions\[0\]'):
        asyncio.run(generator.generate_case(Difficulty.EASY))
    assert 'deductions[0]' in prompts['clues:retry']
    assert not any(stage.startswith('site:') for stage in calls)


@pytest.mark.parametrize('text', [
    '{"wrapper":{"clues":[{"title":"nested"}],"deductions":[',
    '{"clues":[{"title":"incomplete"}',
    '{"clues":[{"title":"valid"}],"unrecognized":[',
])
def test_clue_recovery_requires_an_intact_first_root_member(text):
    from src.agent.json_response import read_completed_clue_array

    assert read_completed_clue_array(text) is None
