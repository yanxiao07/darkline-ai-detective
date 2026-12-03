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


@pytest.mark.parametrize('confirm_public_status', [True, False])
def test_missing_public_victim_status_repairs_only_publicly_confirmed_facts(confirm_public_status):
    generator, calls, _ = offline_generator()
    original = generator._agenerate

    async def generate(system, user, **kwargs):
        stage = kwargs['stage']
        if stage == 'characters:briefing-repair':
            calls.append(stage)
            assert '庄惠敏倒在二楼办公室内' in user
            return json.dumps({'confirm_public_status': confirm_public_status})
        raw = await original(system, user, **kwargs)
        if stage == 'skeleton':
            data = json.loads(raw)
            data.update(victim='庄惠敏', briefing='清洁工发现庄惠敏倒在二楼办公室内，后脑遭重击。')
            return json.dumps(data, ensure_ascii=False)
        if stage in {'characters', 'characters:retry'}:
            people = json.loads(raw)
            people.append({**people[0], 'id': 'victim-extra', 'name': '庄惠敏', 'role_in_case': 'victim',
                           'dialogue_status': 'deceased', 'dialogue_status_source': '庄惠敏倒在二楼办公室内'})
            return json.dumps(people, ensure_ascii=False)
        return raw

    generator._agenerate = generate
    if not confirm_public_status:
        with pytest.raises(CaseValidationError, match='source does not establish dialogue_status'):
            asyncio.run(generator.generate_case(Difficulty.EASY))
        assert calls == ['skeleton', 'characters', 'characters:briefing-repair', 'characters:retry']
        return

    case = asyncio.run(generator.generate_case(Difficulty.EASY))
    assert calls[:4] == ['skeleton', 'characters', 'characters:briefing-repair', 'timeline']
    assert '庄惠敏已确认死亡' in case.briefing
    victim = next(person for person in case.characters if person.name == '庄惠敏')
    assert victim.dialogue_status_source == '庄惠敏已确认死亡'


@pytest.mark.parametrize('literal_source', [True, False])
def test_accident_briefing_binds_death_across_comma_without_model_repair(literal_source):
    generator, calls, _ = offline_generator()
    original = generator._agenerate
    fact = '现场安全员董立诚被发现坠落在B3栋外脚手架下方，送医后不治'

    async def generate(system, user, **kwargs):
        raw = await original(system, user, **kwargs)
        if kwargs['stage'] == 'skeleton':
            data = json.loads(raw)
            data.update(victim='董立诚，48岁，现场安全员', briefing=f'{fact}。警方要求复核。')
            return json.dumps(data, ensure_ascii=False)
        if kwargs['stage'].startswith('characters'):
            people = json.loads(raw)
            people.append({**people[0], 'name': '董立诚', 'role_in_case': 'victim',
                           'dialogue_status': 'deceased',
                           'dialogue_status_source': fact if literal_source else '董立诚送医后不治'})
            return json.dumps(people, ensure_ascii=False)
        return raw

    generator._agenerate = generate
    case = asyncio.run(generator.generate_case(Difficulty.EASY))
    assert calls[:3] == ['skeleton', 'characters', 'timeline']
    assert case.briefing == f'{fact}。警方要求复核。'
    victim = next(person for person in case.characters if person.name == '董立诚')
    assert victim.dialogue_status_source == fact


def test_truncated_character_json_retries_with_more_room():
    generator, calls, _ = offline_generator()
    original = generator._agenerate
    budgets = []

    async def generate(system, user, **kwargs):
        raw = await original(system, user, **kwargs)
        if kwargs['stage'] in {'characters', 'characters:retry'}:
            budgets.append(kwargs['max_tokens'])
        return raw[:-1] if kwargs['stage'] == 'characters' else raw

    generator._agenerate = generate
    case = asyncio.run(generator.generate_case(Difficulty.EASY))
    assert case.characters
    assert calls[:4] == ['skeleton', 'characters', 'characters:retry', 'timeline']
    assert budgets[1] == budgets[0] + 2048


def test_institutional_victim_is_preserved_with_a_named_contact():
    generator, calls, _ = offline_generator()
    original = generator._agenerate

    async def generate(system, user, **kwargs):
        raw = await original(system, user, **kwargs)
        if kwargs['stage'] == 'skeleton':
            data = json.loads(raw)
            data['victim'] = '白沙湾海洋保育中心'
            return json.dumps(data)
        if kwargs['stage'] == 'characters':
            assert '受害方为机构' in user
            people = json.loads(raw)
            people.append({**people[0], 'name': '戴明华', 'role_in_case': 'victim'})
            return json.dumps(people)
        return raw

    generator._agenerate = generate
    case = asyncio.run(generator.generate_case(Difficulty.EASY))
    assert case.victim == '白沙湾海洋保育中心'
    assert calls[:3] == ['skeleton', 'characters', 'timeline']
    assert any(person.name == '戴明华' for person in case.characters)
