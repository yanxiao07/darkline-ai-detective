"""Current homicide proof must stay independent of family history and account ownership."""
import asyncio
import json
import re
from pathlib import Path

import pytest
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from src.db.models import Base
from src.domain.case_validator import validate_case
from src.domain.character_availability import contact_unavailable_reason
from src.domain.player_visibility import player_case
from src.domain.verdict import evaluate_verdict
from src.models.case import Case
from src.models.schemas import SubmitTheoryRequest
from src.routes import investigations
from src.services.case_memory_service import CaseMemoryService
from src.services.case_quality import evaluate_case_bytes
from src.services.case_service import CaseService
from src.services.investigation_service import InvestigationService


CANDIDATE = Path(__file__).parents[1] / 'authoring/candidates/clock-proof-v1.json'


@pytest.fixture
def clock():
    return Case.model_validate_json(CANDIDATE.read_bytes())


def test_clock_candidate_meets_current_strict_contract_without_becoming_a_seed(clock):
    assert clock.id == 'author-clock-proof-v1' and clock.status == 'draft'
    assert validate_case(clock, generated=True) == []
    report = evaluate_case_bytes(CANDIDATE.read_bytes(), profile='generated', require_local_verdict=True)
    assert report['deterministic_passed'] and report['closure']['deterministic_ready'], report
    assert report['quality_approved'] is False and report['semantic_review'] == 'required'
    assert report['evidence']['source_unverified_rule_ids'] == []
    assert len(report['evidence']['covered_rule_ids']) == 5
    assert not (CANDIDATE.parents[2] / 'seed/cases' / CANDIDATE.name).exists()


def test_clock_preview_keeps_private_rules_and_dead_witness_separate(clock):
    victim = next(p for p in clock.characters if p.id == 'ck_zhou')
    assert contact_unavailable_reason(clock, victim)
    assert all(q.speaker != victim.name for q in clock.questionings)
    view = player_case(clock)
    encoded = json.dumps(view, ensure_ascii=False)
    assert 'evidence_basis' not in encoded and 'evidence_sets' not in encoded
    assert clock.questionings[0].response not in encoded and view['timeline'] == []


@pytest.mark.parametrize('alternative', [0, 1])
def test_clock_two_closure_paths_require_each_link_and_correct_person(clock, alternative):
    chosen = {c.id: c.evidence_sets[alternative] for c in clock.solution.verdict_claims}
    known = {c.id for c in clock.clues}
    assert evaluate_verdict(clock, '', 'ck_lin', chosen, known).case_solved
    assert not evaluate_verdict(clock, '', 'ck_zhao', chosen, known).case_solved
    for key, ids in chosen.items():
        for clue_id in ids:
            incomplete = {k: list(v) for k, v in chosen.items()}
            incomplete[key].remove(clue_id)
            assert not evaluate_verdict(clock, '', 'ck_lin', incomplete, known).case_solved


@pytest.mark.parametrize('substitutes', [
    ['ck_c01', 'ck_c02', 'ck_c03'], ['ck_c10', 'ck_c11', 'ck_c12'], ['ck_c17', 'ck_c18'],
])
def test_history_accounts_and_suspect_exclusion_do_not_replace_current_homicide_proof(clock, substitutes):
    known = {c.id for c in clock.clues}
    selected = {c.id: substitutes for c in clock.solution.verdict_claims}
    assert not evaluate_verdict(clock, '关系、旧案疑点或排除一人不能代替当前行为证据', 'ck_lin', selected, known).case_solved


def test_unlocked_core_cannot_be_guessed_and_submitted(clock):
    chosen = {c.id: c.evidence_sets[0] for c in clock.solution.verdict_claims}
    with pytest.raises(ValueError, match='已记录证据'):
        evaluate_verdict(clock, '', 'ck_lin', chosen, {c.id for c in clock.clues if c.tier < 2})


def test_tool_video_coverage_extends_through_original_item_sealing(clock):
    video = next(c.description for c in clock.clues if c.id == 'ck_c06')
    sealing = next(c.description for c in clock.clues if c.id == 'ck_c07')
    window = re.search(r'2024-03-16 (\d{2}):(\d{2})至(\d{2}):(\d{2})', video)
    sealed = re.search(r'2024-03-16 (\d{2}):(\d{2})', sealing)
    assert window and sealed
    begin, end = int(window[1]) * 60 + int(window[2]), int(window[3]) * 60 + int(window[4])
    assert begin <= int(sealed[1]) * 60 + int(sealed[2]) <= end


