import asyncio
import json

import pytest
from fastapi import HTTPException

from src.models.case import Clue, Deduction, SiteType
from src.routes import cases, investigations
from tests.test_case_validator import make_case
from tests.test_investigation_service import FakeDb, make_record


@pytest.fixture
def deduction_case(monkeypatch):
    case = make_case()
    case.clues.extend([
        Clue(id="inference", title="机会", description="现场与时间吻合", site_type=SiteType.EMAIL, tier=2),
        Clue(id="core", title="闭环", description="机会与结果吻合", site_type=SiteType.EMAIL, tier=3),
    ])
    case.deductions = [
        Deduction(id="chain-1", requires=["clue-1", "clue-2"], result_clue_id="inference", insight="第一层判断"),
        Deduction(id="chain-2", requires=["inference", "clue-3"], result_clue_id="core", insight="第二层判断"),
    ]

    async def load_case(case_id):
        return case if case_id == case.id else None

    monkeypatch.setattr(cases.case_service, "get_case", load_case)
    return case


def make_db(*ids):
    record = make_record()
    record.discovered_clue_ids = json.dumps(list(ids))
    return FakeDb(record)


def deduce(db, *ids):
    return asyncio.run(investigations.deduce_clues("inv-1", investigations.DeduceRequest(clue_ids=list(ids)), db))


def test_two_levels_unlock_once_and_survive_reload(deduction_case):
    db = make_db("clue-1", "clue-2", "clue-3")
    first = deduce(db, "clue-2", "clue-1")
    assert first["hit"] and first["clue"]["tier"] == 2
    assert first["requires"] == ["clue-1", "clue-2"]
    assert not deduce(db, "clue-1", "clue-2")["hit"]
    second = deduce(db, "inference", "clue-3")
    assert second["hit"] and second["clue"]["tier"] == 3
    assert json.loads(db.record.discovered_clue_ids).count("core") == 1
    visible = asyncio.run(cases.get_case(deduction_case.id, "inv-1", db))
    assert len(visible["deductions"]) == 2
    assert visible["deductions"][1]["insight"] == "第二层判断"


@pytest.mark.parametrize("ids", [
    ("clue-1", "clue-2", "clue-3"),
    ("clue-1", "clue-2", "clue-3", "clue-4"),
    ("clue-1", "clue-2", "not-discovered"),
    ("clue-1", "clue-2", "clue-2"),
    ("inference", "clue-3"),
])
def test_invalid_or_inexact_combinations_do_not_unlock(deduction_case, ids):
    db = make_db("clue-1", "clue-2", "clue-3", "clue-4")
    assert not deduce(db, *ids)["hit"]
    assert "inference" not in json.loads(db.record.discovered_clue_ids)


def test_archived_investigation_rejects_deduction(deduction_case):
    db = make_db("clue-1", "clue-2")
    db.record.phase = "case_closed"
    with pytest.raises(HTTPException) as exc:
        deduce(db, "clue-1", "clue-2")
    assert exc.value.status_code == 409


def test_site_discovery_cannot_bypass_deduction(deduction_case):
    db = make_db("clue-1", "clue-2")
    with pytest.raises(HTTPException) as exc:
        asyncio.run(investigations.discover_clue("inv-1", "core", db))
    assert exc.value.status_code == 409
    assert "core" not in json.loads(db.record.discovered_clue_ids)


def test_preview_does_not_reveal_inference_clues_or_recipes(deduction_case):
    visible = asyncio.run(cases.get_case(deduction_case.id))
    assert len(visible["clues"]) == 6
    assert visible["deductions"] == []
    assert visible["deduction_count"] == 2
    assert visible["total_clues"] == 8
    assert "solution" not in visible


def test_investigation_reveals_only_unlocked_chain(deduction_case):
    db = make_db("clue-1", "clue-2", "inference")
    visible = asyncio.run(cases.get_case(deduction_case.id, "inv-1", db))
    assert {c["id"] for c in visible["clues"]} == {"inference", *[f"clue-{i}" for i in range(1, 7)]}
    assert [d["id"] for d in visible["deductions"]] == ["chain-1"]


def test_investigation_from_another_case_cannot_reveal_chain(deduction_case):
    db = make_db("inference")
    db.record.case_id = "other-case"
    with pytest.raises(HTTPException) as exc:
        asyncio.run(cases.get_case(deduction_case.id, "inv-1", db))
    assert exc.value.status_code == 404
