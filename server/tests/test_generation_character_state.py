import asyncio
import json

import pytest

from src.domain.case_validator import CaseValidationError
from src.models.case import CrimeType, Difficulty
from tests.test_generation_recipe_gate import offline_generator


def test_contradictory_character_state_is_retried_locally_before_timeline():
    generator, calls, _ = offline_generator()
    original = generator._agenerate
    async def generate(system, user, **kwargs):
        raw = await original(system, user, **kwargs)
        if kwargs.get('stage') == 'characters':
            people = json.loads(raw)
            people[0].update(dialogue_status='deceased', dialogue_status_source='不存在的死亡记录')
            return json.dumps(people)
        return raw
    generator._agenerate = generate
    case = asyncio.run(generator.generate_case(Difficulty.EASY))
    assert calls.count('skeleton') == calls.count('timeline') == 1
    assert calls.count('characters') == calls.count('characters:retry') == 1
    assert case.characters[0].dialogue_status == 'available'


def test_unrepaired_state_conflict_stops_before_timeline_and_sites():
    generator, calls, _ = offline_generator()
    original = generator._agenerate
    async def generate(system, user, **kwargs):
        raw = await original(system, user, **kwargs)
        stage = kwargs.get('stage', '')
        if stage == 'skeleton':
            data = json.loads(raw)
            data['briefing'] = 'Lin Mei在展览开幕前夜离世。'
            return json.dumps(data)
        if stage.startswith('characters'):
            people = json.loads(raw)
            people[0]['dialogue_status'] = 'available'
            return json.dumps(people)
        return raw
    generator._agenerate = generate
    with pytest.raises(CaseValidationError, match='contradicts'):
        asyncio.run(generator.generate_case(Difficulty.EASY))
    assert calls == ['skeleton', 'characters', 'characters:retry']


def test_requested_type_conflict_stops_at_skeleton_instead_of_relabelling():
    generator, calls, _ = offline_generator()
    with pytest.raises(CaseValidationError, match='crime_type.*conflicts'):
        asyncio.run(generator.generate_case(Difficulty.EASY, CrimeType.MURDER))
    assert calls == ['skeleton']
