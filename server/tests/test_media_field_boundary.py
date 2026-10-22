"""Media authoring controls must never become readable source records."""
import asyncio
import json

import pytest

from src.domain.player_visibility import player_case, player_site
from src.domain.source_records import compile_source_blocks
from src.models.case import Clue
from tests.test_case_validator import make_case
from tests.test_generation_recipe_gate import offline_generator
from src.models.case import Difficulty
from src.routes import cases, sites
from tests.test_investigation_service import FakeDb, make_record


def test_legacy_projection_removes_inline_media_controls_without_mutating_archive():
    case = make_case()
    body = '宅家的一天，谁也别来烦我～'
    leaked = body + '\nhas_image=true\nimage_description=PRIVATE_INLINE_PROMPT：客厅茶几照片。'
    case.clues[0].description = leaked
    case.sites[0].content_blocks[0].raw_content = leaked
    original = case.model_dump_json()
    public = player_case(case)
    assert public['clues'][0]['description'].strip() == body
    block = public['sites'][0]['content_blocks'][0]
    assert block['raw_content'].strip() == body
    assert block['metadata']['has_image'] == 'true'
    assert 'PRIVATE_INLINE_PROMPT' not in json.dumps(public)
    assert case.model_dump_json() == original


def test_projection_preserves_ordinary_story_discussion_of_image_fields():
    case = make_case()
    ordinary = '甲：日志里的 has_image=true 是什么意思？\n乙：image_description 是描述字段。\n“image_description=原文引用”'
    case.clues[0].description = ordinary
    case.sites[0].content_blocks[0].raw_content = ordinary
    assert player_case(case)['clues'][0]['description'] == ordinary
    assert player_site(case, case.sites[0]).content_blocks[0].raw_content == ordinary


def test_source_compiler_separates_explicit_media_lines_without_inventing_assets():
    clue = Clue(site_type='chat', title='生活动态',
        description='甲\n宅家追剧。\nhas_image=true\nimage_description=PRIVATE_INLINE_PROMPT：客厅茶几。',
        source_metadata={'has_moments': True, 'participants': '甲'})
    original = clue.model_dump_json()
    block, = compile_source_blocks([clue])
    assert block.raw_content.strip() == '甲\n宅家追剧。'
    assert block.metadata['image_description'] == 'PRIVATE_INLINE_PROMPT：客厅茶几。'
    assert block.metadata['has_image'] == 'true'
    assert 'image_url' not in block.metadata
    assert clue.model_dump_json() == original


@pytest.mark.parametrize('body,metadata', [
    ('正文\nhas_image=true\nimage_description=新提示词', {'image_description': '旧提示词'}),
    ('正文\nhas_image=maybe', {}),
    ('正文\nimage_description=', {}),
    ('has_image=true\nimage_description=只有提示词，没有来源正文', {}),
])
def test_new_source_compiler_rejects_media_fields_that_cannot_be_safely_separated(body, metadata):
    clue = Clue(site_type='chat', title='动态', description=body, source_metadata=metadata)
    with pytest.raises(ValueError, match='media_fields:'):
        compile_source_blocks([clue])


def test_prompt_timestamp_never_becomes_a_record_timestamp():
    clue = Clue(site_type='chat', title='动态', description='下午看电视。\nimage_description=2026-10-19 18:20，茶几照片。',
        source_metadata={'timestamp': '2026-10-19 18:20'})
    block, = compile_source_blocks([clue])
    assert 'timestamp' not in block.metadata


def test_generated_clue_is_normalized_before_literal_evidence_binding():
    generator, calls, _ = offline_generator()
    original = generator._agenerate

    async def generate(system, user, **kwargs):
        response = await original(system, user, **kwargs)
        if kwargs['stage'] == 'clues':
            payload = json.loads(response)
            payload['clues'][0]['description'] += '\nhas_image=true\nimage_description=PRIVATE_NEW_PROMPT：已知外观。'
            return json.dumps(payload)
        return response

    generator._agenerate = generate
    case = asyncio.run(generator.generate_case(Difficulty.EASY))
    clue = case.clues[0]
    assert 'image_description=' not in clue.description
    assert clue.source_metadata['image_description'] == 'PRIVATE_NEW_PROMPT：已知外观。'
    assert 'clues:retry' not in calls
    assert 'PRIVATE_NEW_PROMPT' not in json.dumps(player_case(case))


