"""An authored proof benchmark, never an auto-published seed or a model sample."""
import asyncio
import json
from pathlib import Path

import pytest
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from src.db.models import Base
from src.domain.case_validator import CaseValidationError, validate_case
from src.domain.player_visibility import player_case
from src.domain.verdict import evaluate_verdict
from src.models.case import Case
from src.models.schemas import SubmitTheoryRequest
from src.routes import investigations
from src.services.case_memory_service import CaseMemoryService
from src.services.case_quality import evaluate_case_bytes
from src.services.case_service import CaseService
from src.services.investigation_service import InvestigationService


CANDIDATE = Path(__file__).parents[1] / 'authoring/candidates/hanjiang-proof-v1.json'


@pytest.fixture
def hanjiang():
    return Case.model_validate_json(CANDIDATE.read_bytes())


def test_candidate_meets_current_generation_contract_without_publishing(hanjiang):
    assert hanjiang.status == 'draft'
    assert hanjiang.id == 'author-hanjiang-proof-v1'
    assert validate_case(hanjiang, generated=True) == []
    report = evaluate_case_bytes(CANDIDATE.read_bytes(), profile='generated')
    assert report['deterministic_passed'], report
    assert report['quality_approved'] is False
    assert report['evidence']['source_unverified_rule_ids'] == []
    assert len(report['evidence']['covered_rule_ids']) == 4
    assert not (CANDIDATE.parents[2] / 'seed/cases' / CANDIDATE.name).exists()


def test_private_proofs_and_answers_are_not_visible_before_investigation(hanjiang):
    visible = json.dumps(player_case(hanjiang), ensure_ascii=False)
    assert 'evidence_basis' not in visible and 'evidence_sets' not in visible
    assert hanjiang.questionings[0].response not in visible
    assert player_case(hanjiang)['timeline'] == []


@pytest.mark.parametrize('defect', ['wrong_site', 'empty_body', 'unrelated_body'])
def test_strict_publication_requires_readable_sources_even_for_unquoted_base_clues(hanjiang, defect):
    # This clue is not quoted by a rule, so evidence_basis alone cannot guard it.
    if defect == 'wrong_site':
        hanjiang.clues[0].site_type = type(hanjiang.clues[0].site_type)('police_db')
    elif defect == 'empty_body':
        hanjiang.sites[0].content_blocks[0].raw_content = '  '
    else:
        hanjiang.sites[0].content_blocks[0].raw_content = 'Unrelated background text only.'
    with pytest.raises(CaseValidationError, match='readable source in matching site'):
        validate_case(hanjiang, generated=True)


def test_second_level_poisoning_proof_preserves_observed_addition_in_its_actual_input(hanjiang):
    judgment = next(c for c in hanjiang.clues if c.id == 'hj_c13')
    assert '07:56' in judgment.description and '放入' in judgment.description
    second = next(d for d in hanjiang.deductions if d.id == 'hj_d3')
    fact = next(f for f in second.evidence_basis.facts if f.clue_id == judgment.id)
    assert '07:56' in fact.excerpt and '放入' in fact.excerpt
    assert fact.excerpt in judgment.description


@pytest.mark.parametrize('alternative', [0, 1])
def test_each_complete_evidence_path_closes_and_each_missing_link_prevents_closure(hanjiang, alternative):
    claims = {claim.id: claim.evidence_sets[alternative] for claim in hanjiang.solution.verdict_claims}
    known = {clue.id for clue in hanjiang.clues}
    assert evaluate_verdict(hanjiang, '', 'hj_fang', claims, known).case_solved
    assert not evaluate_verdict(hanjiang, '', 'hj_son', claims, known).case_solved
    for claim_id, evidence in claims.items():
        for clue_id in evidence:
            incomplete = {key: list(value) for key, value in claims.items()}
            incomplete[claim_id].remove(clue_id)
            assert not evaluate_verdict(hanjiang, '', 'hj_fang', incomplete, known).case_solved


