"""Real compilation, storage and local verdicts; offline authors are not quality samples."""
import asyncio
import json

import pytest
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from src.db.models import Base
from src.domain.player_visibility import player_case
from src.models.case import Difficulty
from src.models.schemas import SubmitTheoryRequest
from src.routes import investigations
from src.services.case_memory_service import CaseMemoryService
from src.services.case_service import CaseService
from src.services.investigation_service import InvestigationService
from tests.test_generation_recipe_gate import offline_generator


@pytest.mark.parametrize('difficulty', list(Difficulty))
@pytest.mark.parametrize('alternative', [0, 1])
def test_generated_claims_close_locally_on_either_path_after_sqlite_reload(tmp_path, monkeypatch, difficulty, alternative):
    async def play():
        engine = create_async_engine(f'sqlite+aiosqlite:///{(tmp_path / "game.db").as_posix()}')
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        store = CaseService()
        store.cases_dir = tmp_path / 'cases'
        store.memory_service = CaseMemoryService(tmp_path)
        monkeypatch.setattr(investigations.case_service, 'get_case', store.get_case)

        class NoModel:
            def __init__(self):
                raise AssertionError('Local investigation must never instantiate the model agent')

        monkeypatch.setattr(investigations, 'InvestigationAgent', NoModel)
        try:
            async with engine.begin() as connection:
                await connection.run_sync(Base.metadata.create_all)
            generator, _, _ = offline_generator(difficulty)
            original = generator._agenerate

            async def author(system, user, **kwargs):
                raw = await original(system, user, **kwargs)
                if kwargs['stage'] == 'characters':
                    people = json.loads(raw)
                    people.append({**people[0], 'id': 'innocent', 'name': 'Chen Yu'})
                    return json.dumps(people)
                return raw

            generator._agenerate = author
            case = await generator.generate_case(difficulty)
            claims = case.solution.verdict_claims
            public = player_case(case)['verdict']
            assert public['mode'] == 'local'
            assert public['claims'] == [{'id': c.id, 'title': c.title} for c in claims]
            assert 'evidence_sets' not in json.dumps(player_case(case))
            evidence = {claim.id: claim.evidence_sets[alternative] for claim in claims}
            service = InvestigationService()
            async with sessions() as db:
                await store.save_case(db, case)
                inv = await service.create(db, case.id, case.title, len(case.clues))
                inv_id = inv.id
                suspect = case.characters[0].id
                async def submit(selected, person=suspect):
                    return await investigations.submit_theory(inv_id, SubmitTheoryRequest(
                        content='离线流程验收', suspect_id=person, claim_evidence=selected), db)

                # Knowing private result IDs is not a substitute for discovering them.
                with pytest.raises(HTTPException) as spoofed:
                    await submit(evidence)
                assert spoofed.value.status_code == 422
                assert not (await submit({}))['case_solved']
                for clue in [c for c in case.clues if c.tier == 1][:3]:
                    await investigations.discover_clue(inv_id, clue.id, db, analyze=False)
                question = case.questionings[0]
                premature = await investigations.question_witness(inv_id, question.id,
                    investigations.QuestioningRequest(clue_ids=question.requires), db)
                assert not premature['hit']
                chain = next(c for c in case.deductions if c.result_clue_id in question.requires)
                deduction = await investigations.deduce_clues(inv_id,
                    investigations.DeduceRequest(clue_ids=chain.requires), db)
                assert deduction['hit']
                answer = await investigations.question_witness(inv_id, question.id,
                    investigations.QuestioningRequest(clue_ids=question.requires), db)
                assert answer['hit']
                wrong = await submit(evidence, case.characters[1].id)
                assert not wrong['case_solved']
                assert all(row['satisfied'] for row in wrong['claim_feedback'])
                missing = await submit({key: value for key, value in evidence.items() if key != 'result'})
                assert not missing['case_solved']
                assert not next(row for row in missing['claim_feedback'] if row['id'] == 'result')['satisfied']

            fresh = CaseService()
            fresh.cases_dir = store.cases_dir
            reloaded = await fresh.get_case(case.id)
            assert reloaded.solution.verdict_claims == claims
            monkeypatch.setattr(investigations.case_service, 'get_case', fresh.get_case)
            async with sessions() as db:
                solved = await investigations.submit_theory(inv_id, SubmitTheoryRequest(
                    content='重载后提交另一组明确依据', suspect_id=suspect, claim_evidence=evidence), db)
                assert solved['case_solved'] and solved['verdict_mode'] == 'local'
                restored = await InvestigationService().get(db, inv_id)
                assert restored.outcome.solved
                assert restored.theories[-1].claim_evidence == evidence
                assert len(restored.discovered_clue_ids) < len(case.clues)
        finally:
            await engine.dispose()

    asyncio.run(play())