def test_media_controls_cannot_supply_a_literal_evidence_excerpt():
    generator, calls, _ = offline_generator()
    original = generator._agenerate

    async def generate(system, user, **kwargs):
        response = await original(system, user, **kwargs)
        if kwargs['stage'].startswith('clues'):
            payload = json.loads(response)
            title = payload['clues'][0]['title']
            payload['clues'][0]['description'] += '\nimage_description=PRIVATE_FALSE_EVIDENCE'
            for rule in [*payload['deductions'], *payload['questionings']]:
                for fact in rule['evidence_basis']['facts']:
                    if fact['clue_title'] == title:
                        fact['excerpt'] = 'PRIVATE_FALSE_EVIDENCE'
            return json.dumps(payload)
        return response

    generator._agenerate = generate
    with pytest.raises(ValueError):
        asyncio.run(generator.generate_case(Difficulty.EASY))
    assert not any(stage.startswith('site:') for stage in calls)


def test_generated_noise_media_controls_enter_metadata_before_publication():
    generator, _, _ = offline_generator()
    original = generator._agenerate

    async def generate(system, user, **kwargs):
        if kwargs['stage'].startswith('site:'):
            return json.dumps([{'title': '普通生活', 'raw_content':
                '宅家追剧。\nhas_image=true\nimage_description=PRIVATE_NOISE_PROMPT：客厅茶几。',
                'linked_clue_ids': [], 'metadata': {'author': '普通用户'}}])
        return await original(system, user, **kwargs)

    generator._agenerate = generate
    case = asyncio.run(generator.generate_case(Difficulty.EASY))
    block = next(block for site in case.sites for block in site.content_blocks if block.title == '普通生活')
    assert block.raw_content.strip() == '宅家追剧。'
    assert block.metadata['image_description'] == 'PRIVATE_NOISE_PROMPT：客厅茶几。'
    assert 'PRIVATE_NOISE_PROMPT' not in json.dumps(player_case(case))


def test_ambiguous_noise_media_controls_are_rejected_instead_of_silently_published():
    generator, _, _ = offline_generator()
    original = generator._agenerate

    async def generate(system, user, **kwargs):
        if kwargs['stage'].startswith('site:'):
            return json.dumps([{'title': '普通生活', 'raw_content': '宅家追剧。\nhas_image=maybe', 'linked_clue_ids': []}])
        return await original(system, user, **kwargs)

    generator._agenerate = generate
    with pytest.raises(ValueError, match='media_fields:'):
        asyncio.run(generator.generate_case(Difficulty.EASY))


def test_every_legacy_read_endpoint_removes_inline_media_controls(monkeypatch):
    case = make_case()
    leaked = '公开事实。\nhas_image=true\nimage_description=PRIVATE_ROUTE_PROMPT'
    case.clues[0].description = leaked
    case.sites[0].content_blocks[0].raw_content = leaked
    original = case.model_dump_json()

    async def load(_):
        return case

    monkeypatch.setattr(cases.case_service, 'get_case', load)
    db = FakeDb(make_record())
    responses = [
        asyncio.run(cases.get_case(case.id)),
        asyncio.run(sites.get_site_content('inv-1', 'email', db)),
        asyncio.run(sites.search_site('inv-1', 'email', '', db)),
        asyncio.run(sites.get_site_block('inv-1', 'email', 'block-1', db)),
    ]
    assert all('PRIVATE_ROUTE_PROMPT' not in json.dumps(value) for value in responses)
    assert case.model_dump_json() == original


def test_legacy_projection_redacts_invalid_boolean_controls_without_swallowing_following_body():
    case = make_case()
    body = '原始正文。\nhas_image=maybe\n甲：has_image=maybe 是什么意思？'
    case.clues[0].description = body
    case.sites[0].content_blocks[0].raw_content = body
    public = player_case(case)
    expected = '原始正文。\n甲：has_image=maybe 是什么意思？'
    assert public['clues'][0]['description'] == expected
    assert public['sites'][0]['content_blocks'][0]['raw_content'] == expected


def test_legacy_projection_hides_ambiguous_private_prompt_tail_without_mutating_source():
    case = make_case()
    body = '事实正文。\nimage_description=PRIVATE_FIRST_LINE\nPRIVATE_UNMARKED_CONTINUATION\n可能是正文也可能是提示词续行。'
    case.clues[0].description = body
    case.sites[0].content_blocks[0].raw_content = body
    original = case.model_dump_json()
    public = player_case(case)
    assert public['clues'][0]['description'].strip() == '事实正文。'
    assert public['sites'][0]['content_blocks'][0]['raw_content'].strip() == '事实正文。'
    assert 'PRIVATE_' not in json.dumps(public)
    assert case.model_dump_json() == original


@pytest.mark.parametrize('controls', [
    'image_description=第一行\n未标记的提示词续行',
    'has_image=true\n也可能是正文，无法安全区分',
    'image_description="未闭合提示词\n第二行',
])
def test_new_source_rejects_unmarked_content_after_media_controls(controls):
    clue = Clue(site_type='chat', title='动态', description='事实正文。\n' + controls)
    with pytest.raises(ValueError, match='media_fields:'):
        compile_source_blocks([clue])
