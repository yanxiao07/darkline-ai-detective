"""Real local API/SQLite for browser tests; the external LLM boundary is offline."""
from src.main import app  # noqa: F401
from src.routes import investigations
from src.services import conversation_service
from contextlib import asynccontextmanager
import os
from datetime import date
from pathlib import Path

from src.db.engine import async_session
from src.services.world_echo_service import WorldEcho, WorldEchoService
from src.models.case import Case, Clue, Difficulty, SiteContentBlock
from src.domain.source_records import compile_source_blocks

original_lifespan = app.router.lifespan_context


@asynccontextmanager
async def contact_story_lifespan(application):
    async with original_lifespan(application):
        # Synthetic contact projections belong only to the isolated browser DB.
        if os.getenv('DARKLINE_DATA_DIR'):
            store = conversation_service.case_service
            base = await store.get_case('tutorial_001')
            async with async_session() as db:
                # Author candidates are opt-in fixtures of this isolated server.
                # The production lifespan only imports seed/cases, never authoring/.
                candidate = Path(__file__).parents[1] / 'authoring/candidates/hanjiang-proof-v1.json'
                await store.save_case(db, Case.model_validate_json(candidate.read_bytes()))
                reef = Path(__file__).parents[1] / 'authoring/candidates/reef-proof-v1.json'
                await store.save_case(db, Case.model_validate_json(reef.read_bytes()))
                clock = Path(__file__).parents[1] / 'authoring/candidates/clock-proof-v1.json'
                await store.save_case(db, Case.model_validate_json(clock.read_bytes()))
                from tests.deduction_corpus import deduction_corpus_case
                for difficulty in Difficulty:
                    await store.save_case(db, await deduction_corpus_case(difficulty))
                for case_id, name, crime, briefing in [
                    ('test_conspiracy_contact', '陆文远', 'conspiracy', '陆文远在个人回顾展开幕前夜突发心梗离世。'),
                    ('test_missing_contact', '苏婉清', 'missing_person', '苏婉清在台风过境后的清晨失踪，至今下落不明。'),
                ]:
                    case = base.model_copy(deep=True)
                    case.id = case_id
                    case.title = f'{name}联系状态测试夹具'
                    case.crime_type = type(base.crime_type)(crime)
                    case.victim = name
                    case.briefing = briefing
                    case.characters[0].name = name
                    case.is_tutorial = False
                    await store.save_case(db, case)
                case = base.model_copy(deep=True)
                case.id = 'test_resolved_echoes'
                case.title = '已破旧案回声测试'
                case.is_tutorial = False
                case.time_period = '2024年3月12日'
                echo = WorldEcho(case_id='isolated-solved-case', title='旧港账簿', crime_type='fraud',
                    location='旧港', briefing='已结案', source_time_period='2023年1月2日',
                    source_date=date(2023, 1, 2), state='resolved', public_question='旧案回访',
                    official_outcome='警方已确认旧案人物涉嫌本案，案件已侦破。')
                for site in case.sites:
                    block = WorldEchoService.background_block(echo, site.site_type,
                        target_time_period=case.time_period, available_authors=[case.characters[0].name])
                    if block:
                        site.content_blocks.append(block)
                bank_record = Clue(site_type='bank', title='未载明余额的银行记录',
                    description='2024-03-12 09:30，银行只确认转出50万元，余额未载明。')
                case.clues.append(bank_record)
                next(site for site in case.sites if site.site_type == 'bank').content_blocks.extend(
                    compile_source_blocks([bank_record]))
                await store.save_case(db, case)
                case = base.model_copy(deep=True)
                case.id = 'test_media_text_boundary'
                case.title = '内嵌图片字段隔离测试'
                case.is_tutorial = False
                body = '徐慧玲\n宅家的一天，追剧吃零食。\nhas_image=true\nimage_description=PRIVATE_INLINE_PROMPT：茶几与遥控器。'
                clue = Clue(id='media-moment-clue', title='宅家动态原文', site_type='chat', description=body)
                case.clues.append(clue)
                next(site for site in case.sites if site.site_type == 'chat').content_blocks.append(
                    SiteContentBlock(id='inline-moment', title='宅家动态', block_type='post', raw_content=body,
                        metadata={'has_moments': 'true', 'author': '徐慧玲', 'participants': '徐慧玲'}, linked_clue_ids=[clue.id]))
                next(site for site in case.sites if site.site_type == 'social').content_blocks.append(
                    SiteContentBlock(id='inline-social', block_type='post', title='咖啡记录',
                        raw_content='深夜杯测，寻找更纯粹的风味。\nhas_image=true\nimage_description=PRIVATE_INLINE_PROMPT：咖啡杯与笔记本。',
                        metadata={'author': '钱思源'}))
                await store.save_case(db, case)
                case = base.model_copy(deep=True)
                case.id = 'test_archive_integrity'
                case.title = '历史消息与图片隐私测试'
                case.is_tutorial = False
                case.characters[1].name = '潘佩兰'
                case.characters[2].name = '许海峰'
                case.solution.perpetrator = '潘佩兰'
                for question in case.questionings:
                    question.speaker = '潘佩兰'
                    question.site_type = type(question.site_type)('police_db')
                chat = next(site for site in case.sites if site.site_type == 'chat')
                chat.content_blocks.extend([
                    SiteContentBlock(id='paired', title='双人聊天',
                        raw_content='潘佩兰：今晚不回去了。\n许海峰：好的，明天见。',
                        metadata={'account_owner': '潘佩兰', 'participants': '潘佩兰, 许海峰'}),
                    SiteContentBlock(id='group', title='探店群',
                        raw_content='卫亦凡：有没有推荐？\n毛慧玲：我上次去的那家不错。\n黎思宁：发个定位。',
                        metadata={'account_owner': '卫亦凡', 'participants': '江宁美食探店群'}),
                    SiteContentBlock(id='order', title='购物订单截图',
                        raw_content='[图片内容：订单详情]\n商品：静音叶片 x2\n收货地址：仓库代收点\n下单时间：2023-10-13 18:00\n备注：用于通风改造',
                        metadata={'account_owner': '潘佩兰', 'participants': '潘佩兰、许海峰'}),
                    SiteContentBlock(id='transfers', title='转账备份',
                        raw_content='潘佩兰：[转账: 500.00元]\n许海峰：[转账: 300.00元]',
                        metadata={'account_owner': '潘佩兰', 'participants': '转账备份',
                                  'sender_0': '潘佩兰', 'sender_1': '许海峰',
                                  'transaction_amount': '999.00', 'transaction_direction': 'received'}),
                ])
                for site in case.sites:
                    for block in site.content_blocks:
                        if block.metadata.get('image_url'):
                            block.metadata['image_description'] = 'PRIVATE_IMAGE_PROMPT：特写镜头，人物居中，阴影清晰，无文字无水印。'
                await store.save_case(db, case)
                case = case.model_copy(deep=True)
                case.id = 'test_no_chat_records'
                case.title = '没有聊天备份的人物联系测试'
                archive = next(site for site in case.sites if site.site_type == 'chat')
                next(site for site in case.sites if site.site_type == 'email').content_blocks.extend(archive.content_blocks)
                case.sites = [site for site in case.sites if site.site_type != 'chat']
                for clue in case.clues:
                    if clue.site_type == 'chat':
                        clue.site_type = type(clue.site_type)('email')
                await store.save_case(db, case)
        yield


app.router.lifespan_context = contact_story_lifespan


class OfflineInvestigationAgent:
    async def analyze_clue(self, case, clue, discovered_clues):
        return clue.analysis or "请结合其他来源交叉验证这条记录。"


investigations.InvestigationAgent = OfflineInvestigationAgent


class OfflineCharacterAgent:
    async def reply(self, context, message):
        return '你想核对哪段经历？我只能讲自己知道的事，具体记录可以一起看看。'


conversation_service.CharacterAgent = OfflineCharacterAgent
