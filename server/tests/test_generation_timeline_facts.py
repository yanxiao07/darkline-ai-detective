import asyncio
import json

import pytest

from src.domain.case_validator import CaseValidationError, validate_case
from src.domain.player_visibility import player_timeline
from src.models.case import Difficulty
from tests.test_generation_recipe_gate import offline_generator, with_raw_bases


def timeline_event(occurrence, kind, timestamp, description):
    return {
        'timestamp': timestamp, 'description': description,
        'confirmed': kind in {'actual', 'device_display'},
        'fact': {'occurrence': occurrence, 'kind': kind},
    }


def test_conflicting_actual_times_stop_generation_before_clues():
    generator, calls, _ = offline_generator()
    original = generator._agenerate

    async def generate(system, user, **kwargs):
        if kwargs['stage'].startswith('timeline'):
            calls.append(kwargs['stage'])
            return json.dumps([
                timeline_event('parcel-handoff', 'actual', '2026-10-19 18:20', '扫描器记录了一次寄件'),
                timeline_event('parcel-handoff', 'actual', '2026-10-19 18:10', '扫描器记录了一次寄件'),
            ])
        return await original(system, user, **kwargs)

    generator._agenerate = generate
    with pytest.raises(CaseValidationError, match='parcel-handoff.*conflicting actual times'):
        asyncio.run(generator.generate_case(Difficulty.EASY))
    assert calls.count('timeline:retry') == 1
    assert 'clues' not in calls


def test_same_time_does_not_make_an_unrelated_record_a_source():
    generator, calls, _ = offline_generator()
    original = generator._agenerate

    async def generate(system, user, **kwargs):
        if kwargs['stage'] == 'timeline':
            return json.dumps([
                timeline_event('door-opened', 'actual', '2026-10-19 18:20', '林梅亲自打开档案室的门'),
            ])
        return await original(system, user, **kwargs)

    generator._agenerate = generate
    with pytest.raises(CaseValidationError, match='source record.*event statement'):
        asyncio.run(generator.generate_case(Difficulty.EASY))
    assert 'clues:retry' in calls
    assert 'clues:provenance-repair' not in calls
    assert not any(stage.startswith('site:') for stage in calls)


def test_device_time_and_a_witness_claim_can_differ_from_actual_time():
    generator, calls, _ = offline_generator()
    original = generator._agenerate
    device_record = '2026-10-19 18:10，快递终端显示交接时间。'

    async def generate(system, user, **kwargs):
        stage = kwargs['stage']
        if stage == 'timeline':
            return json.dumps([
                timeline_event('parcel-handoff', 'actual', '2026-10-19 18:20', '扫描器记录了一次寄件'),
                timeline_event('parcel-handoff', 'device_display', '2026-10-19 18:10', '快递终端显示交接时间'),
                timeline_event('parcel-handoff', 'testimony', '2026-10-19 17:45', '林梅称自己更早离开'),
            ])
        response = await original(system, user, **kwargs)
        if stage == 'clues':
            payload = json.loads(response)
            payload['clues'][1]['description'] += device_record
            payload['timeline_sources'].append({
                'event_key': 'event_002', 'source_title': payload['clues'][1]['title'],
                'source_excerpt': device_record,
            })
            return json.dumps(with_raw_bases(payload))
        return response

    generator._agenerate = generate
    case = asyncio.run(generator.generate_case(Difficulty.EASY))
    assert validate_case(case, generated=True) == []
    assert 'timeline:retry' not in calls
    assert case.timeline[0].fact.occurrence == case.timeline[1].fact.occurrence == 'parcel-handoff'
    public = player_timeline(case, {clue.id for clue in case.clues})
    assert [event['time_kind'] for event in public] == ['actual', 'device_display']
    assert public[1]['description'] == device_record
    assert 'parcel-handoff' not in json.dumps(public)
    assert 'fact' not in {field for event in player_timeline(case, set(), solved=True) for field in event}
