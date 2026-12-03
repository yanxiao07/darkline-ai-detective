import asyncio
from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from src.agent.case_generator import CaseGenerator
from src.domain.case_validator import CaseValidationError, validate_case
from src.models.case import Difficulty
from tests.test_deduction_validation import make_generated_case


def with_raw_bases(payload):
    """Keep non-proof regression fixtures consistent after intentional source edits."""
    rules = [*payload['deductions'], *payload['questionings']]
    by_title = {row['title']: row for row in [*payload['clues'],
                *(rule['result'] for rule in rules if isinstance(rule.get('result'), dict))]}
    for raw in rules:
        requires = raw.get('requires')
        if isinstance(requires, list) and all(title in by_title for title in requires):
            raw['evidence_basis'] = {
                'facts': [{'clue_title': title, 'excerpt': by_title[title]['description']} for title in requires],
                'reasoning': '离线夹具只验证引用与编译；实际语义充分性仍需要独立审核。',
                'limitations': '这些引用不是模型真实生成的质量验收证据。',
            }
    return payload


def offline_generator(difficulty=Difficulty.EASY, *, broken='', retry=False, transform_clues=None):
    """Exercise the real generation pipeline; replace only external model/history I/O."""
    case = make_generated_case(difficulty)
    sites = ['email', 'bank', 'police_db', 'social', 'news'][:{Difficulty.EASY: 3, Difficulty.MEDIUM: 4, Difficulty.HARD: 5}[difficulty]]
    basic = [clue.model_dump() for clue in case.clues if clue.tier == 1]
    for index, clue in enumerate(basic):
        clue['site_type'] = sites[index % len(sites)]
    by_id = {clue.id: clue for clue in case.clues}
    recipes = [{'requires': [by_id[id].title for id in chain.requires], 'result': by_id[chain.result_clue_id].model_dump()}
               for chain in reversed(case.deductions)]
    questions = [{**question.model_dump(exclude={'id', 'requires', 'result_clue_id'}),
                  'requires': [by_id[id].title for id in question.requires],
                  'result': by_id[question.result_clue_id].model_dump()} for question in case.questionings]
    if broken == 'flat':
        next(raw for raw in recipes if raw['result']['tier'] == 3)['requires'] = [basic[0]['title'], basic[2]['title']]
    if broken == 'missing':
        recipes = []
        questions[0]['requires'] = [basic[0]['title'], basic[2]['title']]
    generator = CaseGenerator.__new__(CaseGenerator)
    calls = []
    prompts = {}

    async def no_history(*args, **kwargs):
        return []

    async def previous():
        return {'avoidance_context': '', 'titles': []}

    async def generate(system, user, *, max_tokens=None, stage=''):
        calls.append(stage)
        prompts[stage] = user
        if stage == 'skeleton':
            return json.dumps({'title': '离线编译夹具', 'briefing': '请核实寄件记录。', 'crime_type': case.crime_type.value, 'relevant_sites': sites,
                               'hidden_truth': {'perpetrator': 'Lin Mei', 'motive': 'Debt', 'method': 'Forgery'}})
        if stage.startswith('characters'):
            return json.dumps([person.model_dump() for person in case.characters])
        if stage == 'timeline':
            return json.dumps([event.model_dump(exclude={'source_clue_id', 'source_excerpt'}) for event in case.timeline])
        if stage.startswith('clues'):
            payload = {'clues': basic[:3] if retry and stage == 'clues' else basic, 'deductions': deepcopy(recipes),
                'questionings': deepcopy(questions), 'timeline_sources': [{'event_key': 'event_001',
                    'source_title': basic[0]['title'], 'source_excerpt': case.timeline[0].source_excerpt}],
                'verdict_claims': [
                    {'category': 'identity', 'evidence_sets': [[basic[0]['title'], basic[1]['title']], ['机会判断', basic[0]['title']]]},
                    {'category': 'opportunity', 'evidence_sets': [['机会判断'], [basic[0]['title'], basic[1]['title']]]},
                    {'category': 'result', 'evidence_sets': [[questions[0]['result']['title']], ['机会判断', basic[2]['title']]]},
                ]}
            if broken == 'initial-row' and stage == 'clues' or broken == 'retry-row' and stage == 'clues:retry':
                payload['deductions'].append({'requires': [basic[0]['title'], basic[1]['title']]})
            payload = with_raw_bases(payload)
            if transform_clues:
                payload = transform_clues(deepcopy(payload))
            if stage.startswith('clues:sources'):
                payload = {'clues': payload['clues']}
            elif '固定基础线索' in user:
                payload.pop('clues')
            return json.dumps(payload)
        if stage.startswith('site:'):
            return '[{"block_type":"noise","title":"日常记录","raw_content":"无关背景","linked_clue_ids":[]}]'
        if stage == 'validate':
            return json.dumps({'approved': True, 'issues': [], 'summary': '离线边界，仅测试审核流程'})
        return '离线夹具标题'

    generator._agenerate = generate
    generator._load_previous_cases = previous
    generator.world_echo_service = SimpleNamespace(recent_echoes=no_history)
    return generator, calls, prompts


