import asyncio
import json

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from src.db.models import Base
from src.domain.case_validator import CaseValidationError
from src.domain.player_visibility import player_case
from src.models.case import Difficulty
from src.routes import investigations
from src.services.case_memory_service import CaseMemoryService
from src.services.case_service import CaseService
from src.services.investigation_service import InvestigationService
from tests.test_generation_recipe_gate import offline_generator, with_raw_bases


@pytest.mark.parametrize(('broken', 'message'), [
    ('missing_question', 'at least one questioning'),
    ('missing_statement', 'statement'),
    ('unknown_speaker', 'speaker'),
    ('base_only', 'deduction result'),
    ('missing_source', 'at least one.*source'),
    ('early_judgment', 'leaks before questioning'),
])
def test_new_generated_content_is_rejected_before_website_generation(broken, message):
    generator, calls, _ = offline_generator()
    original = generator._agenerate

    async def generate(system, user, **kwargs):
        raw = await original(system, user, **kwargs)
        if kwargs.get('stage') not in ('clues', 'clues:retry', 'clues:provenance-repair'):
            return raw
        data = json.loads(raw)
        question = data['questionings'][0]
        if broken == 'missing_question': data['questionings'] = []
        elif broken == 'missing_statement': question.pop('statement')
        elif broken == 'unknown_speaker': question['speaker'] = '未登记人物'
        elif broken == 'base_only': question['requires'] = [c['title'] for c in data['clues'][:2]]
        elif broken == 'missing_source': data['timeline_sources'] = []
        elif broken == 'early_judgment': data['deductions'][0]['result']['analysis'] = question['response']
        return json.dumps(with_raw_bases(data))

    generator._agenerate = generate
    with pytest.raises(CaseValidationError, match=message):
        asyncio.run(generator.generate_case(Difficulty.EASY))
    assert not any(stage.startswith('site:') for stage in calls)


def test_generated_questioning_and_private_time_sources_survive_json_and_sqlite_reload(tmp_path, monkeypatch):
    async def play():
        engine = create_async_engine(f'sqlite+aiosqlite:///{(tmp_path / "game.db").as_posix()}')
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        store = CaseService()
        store.cases_dir = tmp_path / 'cases'
        store.memory_service = CaseMemoryService(tmp_path)
        service = InvestigationService()
        monkeypatch.setattr(investigations.case_service, 'get_case', store.get_case)
        try:
            async with engine.begin() as connection:
                await connection.run_sync(Base.metadata.create_all)
            generator, _, _ = offline_generator()
            case = await generator.generate_case(Difficulty.EASY)
            question = case.questionings[0]
            preview = player_case(case)
            assert preview['timeline'] == []
            assert question.response not in json.dumps(preview, ensure_ascii=False)
            assert preview['questionings'] == []
            assert question.id not in json.dumps(preview)
            async with sessions() as db:
                await store.save_case(db, case)
                progress = await service.create(db, case.id, case.title, len(case.clues))
                inv_id = progress.id
                for clue in case.clues:
                    if clue.tier == 1:
                        await investigations.discover_clue(inv_id, clue.id, db, analyze=False)
                wrong = await investigations.question_witness(inv_id, question.id,
                    investigations.QuestioningRequest(clue_ids=question.requires), db)
                assert not wrong['hit']
                chain = case.deductions[0]
                result = await investigations.deduce_clues(inv_id,
                    investigations.DeduceRequest(clue_ids=chain.requires), db)
                assert result['hit']
                answer = await investigations.question_witness(inv_id, question.id,
                    investigations.QuestioningRequest(clue_ids=question.requires), db)
                assert answer['hit'] and answer['response'] == question.response
                assert answer['clue']['id'] == question.result_clue_id
            # A new service/cache and DB session must reconstruct the completed interaction.
            reloaded_store = CaseService()
            reloaded_store.cases_dir = store.cases_dir
            reloaded = await reloaded_store.get_case(case.id)
            assert reloaded.timeline[0].source_excerpt == case.timeline[0].source_excerpt
            assert reloaded.deductions[0].evidence_basis == case.deductions[0].evidence_basis
            assert reloaded.questionings[0].evidence_basis == question.evidence_basis
            async with sessions() as db:
                restored = await InvestigationService().get(db, inv_id)
                visible = player_case(reloaded, restored)
            assert visible['questionings'][0]['completed']
            assert visible['questionings'][0]['response'] == question.response
            assert question.result_clue_id in restored.discovered_clue_ids
            assert visible['timeline'][0]['description'] == case.timeline[0].source_excerpt
            assert 'source_excerpt' not in json.dumps(visible)
            assert 'evidence_basis' not in json.dumps(visible)
            assert 'AUTHOR_ONLY_TRUTH' not in json.dumps(visible)
        finally:
            await engine.dispose()

    asyncio.run(play())
