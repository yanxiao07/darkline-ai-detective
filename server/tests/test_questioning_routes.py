import asyncio
import json

import pytest
from fastapi import HTTPException

from src.models.case import Clue, Questioning, SiteType
from src.routes import cases, investigations
from src.domain.case_validator import CaseValidationError, validate_case
from tests.test_case_validator import make_case
from tests.test_deduction_routes import make_db


@pytest.fixture
def questioning_case(monkeypatch):
    case = make_case()
    case.clues.append(Clue(id="testimony", title="补充证词", description="改变了离开时间", site_type=SiteType.EMAIL, tier=2))
    case.questionings = [Questioning(id="q-1", title="离开时间", speaker="Lin Mei", site_type=SiteType.EMAIL,
        statement="我提前离开了。", requires=["clue-1", "clue-2"], result_clue_id="testimony", response="SECRET_RESPONSE")]
    async def load(case_id):
        return case if case_id == case.id else None
    monkeypatch.setattr(cases.case_service, "get_case", load)
    return case


def question(db, *ids):
    return asyncio.run(investigations.question_witness("inv-1", "q-1", investigations.QuestioningRequest(clue_ids=list(ids)), db))


def test_unavailable_speaker_cannot_be_interrogated_through_legacy_endpoint(questioning_case):
    questioning_case.characters[0].dialogue_status = 'deceased'
    db = make_db('clue-1', 'clue-2')
    with pytest.raises(HTTPException) as exc:
        question(db, 'clue-1', 'clue-2')
    assert exc.value.status_code == 409
    assert 'testimony' not in json.loads(db.record.discovered_clue_ids)


def test_hidden_recipe_and_response_until_evidence_succeeds(questioning_case):
    preview = asyncio.run(cases.get_case(questioning_case.id))
    assert "SECRET_RESPONSE" not in json.dumps(preview)
    assert "requires" not in preview["questionings"][0]
    assert not preview["questionings"][0]["completed"]
    db = make_db("clue-1", "clue-2")
    result = question(db, "clue-2", "clue-1")
    assert result["hit"] and result["response"] == "SECRET_RESPONSE"
    assert "is_red_herring" not in result["clue"]
    assert question(db, "clue-1", "clue-2")["hit"]
    assert json.loads(db.record.discovered_clue_ids).count("testimony") == 1
    visible = asyncio.run(cases.get_case(questioning_case.id, "inv-1", db))
    assert visible["questionings"][0]["completed"]
    assert visible["questionings"][0]["response"] == "SECRET_RESPONSE"


@pytest.mark.parametrize("ids", [("clue-1",), ("clue-1", "clue-1"), ("clue-1", "clue-3"), ("clue-1", "missing"), ("clue-1", "clue-2", "clue-3")])
def test_wrong_evidence_cannot_unlock_or_leak(questioning_case, ids):
    db = make_db("clue-1", "clue-2", "clue-3")
    result = question(db, *ids)
    assert not result["hit"]
    assert "SECRET_RESPONSE" not in json.dumps(result)
    assert "testimony" not in json.loads(db.record.discovered_clue_ids)


def test_direct_discovery_cannot_unlock(questioning_case):
    db = make_db("clue-1", "clue-2")
    with pytest.raises(HTTPException) as exc:
        asyncio.run(investigations.discover_clue("inv-1", "testimony", db))
    assert exc.value.status_code == 409


def test_guessed_ids_and_closed_investigation_cannot_unlock(questioning_case):
    db = make_db("clue-1")
    assert not question(db, "clue-1", "clue-2")["hit"]
    assert "testimony" not in json.loads(db.record.discovered_clue_ids)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(investigations.question_witness("inv-1", "unknown", investigations.QuestioningRequest(), db))
    assert exc.value.status_code == 404
    db.record.phase = "case_closed"
    with pytest.raises(HTTPException) as exc:
        question(db, "clue-1", "clue-2")
    assert exc.value.status_code == 409


def test_validator_requires_reachable_and_valid_questioning(questioning_case):
    assert validate_case(questioning_case) == []
    questioning_case.questionings[0].requires = ["testimony", "clue-1"]
    with pytest.raises(CaseValidationError, match="unreachable"):
        validate_case(questioning_case)
    questioning_case.questionings[0].requires = ["clue-1", "clue-1"]
    with pytest.raises(CaseValidationError, match="distinct"):
        validate_case(questioning_case)