def test_truncated_clue_reply_reuses_complete_original_records():
    generator, calls, prompts = offline_generator(Difficulty.EASY)
    original = generator._agenerate
    records = []

    async def generate(system, user, **kwargs):
        stage = kwargs['stage']
        response = await original(system, user, **kwargs)
        if stage == 'clues':
            payload = json.loads(response)
            records.extend(payload['clues'])
            generator.stage_usage.append({'stage': stage, 'finish_reason': 'length',
                'input_tokens': 10, 'output_tokens': 10, 'duration_ms': 1.0})
            return '{"clues":' + json.dumps(records, ensure_ascii=False) + ',"deductions":[{"requires":['
        if stage == 'clues:retry':
            assert '固定基础线索' in user and '不返回 clues' in system
            payload = json.loads(response)
            payload.pop('clues', None)
            return json.dumps(payload)
        return response

    generator._agenerate = generate
    case = asyncio.run(generator.generate_case(Difficulty.EASY))
    assert calls.count('clues') == calls.count('clues:retry') == 1
    assert records[0]['description'] in prompts['clues:retry']
    assert [clue.description for clue in case.clues if clue.tier == 1] == [row['description'] for row in records]
    assert validate_case(case, generated=True) == []


@pytest.mark.parametrize('difficulty', list(Difficulty))
def test_full_offline_generation_keeps_reverse_order_recipes_and_hides_results_from_sources(difficulty):
    generator, calls, _ = offline_generator(difficulty)
    case = asyncio.run(generator.generate_case(difficulty))
    assert validate_case(case, generated=True) == []
    assert len(case.deductions) == {Difficulty.EASY: 1, Difficulty.MEDIUM: 2, Difficulty.HARD: 3}[difficulty]
    inferred = {clue.id for clue in case.clues if clue.tier >= 2}
    assert all(not inferred.intersection(block.linked_clue_ids) for site in case.sites for block in site.content_blocks)
    assert 'title' in calls


@pytest.mark.parametrize(('broken', 'retry', 'error'), [
    ('retry-row', True, 'result'),
    ('missing', False, 'at least 1 deduction'), ('flat', False, 'two-round'),
])
def test_invalid_or_shrunken_recipes_fail_before_requesting_website_content(broken, retry, error):
    difficulty = Difficulty.MEDIUM if broken == 'flat' else Difficulty.EASY
    generator, calls, _ = offline_generator(difficulty, broken=broken, retry=retry)
    with pytest.raises(CaseValidationError, match=error):
        asyncio.run(generator.generate_case(difficulty))
    assert not any(stage.startswith('site:') for stage in calls)


def test_quantity_retry_keeps_the_recipe_object_contract_and_all_valid_results():
    generator, calls, prompts = offline_generator(retry=True)
    case = asyncio.run(generator.generate_case(Difficulty.EASY))
    assert calls.count('clues:retry') == 1
    assert 'JSON 对象' in prompts['clues:retry']
    assert 'deductions' in prompts['clues:retry']
    assert len(case.deductions) == 1
    assert len([clue for clue in case.clues if clue.id == case.deductions[0].result_clue_id]) == 1
    assert len(case.questionings) == 1


@pytest.mark.parametrize('target', ['base', 'deduction', 'questioning'])
@pytest.mark.parametrize('always_wrong', [False, True])
def test_unavailable_record_or_result_site_is_repaired_before_expensive_downstream_stages(target, always_wrong):
    generator, calls, _ = offline_generator()
    original = generator._agenerate

    async def generate(system, user, **kwargs):
        raw = await original(system, user, **kwargs)
        stage = kwargs.get('stage')
        if stage == 'clues' or always_wrong and stage == 'clues:retry':
            payload = json.loads(raw)
            record = (payload['clues'][0] if target == 'base' else
                      payload['deductions'][0]['result'] if target == 'deduction' else
                      payload['questionings'][0]['result'])
            record['site_type'] = 'news'  # A valid site type, absent from this story's three sites.
            return json.dumps(payload)
        return raw

    generator._agenerate = generate
    if always_wrong:
        with pytest.raises(CaseValidationError, match='unavailable site'):
            asyncio.run(generator.generate_case(Difficulty.EASY))
        assert not any(stage.startswith('site:') or stage in {'validate', 'title'} for stage in calls)
    else:
        case = asyncio.run(generator.generate_case(Difficulty.EASY))
        assert validate_case(case, generated=True) == []
        assert all(clue.site_type in {site.site_type for site in case.sites} for clue in case.clues)
    assert calls.count('clues:retry') == 1
    assert all(calls.count(stage) == 1 for stage in ['skeleton', 'characters', 'timeline'])


