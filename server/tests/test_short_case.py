import asyncio
import json
from pathlib import Path

import pytest
from fastapi import HTTPException

from src.domain.case_validator import validate_case
from src.domain.player_visibility import player_case
from src.models.case import Case
from src.models.investigation import InvestigationProgress
from src.models.schemas import SubmitTheoryRequest
from src.routes import investigations
from tests.test_investigation_service import FakeDb, make_record

SHORT_PATH = Path(__file__).parents[1] / 'seed/cases/short_001.json'


@pytest.fixture
def short_case(monkeypatch):
    case = Case.model_validate_json(SHORT_PATH.read_text(encoding='utf-8'))
    async def load(_): return case
    class NoModel:
        def __init__(self): raise AssertionError('fixed short case must work without models')
    monkeypatch.setattr(investigations.case_service, 'get_case', load)
    monkeypatch.setattr(investigations, 'InvestigationAgent', NoModel)
    return case


def test_fixed_case_has_two_testable_hypotheses_and_sourced_time_facts(short_case):
    assert validate_case(short_case) == []
    assert not short_case.is_tutorial
    assert len([person for person in short_case.characters if person.role_in_case.value == 'suspect']) >= 2
    assert all(event.source_clue_id in {clue.id for clue in short_case.clues}
               for event in short_case.timeline if event.source_clue_id)
    assert any(clue.tier >= 2 and clue.id in question.requires
               for clue in short_case.clues for question in short_case.questionings)
    preview = player_case(short_case)
    assert preview['timeline'] == []
    assert 'evidence_sets' not in json.dumps(preview)
    known = InvestigationProgress(case_id=short_case.id, discovered_clue_ids=['short_clue_03'])
    assert not any(event['timestamp'].endswith('18:20') for event in player_case(short_case, known)['timeline'])
    known.discovered_clue_ids.append('short_clue_09')
    assert any(event['timestamp'].endswith('18:20') for event in player_case(short_case, known)['timeline'])


def test_clock_and_occupancy_records_actually_establish_the_handover_window(short_case):
    records = {clue.id: clue for clue in short_case.clues}
    handover = records['short_clue_03'].description
    occupancy = records['short_clue_04'].description
    assert '交接扫码' in handover and '不能补录' in handover
    assert '录像' in occupancy and '只有陈默在场' in occupancy
    for number in [3, 4]:
        clue = records[f'short_clue_{number:02}']
        raw = next(block.raw_content for site in short_case.sites for block in site.content_blocks
                   if clue.id in block.linked_clue_ids)
        assert clue.description == raw


@pytest.mark.parametrize('path', ['serial_records', 'revised_testimony'])
def test_two_orders_and_evidence_paths_can_close_without_collecting_everything(short_case, path):
    async def play():
        record = make_record()
        record.case_id = short_case.id
        db = FakeDb(record)
        order = [1, 2, 3, 4, 5, 6, 7] if path == 'serial_records' else [7, 6, 5, 4, 3, 2]
        for number in order:
            await investigations.discover_clue('inv-1', f'short_clue_{number:02}', db, analyze=False)
        for pair in [(2, 3), (9, 4)]:
            result = await investigations.deduce_clues('inv-1', investigations.DeduceRequest(
                clue_ids=[f'short_clue_{number:02}' for number in pair]), db)
            assert result['hit']
        if path == 'serial_records':
            result = await investigations.deduce_clues('inv-1', investigations.DeduceRequest(
                clue_ids=['short_clue_05', 'short_clue_07']), db)
            assert result['hit']
            evidence = {'identity': ['short_clue_12'], 'opportunity': ['short_clue_10'],
                        'result': ['short_clue_06', 'short_clue_07']}
        else:
            result = await investigations.question_witness('inv-1', 'short_question_01', investigations.QuestioningRequest(
                clue_ids=['short_clue_10', 'short_clue_06']), db)
            assert result['hit'] and result['clue']['id'] == 'short_clue_11'
            evidence = {'identity': ['short_clue_05', 'short_clue_07'], 'opportunity': ['short_clue_09', 'short_clue_04'],
                        'result': ['short_clue_06', 'short_clue_11']}
        wrong = await investigations.submit_theory('inv-1', SubmitTheoryRequest(
            content='先核对林岚的假设。', suspect_id='short_char_lin', claim_evidence=evidence), db)
        assert not wrong['case_solved']
        right = await investigations.submit_theory('inv-1', SubmitTheoryRequest(
            content='校时、门禁和物品编号相互印证。', suspect_id='short_char_chen', claim_evidence=evidence), db)
        assert right['case_solved'] and record.phase == 'case_closed'
        assert len(json.loads(record.discovered_clue_ids)) < len(short_case.clues)
        assert len(right['timeline']) == len(short_case.timeline)
    asyncio.run(play())


def test_unrecorded_inferences_cannot_be_used_to_question_or_close(short_case):
    async def play():
        record = make_record()
        record.case_id = short_case.id
        db = FakeDb(record)
        answer = await investigations.question_witness('inv-1', 'short_question_01', investigations.QuestioningRequest(
            clue_ids=['short_clue_10', 'short_clue_06']), db)
        assert not answer['hit']
        with pytest.raises(HTTPException) as error:
            await investigations.submit_theory('inv-1', SubmitTheoryRequest(
                content='', suspect_id='short_char_chen', claim_evidence={'identity': ['short_clue_12']}), db)
        assert error.value.status_code == 422
        assert json.loads(record.theories_json) == []
    asyncio.run(play())


def test_review_uses_only_recorded_sources_and_is_hidden_until_solved():
    from pathlib import Path
    from src.domain.player_visibility import player_case
    from src.models.case import Case
    from src.models.investigation import CaseOutcome, InvestigationPhase, InvestigationProgress

    path = Path(__file__).resolve().parents[1] / 'seed/cases/short_001.json'
    case = Case.model_validate_json(path.read_bytes())
    sources = ['short_clue_02', 'short_clue_03', 'short_clue_04']
    open_case = InvestigationProgress(case_id=case.id, discovered_clue_ids=sources)
    assert 'review' not in player_case(case, open_case)
    closed = open_case.model_copy(update={
        'phase': InvestigationPhase.CASE_CLOSED, 'outcome': CaseOutcome(solved=True),
    })
    [refutation] = player_case(case, closed)['review']['refutations']
    assert [source['clue_id'] for source in refutation['sources']] == sources
    for source in refutation['sources']:
        clue = next(clue for clue in case.clues if clue.id == source['clue_id'])
        assert source['excerpt'] in clue.description
    closed.discovered_clue_ids = sources[1:]
    assert player_case(case, closed)['review']['refutations'] == []
