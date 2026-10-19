import asyncio
import json

import pytest

from src.models.schemas import HintRequest
from src.routes import investigations
from tests.test_deduction_routes import deduction_case, deduce, make_db  # noqa: F401


def test_repeated_combination_identifies_only_its_already_known_result(deduction_case):
    db = make_db("clue-1", "clue-2")
    first = deduce(db, "clue-1", "clue-2")
    again = deduce(db, "clue-2", "clue-1")
    assert first["hit"] and not again["hit"]
    assert again["already_discovered"] is True
    assert again["deduction_id"] == first["deduction_id"]
    assert "回看" in again["message"]
    assert json.loads(db.record.discovered_clue_ids).count("inference") == 1


def test_known_combination_can_unlock_another_result_before_entering_replay(deduction_case):
    deduction_case.deductions[1].requires = list(deduction_case.deductions[0].requires)
    db = make_db("clue-1", "clue-2")

    first = deduce(db, "clue-1", "clue-2")
    second = deduce(db, "clue-2", "clue-1")

    assert first["hit"] is True
    assert first["clue"]["id"] == "inference"
    assert second["hit"] is True
    assert second["clue"]["id"] == "core"
    assert json.loads(db.record.discovered_clue_ids).count("core") == 1

    replay = deduce(db, "clue-1", "clue-2")
    assert replay["hit"] is False
    assert replay["already_discovered"] is True
    assert replay["deduction_id"] in {first["deduction_id"], second["deduction_id"]}


@pytest.mark.parametrize("known", [[], ["clue-1"], ["clue-1", "clue-2", "inference"]])
def test_hints_are_actionable_offline_and_do_not_disclose_hidden_results(monkeypatch, deduction_case, known):
    for clue in deduction_case.clues:
        if clue.tier >= 2:
            clue.title = f"未公开的结论标题-{clue.id}"
    class NoModel:
        def __init__(self): raise AssertionError("hints must work offline")
    monkeypatch.setattr(investigations, "InvestigationAgent", NoModel)
    db = make_db(*known)
    for _ in range(3):
        response = asyncio.run(investigations.request_hint("inv-1", HintRequest(), db))
        assert response["hint"]
        assert any(action in response["hint"] for action in ["打开", "阅读", "核对", "线索墙"])
        hidden = [clue for clue in deduction_case.clues if clue.id not in known and clue.tier >= 2]
        assert all(clue.title not in response["hint"] for clue in hidden)
        assert all(chain.id not in response["hint"] for chain in deduction_case.deductions)
    assert db.record.hint_count == 3
    assert db.record.reasoning_deadline is None
