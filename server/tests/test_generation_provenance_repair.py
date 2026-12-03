import asyncio
import json

import pytest

from src.domain.case_validator import CaseValidationError, validate_case
from src.models.case import Difficulty
from tests.test_generation_recipe_gate import offline_generator, with_raw_bases
from tests.test_deduction_validation import make_generated_case
from src.domain.player_visibility import player_timeline


def generator_with_wrong_event_time(*, always_wrong=False):
    generator, calls, prompts = offline_generator()
    original = generator._agenerate
    async def generate(system, user, **kwargs):
        raw = await original(system, user, **kwargs)
        stage = kwargs.get('stage')
        if stage == 'clues' or always_wrong and stage == 'clues:provenance-repair':
            payload = json.loads(raw)
            quote = payload['clues'][0]['description'].split('2026-10-19')[0].strip()
            payload['timeline_sources'][0]['source_excerpt'] = quote
            return json.dumps(payload)
        return raw
    generator._agenerate = generate
    return generator, calls, prompts


def test_bad_discovery_time_mapping_gets_one_guided_repair_before_website_generation():
    generator, calls, prompts = generator_with_wrong_event_time()
    case = asyncio.run(generator.generate_case(Difficulty.EASY))
    assert validate_case(case, generated=True) == []
    assert calls.count('clues:provenance-repair') == 1
    assert calls.index('clues:provenance-repair') < next(i for i, stage in enumerate(calls) if stage.startswith('site:'))
    assert 'timestamp' in prompts['clues:provenance-repair']
    assert case.clues[0].description == make_generated_case().clues[0].description


def test_failed_provenance_repair_is_bounded_and_cannot_publish_or_call_websites():
    generator, calls, _ = generator_with_wrong_event_time(always_wrong=True)
    with pytest.raises(CaseValidationError, match='timestamp'):
        asyncio.run(generator.generate_case(Difficulty.EASY))
    assert calls.count('clues:provenance-repair') == 1
    assert not any(stage.startswith('site:') for stage in calls)


def test_valid_proposals_are_kept_without_asking_model_to_filter_them_again():
    generator, calls, _ = offline_generator()
    original = generator._agenerate
    async def generate(system, user, **kwargs):
        raw = await original(system, user, **kwargs)
        if kwargs.get('stage') == 'clues':
            payload = json.loads(raw)
            payload['timeline_sources'].append({'event_key': 'missing-event', 'source_title': 'bad', 'source_excerpt': 'bad'})
            return json.dumps(payload)
        if kwargs.get('stage') == 'clues:provenance-repair':
            raise AssertionError('Valid references must be preserved deterministically')
        return raw
    generator._agenerate = generate
    assert validate_case(asyncio.run(generator.generate_case(Difficulty.EASY)), generated=True) == []
    assert 'clues:provenance-repair' not in calls


def test_malformed_reference_repair_never_calls_websites():
    generator, calls, _ = generator_with_wrong_event_time()
    original = generator._agenerate
    async def generate(system, user, **kwargs):
        if kwargs.get('stage') == 'clues:provenance-repair':
            return '{"timeline_sources":null}'
        return await original(system, user, **kwargs)
    generator._agenerate = generate
    with pytest.raises(CaseValidationError):
        asyncio.run(generator.generate_case(Difficulty.EASY))
    assert not any(stage.startswith('site:') for stage in calls)


def test_timeline_14_wrong_timestamp_does_not_destroy_other_verified_sources():
    generator, calls, _ = offline_generator()
    original = generator._agenerate
    async def generate(system, user, **kwargs):
        raw = await original(system, user, **kwargs)
        if kwargs.get('stage') == 'timeline':
            events = json.loads(raw)
            events.extend({'timestamp': '2026-10-20 11:00', 'description': 'PRIVATE_DISCOVERY_EVENT',
                           'confirmed': True, 'fact': {'occurrence': f'discovery-{index}', 'kind': 'actual'}}
                          for index in range(14))
            return json.dumps(events)
        if kwargs.get('stage') == 'clues':
            payload = json.loads(raw)
            payload['timeline_sources'].append({**payload['timeline_sources'][0], 'event_key': 'event_015'})
            return json.dumps(payload)
        if kwargs.get('stage') == 'clues:provenance-repair':
            raise AssertionError('A valid source already exists')
        return raw
    generator._agenerate = generate
    case = asyncio.run(generator.generate_case(Difficulty.EASY))
    assert validate_case(case, generated=True) == []
    assert case.timeline[0].source_clue_id
    assert case.timeline[14].timestamp == '2026-10-20 11:00'
    assert case.timeline[14].source_clue_id is None
    assert 'PRIVATE_DISCOVERY_EVENT' not in json.dumps(player_timeline(case, {c.id for c in case.clues}))
    assert 'clues:provenance-repair' not in calls


