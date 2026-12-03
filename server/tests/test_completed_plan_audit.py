"""Independent checks of completed-plan contracts, using only in-memory cases."""
import asyncio
import json

import pytest
from fastapi import HTTPException

from src.agent.case_generator import CaseGenerator
from src.domain.case_validator import validate_case
from src.domain.player_visibility import player_case
from src.models.case import Clue, Deduction, SiteContentBlock, SiteType, TimelineEvent
from src.models.investigation import InvestigationProgress
from src.models.schemas import SubmitTheoryRequest
from src.routes import cases, investigations, sites
from tests.test_case_validator import make_case
from tests.test_investigation_service import FakeDb, make_record


def test_generation_preserves_an_explicit_time_fact_source_for_the_active_timeline():
    case = make_case()
    case.clues[0].description = "A bank receipt records a transfer at 12:00."
    generator = CaseGenerator.__new__(CaseGenerator)
    case.clues = generator._build_clues([clue.model_dump() for clue in case.clues])
    case.sites[0].content_blocks[0].linked_clue_ids = [clue.id for clue in case.clues]
    case.solution.key_clue_ids = [case.clues[0].id]
    case.timeline = generator._build_timeline([{
        "timestamp": "12:00", "description": "The receipt records a transfer.",
        "confirmed": True, "source_clue_id": case.clues[0].id,
    }])
    assert validate_case(case) == []
    progress = InvestigationProgress(case_id=case.id, discovered_clue_ids=[case.clues[0].id])

    visible = player_case(case, progress)["timeline"]

    assert len(visible) == 1
    assert visible[0]["source_clue_id"] == case.clues[0].id


def test_all_site_entry_points_keep_a_legacy_hidden_inference_private(monkeypatch):
    case = make_case()
    case.clues.append(Clue(id="private-inference", title="PRIVATE_RESULT_TITLE", description="PRIVATE_RESULT_TEXT",
                           tier=2, site_type=SiteType.EMAIL))
    case.deductions = [Deduction(id="PRIVATE_RECIPE", requires=["clue-1", "clue-2"],
                                result_clue_id="private-inference")]
    case.sites[0].content_blocks.append(SiteContentBlock(
        id="private-result-block", title="PRIVATE_RESULT_TITLE", raw_content="PRIVATE_RESULT_TEXT",
        linked_clue_ids=["private-inference"],
    ))

    async def load(case_id):
        return case if case_id == case.id else None

    monkeypatch.setattr(cases.case_service, "get_case", load)
    db = FakeDb(make_record())
    preview = asyncio.run(cases.get_case(case.id))
    source = asyncio.run(sites.get_site_content("inv-1", "email", db))
    search = asyncio.run(sites.search_site("inv-1", "email", "PRIVATE_RESULT", db))
    ordinary_block = asyncio.run(sites.get_site_block("inv-1", "email", "block-1", db))
    for result in [preview, source, search["results"], ordinary_block]:
        assert "PRIVATE_" not in json.dumps(result)
    with pytest.raises(HTTPException) as block_error:
        asyncio.run(sites.get_site_block("inv-1", "email", "private-result-block", db))
    assert block_error.value.status_code == 404
    with pytest.raises(HTTPException) as discovery_error:
        asyncio.run(investigations.discover_clue("inv-1", "private-inference", db, analyze=False))
    assert discovery_error.value.status_code == 409


def test_an_old_text_case_can_submit_and_reload_its_saved_verdict_without_new_fields(monkeypatch):
    case = make_case()

    async def load(_):
        return case

    class OfflineEvaluator:
        async def evaluate_theory(self, _case, content, _discovered):
            from src.models.investigation import Theory
            return Theory(content=content, score=8, ai_evaluation="Legacy verdict.")

    monkeypatch.setattr(cases.case_service, "get_case", load)
    monkeypatch.setattr(investigations, "InvestigationAgent", OfflineEvaluator)
    db = FakeDb(make_record())
    response = asyncio.run(investigations.submit_theory("inv-1", SubmitTheoryRequest(content="Legacy narrative."), db))
    restored = asyncio.run(investigations.get_investigation("inv-1", db))

    assert response["case_solved"] is True
    assert restored["phase"] == "case_closed"
    assert restored["outcome"]["solved"] is True
    assert restored["theories"][0]["content"] == "Legacy narrative."
    assert restored["theories"][0]["verdict_mode"] == "model"
    assert restored["theories"][0]["claim_evidence"] is None


def test_a_legacy_closed_theory_without_verdict_fields_remains_readable_and_unchanged():
    case = make_case()
    case.timeline = [TimelineEvent(timestamp="12:00", description="An archived author event.")]
    record = make_record()
    record.phase = "case_closed"
    record.theories_json = json.dumps([{
        "id": "old-theory", "content": "Original narrative.", "score": 8,
        "ai_evaluation": "Original evaluation.", "submitted_at": "2025-01-01T12:00:00",
    }])
    original_theories = record.theories_json
    db = FakeDb(record)

    progress = asyncio.run(investigations.investigation_service.get(db, record.id))
    projected = player_case(case, progress)

    assert progress.theories[0].score == 8
    assert progress.theories[0].case_solved is None
    public_fields = {'id', 'timestamp', 'description', 'confirmed', 'source_clue_id'}
    assert projected["timeline"] == [event.model_dump(include=public_fields) for event in case.timeline]
    assert projected["verdict"] == {"mode": "model", "claims": []}
    assert record.theories_json == original_theories
    assert record.outcome_json is None


@pytest.mark.parametrize("score", ["NaN", "inf", -1, 11, None, True])
def test_legacy_verdict_rejects_invalid_model_score(score):
    from src.agent.investigation_agent import InvestigationAgent
    agent = InvestigationAgent.__new__(InvestigationAgent)
    async def reply(*args):
        return json.dumps({"score": score})
    agent._agenerate = reply
    with pytest.raises(ValueError):
        asyncio.run(agent.evaluate_theory(make_case(), "旧案推理", []))
