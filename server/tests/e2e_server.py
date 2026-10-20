"""Real local API/SQLite for browser tests; the external LLM boundary is offline."""
from src.main import app  # noqa: F401
from src.routes import investigations
from src.services import conversation_service
from contextlib import asynccontextmanager
import os
from datetime import date

from src.db.engine import async_session
from src.services.world_echo_service import WorldEcho, WorldEchoService

original_lifespan = app.router.lifespan_context


@asynccontextmanager
async def contact_story_lifespan(application):
    async with original_lifespan(application):
        # Synthetic contact projections belong only to the isolated browser DB.
        if os.getenv('DARKLINE_DATA_DIR'):
            store = conversation_service.case_service
            base = await store.get_case('tutorial_001')
            async with async_session() as db:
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
