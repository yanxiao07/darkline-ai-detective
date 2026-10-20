import asyncio
import json

import pytest

from src.domain.case_validator import CaseValidationError
from src.domain.case_identity import historical_name_issues, unused_character_names
from src.models.case import Difficulty
from src.services.case_memory_service import CaseMemoryService
from tests.test_case_validator import make_case
from tests.test_generation_recipe_gate import offline_generator


def test_reserved_names_include_all_cases_and_tutorial_and_refresh_after_edit(tmp_path):
    memory = CaseMemoryService(tmp_path)
    memory.cases_dir.mkdir()
    for index in range(12):
        case = make_case()
        case.id = f'previous-{index}'
        case.characters[0].name = f'历史人物{index}'
        case.is_tutorial = index == 11
        memory._case_path(case.id).write_text(case.model_dump_json(), encoding='utf-8')
    memory.rebuild()
    assert set(memory.reserved_character_names()) == {f'历史人物{index}' for index in range(12)}
    case = make_case()
    case.id = 'previous-0'
    case.characters[0].name = '最新改名'
    memory._case_path(case.id).write_text(case.model_dump_json(), encoding='utf-8')
    assert '最新改名' in memory.reserved_character_names()
    assert '历史人物0' not in memory.reserved_character_names()
    assert next(record for record in memory.all_records() if record.case_id == case.id).character_names == ['最新改名']


@pytest.mark.parametrize('stage', ['skeleton', 'characters', 'timeline', 'clues', 'site:email'])
def test_old_character_cannot_reappear_in_main_story_or_reporter_metadata(stage):
    generator, calls, prompts = offline_generator()
    original = generator._agenerate
    async def previous():
        return {'avoidance_context': '', 'titles': [], 'forbidden_names': ['苏婉清']}
    async def generate(system, user, **kwargs):
        current = kwargs.get('stage', '')
        # Keep each stage's existing data contract on local retries.
        original_stage = current.replace(':retry', '')
        raw = await original(system, user, **{**kwargs, 'stage': original_stage})
        if current != stage:
            return raw
        data = json.loads(raw)
        if stage == 'skeleton':
            data['briefing'] = '苏婉清接受了本案记者采访。'
        elif stage == 'characters':
            data[0]['background'] = '曾经向苏婉清求助。'
        elif stage == 'timeline':
            data[0]['description'] += '苏婉清在场。'
        elif stage == 'clues':
            data['clues'][0]['description'] += '苏婉清在场。'
        else:
            data[0]['metadata'] = {'reporter': '苏婉清'}
        return json.dumps(data, ensure_ascii=False)
    generator._load_previous_cases = previous
    generator._agenerate = generate
    case = asyncio.run(generator.generate_case(Difficulty.EASY))
    assert '苏婉清' not in case.model_dump_json()
    assert sum(call == stage for call in calls) == 2
    assert '苏婉清' in prompts[stage]


def test_repeated_old_name_exhausts_local_retry_before_any_website_is_requested():
    generator, calls, _ = offline_generator()
    original = generator._agenerate
    async def previous():
        return {'avoidance_context': '', 'titles': [], 'forbidden_names': ['Lin Mei']}
    generator._load_previous_cases = previous
    async def generate(system, user, **kwargs):
        return await original(system, user, **{**kwargs, 'stage': kwargs['stage'].replace(':retry', '')})
    generator._agenerate = generate
    with pytest.raises(CaseValidationError, match='historical'):
        asyncio.run(generator.generate_case(Difficulty.EASY))
    assert calls == ['skeleton', 'skeleton']


def test_near_identical_three_character_name_is_not_used_as_a_new_identity():
    generator, calls, _ = offline_generator()
    original = generator._agenerate
    async def previous():
        return {'avoidance_context': '', 'titles': [], 'forbidden_names': ['苏婉清']}
    async def generate(system, user, **kwargs):
        raw = await original(system, user, **kwargs)
        if kwargs['stage'] == 'characters':
            data = json.loads(raw)
            data.append({**data[0], 'name': '苏婉晴', 'id': 'different-person'})
            return json.dumps(data)
        return raw
    generator._load_previous_cases = previous
    generator._agenerate = generate
    case = asyncio.run(generator.generate_case(Difficulty.EASY))
    assert 'characters:retry' in calls
    assert '苏婉晴' not in case.model_dump_json()


def test_unused_name_pool_is_distinct_from_history_and_from_its_own_near_duplicates():
    reserved = ['苏婉清', '赵启明', '陈默', '小李']
    names = unused_character_names(reserved)
    assert len(names) == len(set(names)) == 24
    for index, name in enumerate(names):
        assert historical_name_issues({'name': name}, reserved + names[:index]) == []


def test_fresh_nonrepeating_name_outside_suggestions_is_allowed():
    generator, calls, _ = offline_generator()
    async def previous():
        return {'avoidance_context': '', 'titles': [], 'forbidden_names': ['苏婉清'],
                'name_candidates': ['胡志恒']}
    generator._load_previous_cases = previous
    case = asyncio.run(generator.generate_case(Difficulty.EASY))
    assert case.characters[0].name == case.solution.perpetrator == 'Lin Mei'
    assert calls.count('skeleton') == calls.count('characters') == 1


def test_character_stage_cannot_lose_the_skeleton_identity_before_timeline_generation():
    generator, calls, _ = offline_generator()
    original = generator._agenerate
    async def generate(system, user, **kwargs):
        raw = await original(system, user, **kwargs)
        if kwargs['stage'].startswith('characters'):
            people = json.loads(raw)
            people[0]['name'] = 'Another Person'
            return json.dumps(people)
        return raw
    generator._agenerate = generate
    with pytest.raises(CaseValidationError, match='skeleton'):
        asyncio.run(generator.generate_case(Difficulty.EASY))
    assert calls == ['skeleton', 'characters', 'characters:retry']