@pytest.mark.parametrize('reverse', [False, True])
def test_sqlite_current_case_closes_while_history_only_investigation_stays_open(clock, tmp_path, monkeypatch, reverse):
    async def play():
        engine = create_async_engine(f'sqlite+aiosqlite:///{(tmp_path / "game.db").as_posix()}')
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        store = CaseService()
        store.cases_dir = tmp_path / 'cases'
        store.memory_service = CaseMemoryService(tmp_path)
        monkeypatch.setattr(investigations.case_service, 'get_case', store.get_case)

        class NoModel:
            def __init__(self):
                raise AssertionError('offline authored investigation must not request a model')

        monkeypatch.setattr(investigations, 'InvestigationAgent', NoModel)
        try:
            async with engine.begin() as connection:
                await connection.run_sync(Base.metadata.create_all)
            async with sessions() as db:
                await store.save_case(db, clock)
                progress = await InvestigationService().create(db, clock.id, clock.title, len(clock.clues))
                inv = progress.id
                order = [4, 5, 6, 7, 8, 13]
                for n in (list(reversed(order)) if reverse else order):
                    await investigations.discover_clue(inv, f'ck_c{n:02}', db, analyze=False)
                early = await investigations.question_witness(inv, 'ck_q1',
                    investigations.QuestioningRequest(clue_ids=['ck_c15', 'ck_c13']), db)
                assert not early['hit']
                with pytest.raises(HTTPException) as error:
                    await investigations.submit_theory(inv, SubmitTheoryRequest(content='', suspect_id='ck_lin',
                        claim_evidence={'identity': ['ck_c15']}), db)
                assert error.value.status_code == 422
                for chain in clock.deductions[:2]:
                    answer = await investigations.deduce_clues(inv, investigations.DeduceRequest(clue_ids=chain.requires), db)
                    assert answer['hit']
                answer = await investigations.question_witness(inv, 'ck_q1',
                    investigations.QuestioningRequest(clue_ids=['ck_c15', 'ck_c13']), db)
                assert answer['hit'] and '我当班办理' in answer['response']
                for n in [9, 11]:
                    await investigations.discover_clue(inv, f'ck_c{n:02}', db, analyze=False)
                answer = await investigations.deduce_clues(inv,
                    investigations.DeduceRequest(clue_ids=clock.deductions[3].requires), db)
                assert answer['hit']
                chosen = {c.id: c.evidence_sets[int(reverse)] for c in clock.solution.verdict_claims}
                for person, evidence, solved in [
                    ('ck_lin', {'identity': ['ck_c15']}, False),
                    ('ck_zhao', chosen, False), ('ck_lin', chosen, True),
                ]:
                    answer = await investigations.submit_theory(inv, SubmitTheoryRequest(content='',
                        suspect_id=person, claim_evidence=evidence), db)
                    assert answer['case_solved'] is solved
                history = await InvestigationService().create(db, clock.id, clock.title, len(clock.clues))
                for n in [3, 1, 2]:
                    await investigations.discover_clue(history.id, f'ck_c{n:02}', db, analyze=False)
                answer = await investigations.deduce_clues(history.id,
                    investigations.DeduceRequest(clue_ids=clock.deductions[2].requires), db)
                assert answer['hit']
                answer = await investigations.submit_theory(history.id, SubmitTheoryRequest(content='',
                    suspect_id='ck_lin', claim_evidence={c.id: ['ck_c17'] for c in clock.solution.verdict_claims}), db)
                assert not answer['case_solved']
            reload_store = CaseService()
            reload_store.cases_dir = store.cases_dir
            restored = await reload_store.get_case(clock.id)
            async with sessions() as db:
                saved = await InvestigationService().get(db, inv)
                unsolved = await InvestigationService().get(db, history.id)
            assert saved.outcome.solved and len(saved.theories) == 3
            assert len(saved.discovered_clue_ids) == 12 < len(clock.clues)
            assert not {'ck_c01', 'ck_c02', 'ck_c03', 'ck_c10', 'ck_c12', 'ck_c14'} & set(saved.discovered_clue_ids)
            assert unsolved.outcome is None and unsolved.phase != 'case_closed'
            assert unsolved.theories[-1].case_solved is False
            assert restored.deductions[1].evidence_basis == clock.deductions[1].evidence_basis
            view = player_case(restored, saved)
            assert view['questionings'][0]['completed']
            assert len(view['timeline']) == len(clock.timeline)
            assert 'evidence_sets' not in json.dumps(view)
        finally:
            await engine.dispose()
    asyncio.run(play())
