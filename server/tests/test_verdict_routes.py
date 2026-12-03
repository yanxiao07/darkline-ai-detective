import asyncio
import json

import pytest
from fastapi import HTTPException

from src.models.schemas import SubmitTheoryRequest
from src.routes import investigations
from tests.test_investigation_service import FakeDb, make_record
from tests.test_tutorial_case import load_tutorial


@pytest.fixture
def local_case(monkeypatch):
    case = load_tutorial()
    async def get_case(_): return case
    monkeypatch.setattr(investigations.case_service, "get_case", get_case)
    class UnavailableAgent:
        def __init__(self): raise AssertionError("local verdict must never construct a model agent")
    monkeypatch.setattr(investigations, "InvestigationAgent", UnavailableAgent)
    return case


def database(*ids):
    record = make_record()
    record.case_id = "tutorial_001"
    record.discovered_clue_ids = json.dumps(list(ids))
    return FakeDb(record)


def submit(db, case, evidence, **overrides):
    person = next(c.id for c in case.characters if c.name == "张伟")
    return asyncio.run(investigations.submit_theory("inv-1", SubmitTheoryRequest(
        content="我依据现场、聊天与银行记录提交判断。", suspect_id=overrides.get("suspect_id", person),
        claim_evidence=evidence, elapsed_seconds=123), db))


@pytest.mark.parametrize("evidence", [
    {"identity": ["tut_clue_03"], "opportunity": ["tut_clue_09"], "result": ["tut_clue_10"]},
    {"identity": ["tut_clue_08"], "opportunity": ["tut_clue_04", "tut_clue_05"], "result": ["tut_clue_06", "tut_clue_12"]},
])
def test_local_verdict_accepts_alternatives_and_saves_review_snapshot_without_model(local_case, evidence):
    db = database(*(clue.id for clue in local_case.clues))
    result = submit(db, local_case, evidence)
    assert result["case_solved"] is True
    assert result["verdict_mode"] == "local"
    assert result["score"] == 10
    assert db.record.phase == "case_closed"
    public_fields = {'id', 'timestamp', 'description', 'confirmed', 'source_clue_id'}
    assert result["timeline"] == [event.model_dump(include=public_fields) for event in local_case.timeline]
    saved = json.loads(db.record.theories_json)[0]
    assert saved["claim_evidence"] == evidence
    assert saved["case_solved"] is True
    assert all(claim["satisfied"] for claim in saved["claim_feedback"])
    assert "evidence_sets" not in json.dumps(result)


def test_correct_name_with_missing_evidence_cannot_close_or_reveal_timeline(local_case):
    db = database("tut_clue_03")
    result = submit(db, local_case, {"identity": ["tut_clue_03"]})
    assert result["case_solved"] is False and result["score"] < 7
    assert db.record.phase == "theory_building"
    assert "timeline" not in result
    assert [c["id"] for c in result["claim_feedback"] if not c["satisfied"]] == ["opportunity", "result"]
    assert "tut_clue_09" not in json.dumps(result)


def test_empty_evidence_does_not_turn_scores_into_an_identity_oracle(local_case):
    results = [submit(database(), local_case, {}, suspect_id=person.id) for person in local_case.characters]
    assert len({result["score"] for result in results}) == 1
    assert len({result["ai_evaluation"] for result in results}) == 1


def test_wrong_identity_cannot_close_even_with_all_evidence(local_case):
    db = database(*(clue.id for clue in local_case.clues))
    evidence = {rule.id: rule.evidence_sets[0] for rule in local_case.solution.verdict_claims}
    person = next(c.id for c in local_case.characters if c.name != "张伟")
    assert submit(db, local_case, evidence, suspect_id=person)["case_solved"] is False


@pytest.mark.parametrize("evidence", [
    {"identity": ["tut_clue_03"]}, {"unknown": []},
    {"identity": ["tut_clue_04", "tut_clue_04"]},
    {"identity": ["tut_clue_01", "tut_clue_02", "tut_clue_04", "tut_clue_05"]},
])
def test_unknown_undiscovered_duplicate_and_excess_evidence_is_rejected_without_saving(local_case, evidence):
    db = database("tut_clue_01", "tut_clue_02", "tut_clue_04", "tut_clue_05")
    with pytest.raises(HTTPException) as error: submit(db, local_case, evidence)
    assert error.value.status_code == 422
    assert json.loads(db.record.theories_json) == []


def test_text_only_request_cannot_bypass_local_rules(local_case):
    db = database()
    with pytest.raises(HTTPException) as error:
        asyncio.run(investigations.submit_theory("inv-1", SubmitTheoryRequest(content="张伟"), db))
    assert error.value.status_code == 422


def test_archived_verdict_is_write_protected(local_case):
    db = database()
    db.record.phase = "case_closed"
    with pytest.raises(HTTPException) as error: submit(db, local_case, {})
    assert error.value.status_code == 409


def test_closed_review_separates_matched_and_extra_evidence(local_case):
    evidence = {"identity": ["tut_clue_03", "tut_clue_04"], "opportunity": ["tut_clue_09"],
                "result": ["tut_clue_10"]}
    db = database(*(clue.id for clue in local_case.clues))
    result = submit(db, local_case, evidence)
    assert result["case_solved"]
    saved = json.loads(db.record.theories_json)[0]
    assert saved["claim_evidence"] == evidence
    identity = next(item for item in saved["claim_feedback"] if item["id"] == "identity")
    assert identity["matched_sets"] == [["tut_clue_03"]]
