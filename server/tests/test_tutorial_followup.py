import asyncio
import json
from pathlib import Path

import pytest

from src.domain.case_validator import validate_case
from src.models.case import Case
from src.routes import cases, investigations
from tests.test_deduction_routes import make_db


@pytest.fixture
def tutorial(monkeypatch):
    path = Path(__file__).parents[1] / 'data' / 'cases' / 'tutorial_001.json'
    case = Case.model_validate_json(path.read_text(encoding='utf-8'))

    async def load(case_id):
        return case if case_id == case.id else None

    monkeypatch.setattr(cases.case_service, 'get_case', load)
    return case


def test_inferred_evidence_unlocks_financial_followup_without_rewriting_other_progress(tutorial):
    followup = next((q for q in tutorial.questionings if q.id == 'tut_question_02'), None)
    assert followup is not None, 'The tutorial needs a follow-up using an unlocked inference.'
    assert validate_case(tutorial) == []
    db = make_db('tut_clue_04', 'tut_clue_05', 'tut_clue_06', 'tut_clue_11')
    db.record.case_id = tutorial.id

    def question(*ids):
        return asyncio.run(investigations.question_witness('inv-1', followup.id,
            investigations.QuestioningRequest(clue_ids=list(ids)), db))

    assert not question('tut_clue_09', 'tut_clue_06')['hit']
    assert not question('tut_clue_04', 'tut_clue_06')['hit']
    assert 'tut_clue_12' not in json.loads(db.record.discovered_clue_ids)
    preview = asyncio.run(cases.get_case(tutorial.id, 'inv-1', db))
    assert followup.response not in json.dumps(preview, ensure_ascii=False)
    assert 'tut_clue_12' not in {clue['id'] for clue in preview['clues']}

    first = asyncio.run(investigations.deduce_clues('inv-1', investigations.DeduceRequest(
        clue_ids=['tut_clue_04', 'tut_clue_05']), db))
    assert first['hit']
    result = question('tut_clue_06', 'tut_clue_09')
    assert result['hit'] and result['clue']['id'] == 'tut_clue_12'
    assert result['response'] == followup.response
    assert question('tut_clue_09', 'tut_clue_06')['hit']
    discovered = json.loads(db.record.discovered_clue_ids)
    assert discovered.count('tut_clue_12') == 1
    assert 'tut_clue_11' in discovered

    visible = asyncio.run(cases.get_case(tutorial.id, 'inv-1', db))
    assert all(item['completed'] for item in visible['questionings'])
    assert next(item for item in visible['questionings'] if item['id'] == followup.id)['response'] == followup.response
    second = asyncio.run(investigations.deduce_clues('inv-1', investigations.DeduceRequest(
        clue_ids=['tut_clue_09', 'tut_clue_06']), db))
    assert second['hit'] and second['clue']['id'] == 'tut_clue_10'
