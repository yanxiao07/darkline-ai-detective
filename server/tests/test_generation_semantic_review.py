import asyncio
import json

import pytest

from src.domain.case_validator import CaseValidationError, validate_case
from src.models.case import Difficulty
from tests.test_generation_recipe_gate import offline_generator


@pytest.mark.parametrize('difficulty', list(Difficulty))
@pytest.mark.parametrize('review', [
    {'approved': False, 'issues': [{'code': 'dead_contact', 'message': 'PRIVATE_STORY_DETAIL'}], 'summary': ''},
    {'approved': True, 'issues': [{'code': 'contradiction', 'message': 'PRIVATE_STORY_DETAIL'}], 'summary': ''},
    {'approved': 'true', 'issues': []},
])
def test_every_difficulty_must_stop_on_rejected_or_invalid_story_review(difficulty, review):
    generator, calls, _ = offline_generator(difficulty)
    original = generator._agenerate
    async def generate(system, user, **kwargs):
        raw = await original(system, user, **kwargs)
        return json.dumps(review) if kwargs.get('stage') == 'validate' else raw
    generator._agenerate = generate
    with pytest.raises(CaseValidationError, match='story review') as exc:
        asyncio.run(generator.generate_case(difficulty))
    assert calls.count('validate') == 1
    assert 'PRIVATE_STORY_DETAIL' not in str(exc.value)
    assert 'title' not in calls


@pytest.mark.parametrize('difficulty', list(Difficulty))
def test_accepted_review_is_private_and_not_used_as_solution_text(difficulty):
    generator, calls, prompts = offline_generator(difficulty)
    original = generator._agenerate
    async def generate(system, user, **kwargs):
        raw = await original(system, user, **kwargs)
        return json.dumps({'approved': True, 'issues': [], 'summary': 'PRIVATE_REVIEW_SUMMARY'}) if kwargs.get('stage') == 'validate' else raw
    generator._agenerate = generate
    case = asyncio.run(generator.generate_case(difficulty))
    assert calls.count('validate') == 1
    assert case.generation_review['approved'] is True
    assert 'PRIVATE_REVIEW_SUMMARY' not in case.solution.full_explanation
    from src.domain.player_visibility import player_case
    assert 'PRIVATE_REVIEW_SUMMARY' not in json.dumps(player_case(case))
    contract = json.loads(prompts['validate'].split('请审核以下完整案件：', 1)[1])['mechanical_reachability']
    assert contract['unreachable_ids'] == []
    assert set(contract['eventually_reachable_ids']) == {clue.id for clue in case.clues}
    gameplay = json.loads(prompts['validate'].split('请审核以下完整案件：', 1)[1])['gameplay_contract']
    assert gameplay['terminal_testimony_is_usable_evidence'] is True
    assert gameplay['extra_final_deduction_required'] is False

@pytest.mark.parametrize('outcome', ['approved', 'rejected', 'edit_source', 'missing_id', 'cited_time', 'break_quote', 'approve_with_edits'])
def test_local_review_edits_require_a_second_verdict(outcome):
    generator, calls, _ = offline_generator()
    original = generator._agenerate
    chosen = []

    async def generate(system, user, **kwargs):
        stage = kwargs['stage']
        raw = await original(system, user, **kwargs)
        if stage not in {'validate', 'validate:recheck'}:
            return raw
        case = json.loads(user.split('请审核以下完整案件：', 1)[1])
        if stage == 'validate:recheck':
            assert case['verdict_claims'][0]['evidence_sets'] == chosen
            return json.dumps({'approved': outcome == 'approved',
                               'issues': [] if outcome == 'approved' else ['still unsupported']})
        chosen.extend(case['verdict_claims'][0]['evidence_sets'][:1])
        edit = {'section': 'verdict_claims', 'id': 'identity', 'field': 'evidence_sets', 'value': chosen}
        if outcome == 'edit_source':
            edit = {'section': 'clues', 'id': case['clues'][0]['id'], 'field': 'description', 'value': 'invented'}
        if outcome == 'cited_time':
            event = next(t for t in case['timeline'] if t['source_clue_id'])
            edit = {'section': 'timeline', 'id': event['id'], 'field': 'description', 'value': 'changed'}
        if outcome == 'break_quote':
            derived = next(c for c in case['clues'] if c['id'] in case['questionings'][0]['requires'] and c['tier'] >= 2)
            edit = {'section': 'clues', 'id': derived['id'], 'field': 'description', 'value': 'changed'}
        if outcome == 'missing_id':
            edit['value'] = [['unknown']]
        if outcome == 'approve_with_edits':
            return json.dumps({'approved': True, 'issues': [], 'repairs': [edit]})
        return json.dumps({'approved': False, 'issues': ['insufficient evidence'], 'repairs': [edit]})

    generator._agenerate = generate
    if outcome == 'approved':
        case = asyncio.run(generator.generate_case(Difficulty.EASY))
        assert case.solution.verdict_claims[0].evidence_sets == chosen
    else:
        with pytest.raises(CaseValidationError, match='story review'):
            asyncio.run(generator.generate_case(Difficulty.EASY))
        assert 'title' not in calls
    assert calls.count('validate:recheck') == int(outcome in {'approved', 'rejected'})
    assert calls.count('clues') == calls.count('validate') == 1


