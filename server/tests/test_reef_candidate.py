"""Independent author fiction: accounts and tide models cannot prove a disappearance."""
import json
import asyncio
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


CANDIDATE = Path(__file__).parents[1] / 'authoring/candidates/reef-proof-v1.json'


@pytest.fixture
def reef():
    return Case.model_validate_json(CANDIDATE.read_bytes())


def test_reef_is_an_unpublished_sourced_candidate_with_local_closure(reef):
    assert reef.id == 'author-reef-proof-v1' and reef.status == 'draft'
    assert validate_case(reef, generated=True) == []
    report = evaluate_case_bytes(CANDIDATE.read_bytes(), profile='generated', require_local_verdict=True)
    assert report['deterministic_passed'], report
    assert report['closure']['deterministic_ready']
    assert report['semantic_review'] == 'required' and not report['quality_approved']
    assert report['evidence']['source_unverified_rule_ids'] == []
    assert not (CANDIDATE.parents[2] / 'seed/cases' / CANDIDATE.name).exists()


def test_missing_person_and_private_proofs_remain_separate_from_public_records(reef):
    victim = next(p for p in reef.characters if p.id == 'rf_su')
    assert victim.dialogue_status == 'unavailable'
    assert contact_unavailable_reason(reef, victim)
    view = player_case(reef)
    encoded = json.dumps(view, ensure_ascii=False)
    assert 'evidence_basis' not in encoded and 'evidence_sets' not in encoded
    assert reef.questionings[0].response not in encoded
    assert view['timeline'] == []


@pytest.mark.parametrize('alternative', [0, 1])
def test_reef_accepts_both_paths_but_rejects_each_missing_link_and_wrong_person(reef, alternative):
    chosen = {c.id: c.evidence_sets[alternative] for c in reef.solution.verdict_claims}
    known = {c.id for c in reef.clues}
    assert evaluate_verdict(reef, '', 'rf_chen', chosen, known).case_solved
    assert not evaluate_verdict(reef, '', 'rf_zhou', chosen, known).case_solved
    for claim_id, ids in chosen.items():
        for clue_id in ids:
            incomplete = {key: list(value) for key, value in chosen.items()}
            incomplete[claim_id].remove(clue_id)
            assert not evaluate_verdict(reef, '', 'rf_chen', incomplete, known).case_solved


def test_tide_card_payment_and_file_attributes_do_not_prove_human_actions(reef):
    known = {c.id for c in reef.clues}
    for substitutes in [['rf_c01', 'rf_c02', 'rf_c03'], ['rf_c04', 'rf_c05']]:
        selected = {c.id: substitutes for c in reef.solution.verdict_claims}
        assert not evaluate_verdict(reef, '刷卡、付款和模型不能确认本人行为', 'rf_chen', selected, known).case_solved


def test_unknown_inferences_cannot_be_submitted_as_if_already_discovered(reef):
    chosen = {c.id: c.evidence_sets[0] for c in reef.solution.verdict_claims}
    with pytest.raises(ValueError, match='已记录证据'):
        evaluate_verdict(reef, '', 'rf_chen', chosen, {c.id for c in reef.clues if c.tier < 2})


def test_warehouse_to_lab_journey_allows_the_measured_travel_time(reef):
    record = next(c.description for c in reef.clues if c.id == 'rf_c07')
    departure = re.search(r'(\d{2}):(\d{2})只有P1驾车离开', record)
    arrival = re.search(r'(\d{2}):(\d{2})他在B301', record)
    measured = re.search(r'仓库至B301实测车程(\d+)分钟', record)
    assert departure and arrival and measured
    minutes = lambda match: int(match[1]) * 60 + int(match[2])
    assert minutes(arrival) - minutes(departure) >= int(measured[1])


@pytest.mark.parametrize('reverse', [False, True])
def test_real_sqlite_reef_journey_and_reload_without_tides_or_payments(reef, tmp_path, monkeypatch, reverse):
    async def play():
        engine = create_async_engine(f'sqlite+aiosqlite:///{(tmp_path / "game.db").as_posix()}')
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        store = CaseService()
        store.cases_dir = tmp_path / 'cases'
        store.memory_service = CaseMemoryService(tmp_path)
        monkeypatch.setattr(investigations.case_service, 'get_case', store.get_case)

        class NoModel:
            def __init__(self):
                raise AssertionError('authored investigation must not request a model')

        monkeypatch.setattr(investigations, 'InvestigationAgent', NoModel)
        try:
            async with engine.begin() as connection:
                await connection.run_sync(Base.metadata.create_all)
            async with sessions() as db:
                await store.save_case(db, reef)
                progress = await InvestigationService().create(db, reef.id, reef.title, len(reef.clues))
                inv = progress.id
                for n in (range(12, 5, -1) if reverse else range(6, 13)):
                    await investigations.discover_clue(inv, f'rf_c{n:02}', db, analyze=False)
                with pytest.raises(HTTPException) as error:
                    await investigations.discover_clue(inv, 'rf_c14', db, analyze=False)
                assert error.value.status_code == 409
                early = await investigations.question_witness(inv, 'rf_q1',
                    investigations.QuestioningRequest(clue_ids=['rf_c13', 'rf_c10']), db)
                assert not early['hit']
                for deduction in reef.deductions:
                    result = await investigations.deduce_clues(inv,
                        investigations.DeduceRequest(clue_ids=deduction.requires), db)
                    assert result['hit']
                answer = await investigations.question_witness(inv, 'rf_q1',
                    investigations.QuestioningRequest(clue_ids=['rf_c13', 'rf_c10']), db)
                assert answer['hit'] and '本人办理的交接' in answer['response']
                selected = {c.id: c.evidence_sets[int(reverse)] for c in reef.solution.verdict_claims}
                for person, evidence, solved in [
                    ('rf_chen', {'identity': ['rf_c13']}, False),
                    ('rf_zhao', selected, False), ('rf_chen', selected, True),
                ]:
                    result = await investigations.submit_theory(inv, SubmitTheoryRequest(
                        content='', suspect_id=person, claim_evidence=evidence), db)
                    assert result['case_solved'] is solved
            restored_store = CaseService()
            restored_store.cases_dir = store.cases_dir
            restored = await restored_store.get_case(reef.id)
            async with sessions() as db:
                saved = await InvestigationService().get(db, inv)
            assert saved.outcome.solved and len(saved.theories) == 3
            assert len(saved.discovered_clue_ids) == 11 < len(reef.clues)
            assert not {'rf_c01', 'rf_c02', 'rf_c03', 'rf_c04', 'rf_c05'} & set(saved.discovered_clue_ids)
            assert restored.deductions[2].evidence_basis == reef.deductions[2].evidence_basis
            view = player_case(restored, saved)
            assert view['questionings'][0]['completed']
            assert len(view['timeline']) == len(reef.timeline)
            assert 'evidence_sets' not in json.dumps(view)
        finally:
            await engine.dispose()
    asyncio.run(play())