@pytest.mark.parametrize('always_missing', [False, True])
def test_missing_timestamp_in_source_records_reauthors_clues_before_reference_only_repair(always_missing):
    generator, calls, prompts = offline_generator()
    original = generator._agenerate
    async def generate(system, user, **kwargs):
        raw = await original(system, user, **kwargs)
        stage = kwargs.get('stage')
        if stage == 'clues' or always_missing and stage in {'clues:sources', 'clues:sources:retry'}:
            data = json.loads(raw)
            for clue in data['clues']:
                clue['description'] = clue['description'].replace('2026-10-19 18:20', '10月19日傍晚')
            if stage == 'clues':
                data['timeline_sources'][0]['source_excerpt'] = '10月19日傍晚，扫描器记录了一次寄件。'
                data = with_raw_bases(data)
            return json.dumps(data)
        return raw
    generator._agenerate = generate
    if always_missing:
        with pytest.raises(CaseValidationError, match='时间'):
            asyncio.run(generator.generate_case(Difficulty.EASY))
        assert not any(stage.startswith('site:') for stage in calls)
    else:
        case = asyncio.run(generator.generate_case(Difficulty.EASY))
        assert validate_case(case, generated=True) == []
        assert case.timeline[0].timestamp in case.timeline[0].source_excerpt
    assert calls.count('clues:sources') == 1
    assert calls.count('clues:retry') == int(not always_missing)
    assert 'clues:provenance-repair' not in calls
    assert all(calls.count(stage) == 1 for stage in ['skeleton', 'characters', 'timeline'])
    assert '精确时间引用候选' in prompts['clues:sources']


@pytest.mark.parametrize('always_missing', [False, True])
def test_time_in_a_deduction_cannot_replace_missing_original_record_time(always_missing):
    generator, calls, _ = offline_generator()
    original = generator._agenerate

    async def generate(system, user, **kwargs):
        raw = await original(system, user, **kwargs)
        stage = kwargs.get('stage')
        if stage == 'clues' or always_missing and stage in {'clues:sources', 'clues:sources:retry'}:
            data = json.loads(raw)
            for clue in data['clues']:
                clue['description'] = clue['description'].replace('2026-10-19 18:20', '当日傍晚')
            if stage == 'clues':
                result = data['deductions'][0]['result']
                result['description'] += '2026-10-19 18:20，推理作者声称发生了寄件。'
                data['timeline_sources'][0]['source_title'] = result['title']
                data['timeline_sources'][0]['source_excerpt'] = result['description']
                data = with_raw_bases(data)
            return json.dumps(data)
        return raw

    generator._agenerate = generate
    if always_missing:
        with pytest.raises(CaseValidationError, match='时间'):
            asyncio.run(generator.generate_case(Difficulty.EASY))
        assert not any(stage.startswith('site:') for stage in calls)
    else:
        case = asyncio.run(generator.generate_case(Difficulty.EASY))
        source = next(clue for clue in case.clues if clue.id == case.timeline[0].source_clue_id)
        assert source.tier == 1
    assert calls.count('clues:sources') == 1
    assert calls.count('clues:retry') == int(not always_missing)
    assert 'clues:provenance-repair' not in calls


def test_reference_repair_keeps_valid_mapping_when_an_optional_mapping_is_invalid():
    generator, calls, _ = generator_with_wrong_event_time()
    original = generator._agenerate

    async def generate(system, user, **kwargs):
        raw = await original(system, user, **kwargs)
        if kwargs.get('stage') == 'clues:provenance-repair':
            data = json.loads(raw)
            valid = data['timeline_sources'][0]
            data['timeline_sources'].extend([
                {**valid, 'source_excerpt': '并不存在的原文'},
                {**valid, 'event_key': 'event_999'},
                None,
            ])
            return json.dumps(data)
        return raw

    generator._agenerate = generate
    case = asyncio.run(generator.generate_case(Difficulty.EASY))
    assert validate_case(case, generated=True) == []
    assert case.timeline[0].source_clue_id == case.clues[0].id
    assert calls.count('clues:provenance-repair') == 1