def test_review_references_exact_duplicate_site_text_and_keeps_background_in_full():
    generator, _, prompts = offline_generator()
    case = asyncio.run(generator.generate_case(Difficulty.EASY))
    review = json.loads(prompts['validate'].split('请审核以下完整案件：', 1)[1])
    by_id = {c.id: c.description for c in case.clues}
    referenced = 0
    for site, authored in zip(review['sites'], case.sites):
        for block, original in zip(site['content_blocks'], authored.content_blocks, strict=True):
            if 'raw_content_ref' in block:
                key = block['raw_content_ref']
                assert key in block['linked_clue_ids'] and 'raw_content' not in block
                assert by_id[key] == original.raw_content
                referenced += 1
            else:
                assert block['raw_content'] == original.raw_content
    assert referenced > 0


def test_full_case_script_audits_before_requesting_model_review():
    generator, calls, _ = offline_generator()
    build_sites = generator._author_sites

    async def author_sites(draft, **kwargs):
        await build_sites(draft, **kwargs)
        draft.sites.append(draft.sites[0].model_copy(deep=True))

    generator._author_sites = author_sites
    with pytest.raises(CaseValidationError, match='site types must be unique'):
        asyncio.run(generator.generate_case(Difficulty.EASY))
    assert 'validate' not in calls
    assert 'title' not in calls


@pytest.mark.parametrize('followup', ['none', 'text', 'another_source'])
def test_missing_evidence_remediation_rebuilds_sources_and_passes_reaudit(followup):
    generator, calls, _ = offline_generator()
    original = generator._agenerate
    new_title = '补调的交接凭据'
    new_text = '原始交接联确认领取人与物品编号，保留经手人员的双签记录。'

    async def generate(system, user, **kwargs):
        stage = kwargs['stage']
        raw = await original(system, user, **kwargs)
        if stage == 'validate':
            return json.dumps({'approved': False, 'issues': [
                {'code': 'EVIDENCE_CHAIN_IDENTITY_UNSUPPORTED', 'message': '缺少独立交接原文'},
            ]})
        if stage == 'validate:evidence-repair':
            title = new_title if calls.count(stage) == 1 else '补调的保管交接记录'
            return json.dumps({'clues': [
                {'title': title, 'description': new_text, 'site_type': 'email'},
            ]})
        if stage == 'clues' and '固定基础线索' in user:
            proof = json.loads(raw)
            proof['verdict_claims'][0]['evidence_sets'] = [[new_title]]
            return json.dumps(proof)
        if stage in {'validate:recheck', 'validate:final-recheck'}:
            payload = json.loads(user.split('请审核以下完整案件：', 1)[1])
            clue = next(item for item in payload['clues'] if item['title'] == new_title)
            assert [clue['id']] in payload['verdict_claims'][0]['evidence_sets']
            assert any(clue['id'] in block['linked_clue_ids']
                       for site in payload['sites'] for block in site['content_blocks'])
            if followup == 'text' and stage == 'validate:recheck':
                return json.dumps({'approved': False, 'issues': ['解释需收窄'],
                    'repairs': [{'section': 'clues', 'id': clue['id'], 'field': 'analysis', 'value': '核对领取人。'}]})
            if followup == 'another_source' and stage == 'validate:recheck':
                return json.dumps({'approved': False, 'issues': [
                    {'code': 'MISSING_INDEPENDENT_EVIDENCE', 'message': '缺少保管交接记录'},
                ]})
            if followup == 'text':
                assert clue['analysis'] == '核对领取人。'
            if followup == 'another_source':
                assert any(item['title'] == '补调的保管交接记录' for item in payload['clues'])
            return json.dumps({'approved': True, 'issues': []})
        return raw

    generator._agenerate = generate
    case = asyncio.run(generator.generate_case(Difficulty.EASY))
    assert calls.count('skeleton') == calls.count('timeline') == 1
    assert calls.count('validate:evidence-repair') == (2 if followup == 'another_source' else 1)
    assert calls.index('validate:evidence-repair') < calls.index('validate:recheck') < calls.index('title')
    assert calls.count('validate:final-recheck') == int(followup != 'none')
    assert validate_case(case, generated=True) == []


def test_malformed_review_retries_only_the_review_and_publishes_on_valid_approval():
    generator, calls, _ = offline_generator()
    original = generator._agenerate

    async def generate(system, user, **kwargs):
        response = await original(system, user, **kwargs)
        if kwargs['stage'] == 'validate':
            return '{"approved":'
        if kwargs['stage'] == 'validate:format-retry':
            return json.dumps({'approved': True, 'issues': []})
        return response

    generator._agenerate = generate
    assert asyncio.run(generator.generate_case(Difficulty.EASY)).generation_review['approved']
    assert calls.count('clues') == calls.count('validate') == calls.count('validate:format-retry') == 1