def test_email_forgery_and_debt_do_not_substitute_for_poisoning_proof(hanjiang):
    known = {clue.id for clue in hanjiang.clues}
    selected = {claim.id: ['hj_c12', 'hj_c08', 'hj_c01'] for claim in hanjiang.solution.verdict_claims}
    assert not evaluate_verdict(hanjiang, '邮件不可信所以她杀了人', 'hj_fang', selected, known).case_solved


@pytest.mark.parametrize('reverse', [False, True])
def test_real_sqlite_journey_and_reload_close_without_email_or_full_collection(hanjiang, tmp_path, monkeypatch, reverse):
    async def play():
        engine = create_async_engine(f'sqlite+aiosqlite:///{(tmp_path / "game.db").as_posix()}')
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        store = CaseService()
        store.cases_dir = tmp_path / 'cases'
        store.memory_service = CaseMemoryService(tmp_path)
        monkeypatch.setattr(investigations.case_service, 'get_case', store.get_case)
        class NoModel:
            def __init__(self):
                raise AssertionError('authored closure must never call a model')
        monkeypatch.setattr(investigations, 'InvestigationAgent', NoModel)
        try:
            async with engine.begin() as connection:
                await connection.run_sync(Base.metadata.create_all)
            async with sessions() as db:
                await store.save_case(db, hanjiang)
                progress = await InvestigationService().create(db, hanjiang.id, hanjiang.title, len(hanjiang.clues))
                inv = progress.id
                for n in ([9, 8, 7, 6, 5, 4] if reverse else [4, 5, 6, 7, 8, 9]):
                    await investigations.discover_clue(inv, f'hj_c{n:02}', db, analyze=False)
                early = await investigations.question_witness(inv, 'hj_q1',
                    investigations.QuestioningRequest(clue_ids=['hj_c13', 'hj_c05']), db)
                assert not early['hit']
                with pytest.raises(HTTPException) as error:
                    await investigations.submit_theory(inv, SubmitTheoryRequest(content='', suspect_id='hj_fang',
                        claim_evidence={'identity': ['hj_c13']}), db)
                assert error.value.status_code == 422
                for chain in hanjiang.deductions[1:]:
                    answer = await investigations.deduce_clues(inv, investigations.DeduceRequest(clue_ids=chain.requires), db)
                    assert answer['hit']
                answer = await investigations.question_witness(inv, 'hj_q1',
                    investigations.QuestioningRequest(clue_ids=['hj_c13', 'hj_c05']), db)
                assert answer['hit'] and '没看到' in answer['response']
                chosen = {claim.id: claim.evidence_sets[int(reverse)] for claim in hanjiang.solution.verdict_claims}
                for person, evidence, solved in [
                    ('hj_fang', {'identity': ['hj_c13']}, False),
                    ('hj_son', chosen, False), ('hj_fang', chosen, True),
                ]:
                    verdict = await investigations.submit_theory(inv, SubmitTheoryRequest(content='',
                        suspect_id=person, claim_evidence=evidence), db)
                    assert verdict['case_solved'] is solved
                    assert ('timeline' in verdict) is solved
            reloaded_store = CaseService()
            reloaded_store.cases_dir = store.cases_dir
            case = await reloaded_store.get_case(hanjiang.id)
            async with sessions() as db:
                restored = await InvestigationService().get(db, inv)
            assert restored.outcome.solved
            assert len(restored.theories) == 3
            assert len(restored.discovered_clue_ids) == 9 < len(case.clues)
            assert 'hj_c12' not in restored.discovered_clue_ids
            assert case.deductions[2].evidence_basis == hanjiang.deductions[2].evidence_basis
            view = player_case(case, restored)
            assert view['questionings'][0]['completed']
            assert len(view['timeline']) == len(case.timeline)
            assert 'evidence_sets' not in json.dumps(view)
        finally:
            await engine.dispose()
    asyncio.run(play())