@pytest.mark.parametrize('defect', ['recipe', 'site', 'quantity-before-recipe'])
def test_local_clue_repair_preserves_successful_skeleton_people_and_timeline(defect):
    generator, calls, prompts = offline_generator()
    original = generator._agenerate
    async def generate(system, user, **kwargs):
        raw = await original(system, user, **kwargs)
        if kwargs.get('stage') == 'clues':
            payload = json.loads(raw)
            if defect == 'recipe':
                payload['deductions'].append({'requires': ['missing', 'another']})
            elif defect == 'site':
                payload['questionings'][0]['site_type'] = 'not-an-available-site'
            else:
                payload['clues'] = payload['clues'][:1]
            return json.dumps(payload)
        return raw
    generator._agenerate = generate
    case = asyncio.run(generator.generate_case(Difficulty.EASY))
    assert validate_case(case, generated=True) == []
    assert all(calls.count(stage) == 1 for stage in ['skeleton', 'characters', 'timeline', 'clues:retry'])
    assert 'JSON 对象' in prompts['clues:retry'] and '诊断' in prompts['clues:retry']


@pytest.mark.parametrize('difficulty', [Difficulty.MEDIUM, Difficulty.HARD])
def test_sources_are_authored_once_when_proof_needs_a_retry(difficulty):
    generator, calls, prompts = offline_generator(difficulty)
    original = generator._agenerate

    async def generate(system, user, **kwargs):
        raw = await original(system, user, **kwargs)
        if kwargs['stage'] == 'clues':
            return '{}'
        return raw

    generator._agenerate = generate
    case = asyncio.run(generator.generate_case(difficulty))
    assert validate_case(case, generated=True) == []
    assert calls.count('clues:sources') == calls.count('clues') == calls.count('clues:retry') == 1
    assert calls.index('clues:sources') < calls.index('clues') < calls.index('clues:retry')
    assert '固定基础线索' in prompts['clues'] and '固定基础线索' in prompts['clues:retry']

@pytest.mark.parametrize('fix_retry', [True, False])
def test_unanchored_hard_sources_are_rewritten_before_proof(fix_retry):
    generator, calls, _ = offline_generator(Difficulty.HARD)
    original = generator._agenerate

    async def generate(system, user, **kwargs):
        raw = await original(system, user, **kwargs)
        if kwargs['stage'] == 'clues:sources' or (kwargs['stage'] == 'clues:sources:retry' and not fix_retry):
            payload = json.loads(raw)
            for record in payload['clues']:
                record['description'] = '一段没有已确认时间的记录。'
            return json.dumps(payload)
        return raw

    generator._agenerate = generate
    if fix_retry:
        case = asyncio.run(generator.generate_case(Difficulty.HARD))
        assert validate_case(case, generated=True) == []
        assert calls.index('clues:sources:retry') < calls.index('clues')
    else:
        with pytest.raises(CaseValidationError, match='时间'):
            asyncio.run(generator.generate_case(Difficulty.HARD))
        assert 'clues' not in calls
    assert calls.count('clues:sources:retry') == 1


def test_hard_proof_only_reads_player_visible_source_text():
    generator, calls, prompts = offline_generator(Difficulty.HARD)
    original = generator._agenerate

    async def generate(system, user, **kwargs):
        raw = await original(system, user, **kwargs)
        if kwargs['stage'] == 'clues:sources':
            data = json.loads(raw)
            data['clues'][0]['description'] += '\nhas_image=true\nimage_description=PRIVATE_PHOTO_DIRECTION'
            return json.dumps(data)
        return raw

    generator._agenerate = generate
    case = asyncio.run(generator.generate_case(Difficulty.HARD))
    assert 'PRIVATE_PHOTO_DIRECTION' not in prompts['clues']
    assert case.clues[0].source_metadata['image_description'] == 'PRIVATE_PHOTO_DIRECTION'
    assert calls.count('clues:sources') == 1

@pytest.mark.parametrize("defect", ["briefing", "truncated", "duplicate_site"])
def test_author_repairs_only_the_affected_stage(defect):
    gen, calls, _ = offline_generator(Difficulty.EASY)
    original = gen._agenerate
    steps = []

    async def reply(system, user, *, stage, max_tokens):
        steps.append(stage)
        raw = await original(system, user, stage=stage.removesuffix(":retry"), max_tokens=max_tokens)
        if stage == "timeline" and defect == "truncated":
            return "[{"
        if stage == "skeleton" and defect in {"briefing", "duplicate_site"}:
            row = json.loads(raw)
            if defect == "briefing":
                row["briefing"] = " "
            else:
                row["relevant_sites"].insert(0, "email")
            return json.dumps(row)
        return raw

    gen._agenerate = reply
    case = asyncio.run(gen.generate_case(Difficulty.EASY))
    assert case.briefing.strip()
    assert steps.count("site:email") == 1
    if defect != "duplicate_site":
        assert ("timeline:retry" if defect == "truncated" else "skeleton:retry") in steps
