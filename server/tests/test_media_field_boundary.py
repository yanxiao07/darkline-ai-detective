"""Media authoring controls must never become readable source records."""
import json

import pytest

from src.domain.player_visibility import player_case, player_site
from src.domain.source_records import compile_source_blocks
from src.models.case import Clue
from tests.test_case_validator import make_case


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
