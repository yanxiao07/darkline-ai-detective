import asyncio
import json

import pytest

from src.agent.case_generator import CaseGenerator
from src.domain.source_records import compile_source_blocks
from src.models.case import Clue, Difficulty, SiteType
from tests.test_generation_recipe_gate import offline_generator


def test_source_body_and_display_metadata_have_one_authoritative_version():
    clue = Clue(site_type='police_db', title='检验记录', content_type='forensic_report',
        description='2026-10-19 18:20，样本检出药物残留，不能据此判定死因。',
        source_metadata={'timestamp': '2026-10-19 18:20', 'officer': '技术科'})
    block, = compile_source_blocks([clue])
    assert block.raw_content == clue.description
    assert block.linked_clue_ids == [clue.id]
    assert block.metadata['timestamp'] == '2026-10-19 18:20'
    assert block.metadata['officer'] == '技术科'
    block.metadata['officer'] = 'changed'
    assert clue.source_metadata['officer'] == '技术科'


def test_source_compiler_excludes_hidden_results_and_merges_the_same_chat_pair():
    records = [Clue(site_type='chat', title=f'记录{index}', description=f'甲：第{index}段记录',
                    source_metadata={'account_owner': '甲', 'participants': '乙'}) for index in range(2)]
    hidden = Clue(site_type='chat', title='隐藏判断', description='不能提前出现', tier=2)
    block, = compile_source_blocks([*records, hidden])
    assert block.raw_content == '\n'.join(record.description for record in records)
    assert block.linked_clue_ids == [record.id for record in records]
    assert hidden.description not in block.raw_content


def test_moments_posts_remain_separate_from_chat_and_have_canonical_authors():
    clue = Clue(site_type='chat', title='午后动态', description='甲\n今天去看展览。',
                source_metadata={'has_moments': True, 'participants': '甲'})
    block, = compile_source_blocks([clue])
    assert block.metadata['has_moments'] == 'true'
    assert block.metadata['participants'] == '甲'
    assert block.raw_content == clue.description


def test_moments_author_comes_from_the_authored_record_when_the_title_omits_the_name():
    clue = Clue(site_type='chat', title='朋友圈：深夜加班的行政主管', description='潘佩兰\n报表终于做完了。',
                source_metadata={'author': '潘佩兰', 'has_image': True})
    block, = compile_source_blocks([clue], character_names=['潘佩兰', '许海峰'])
    assert block.metadata['participants'] == block.metadata['sender_0'] == '潘佩兰'


def test_author_answers_and_unverified_media_or_dates_are_not_source_frame_fields():
    clue = Clue(site_type='news', title='报道', description='2026-10-19 18:20，公开通报。',
        source_metadata={'analysis': 'PRIVATE_ANSWER', 'role_in_case': 'perpetrator',
                         'timestamp': '2026-10-15 09:00', 'image_url': 'https://invalid.example/fake.png'})
    block, = compile_source_blocks([clue])
    assert block.metadata == {'timestamp': '2026-10-19 18:20'}


@pytest.mark.parametrize('field', ['timestamp', 'start_date', 'last_time', 'transaction_time'])
def test_source_frame_never_adds_a_time_missing_from_the_readable_record(field):
    clue = Clue(site_type='chat', title='聊天备份', description='甲：明天见。\n乙：好。',
                source_metadata={'account_owner': '甲', 'participants': '乙', field: '2026-10-19 18:20'})
    block, = compile_source_blocks([clue])
    assert field not in block.metadata


@pytest.mark.parametrize('field', ['timestamp', 'start_date', 'last_time', 'transaction_time'])
def test_source_frame_preserves_times_actually_written_in_the_record(field):
    stamp = '2026-10-19 18:20'
    clue = Clue(site_type='chat', title='聊天备份', description=f'{stamp}\n甲：明天见。',
                source_metadata={'account_owner': '甲', 'participants': '乙', field: stamp})
    block, = compile_source_blocks([clue])
    assert block.metadata[field] == stamp


def test_site_model_cannot_rewrite_records_or_add_case_specific_noise():
    generator, calls, prompts = offline_generator()
    original = generator._agenerate
    async def generate(system, user, **kwargs):
        if kwargs['stage'].startswith('site:'):
            calls.append(kwargs['stage'])
            prompts[kwargs['stage']] = user
            return json.dumps([
                {'title': '伪造记录', 'raw_content': '死亡时间改为10月15日，金额改为85万。', 'linked_clue_ids': ['invented-id']},
                {'title': '补充案情', 'raw_content': 'Lin Mei死亡原因改写了。', 'linked_clue_ids': []},
                {'title': '系统公告', 'raw_content': '周日夜间进行系统维护。', 'linked_clue_ids': []},
            ])
        return await original(system, user, **kwargs)
    generator._agenerate = generate
    case = asyncio.run(generator.generate_case(Difficulty.EASY))
    for clue in [clue for clue in case.clues if clue.tier < 2]:
        sources = [block for site in case.sites for block in site.content_blocks if clue.id in block.linked_clue_ids]
        assert len(sources) == 1
        assert clue.description in sources[0].raw_content
    published = '\n'.join(block.raw_content for site in case.sites for block in site.content_blocks)
    assert '死亡时间改为' not in published and '死亡原因改写' not in published
    assert '系统维护' in published
    assert 'A clue that supports the truth' not in prompts['site:email']
