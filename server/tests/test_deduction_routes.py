import asyncio
import json

import pytest
from fastapi import HTTPException

from src.models.case import Clue, Deduction, SiteContentBlock, SiteType
from src.routes import cases, investigations, sites
from src.domain.case_validator import CaseValidationError, validate_case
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


def test_relation_choice_must_match_authored_rule_without_revealing_answer(deduction_case):
    deduction_case.deductions[0] = Deduction(
        id="chain-1", requires=["clue-1", "clue-2"], result_clue_id="inference",
        insight="第一层判断", relation="contradicts",
    )
    db = make_db("clue-1", "clue-2")
    wrong = asyncio.run(investigations.deduce_clues("inv-1", investigations.DeduceRequest(
        clue_ids=["clue-1", "clue-2"], relation="supports"), db))
    assert not wrong["hit"]
    assert "inference" not in json.loads(db.record.discovered_clue_ids)
    assert "contradicts" not in json.dumps(wrong)
    right = asyncio.run(investigations.deduce_clues("inv-1", investigations.DeduceRequest(
        clue_ids=["clue-1", "clue-2"], relation="contradicts"), db))
    assert right["hit"] and right["relation"] == "contradicts"


def test_legacy_chain_accepts_player_relation_without_claiming_validation(deduction_case):
    result = asyncio.run(investigations.deduce_clues("inv-1", investigations.DeduceRequest(
        clue_ids=["clue-1", "clue-2"], relation="explains"), make_db("clue-1", "clue-2")))
    assert result["hit"] and result["relation"] is None


@pytest.mark.parametrize('reverse', [False, True])
def test_relation_selects_the_matching_rule_independently_of_author_order(deduction_case, reverse):
    first, second = deduction_case.deductions
    first.relation = 'supports'
    second.relation = 'explains'
    second.requires = list(first.requires)
    if reverse:
        deduction_case.deductions.reverse()
    result = asyncio.run(investigations.deduce_clues('inv-1', investigations.DeduceRequest(
        clue_ids=['clue-1', 'clue-2'], relation='explains'), make_db('clue-1', 'clue-2')))
    assert result['hit'] and result['clue']['id'] == 'core'


def test_wrong_relation_cannot_replay_a_known_but_different_relationship(deduction_case):
    deduction_case.deductions[0].relation = 'contradicts'
    result = asyncio.run(investigations.deduce_clues('inv-1', investigations.DeduceRequest(
        clue_ids=['clue-1', 'clue-2'], relation='supports'), make_db('clue-1', 'clue-2', 'inference')))
    assert not result.get('already_discovered')
    assert 'deduction_id' not in result


def test_corrupt_old_recipe_cannot_unlock_a_base_record(deduction_case):
    deduction_case.deductions[0].result_clue_id = 'clue-3'
    db = make_db('clue-1', 'clue-2')
    result = deduce(db, 'clue-1', 'clue-2')
    assert not result['hit']
    assert 'clue-3' not in json.loads(db.record.discovered_clue_ids)


@pytest.mark.parametrize('operation', ['discover', 'deduce', 'question'])
def test_admitted_request_cannot_add_evidence_after_concurrent_closure(deduction_case, monkeypatch, operation):
    from src.models.case import Questioning
    db = make_db('clue-1', 'clue-2')
    before = db.record.discovered_clue_ids
    deduction_case.questionings = [Questioning(id='q', title='核对', speaker='Lin Mei', site_type='email',
        statement='尚未核对的说法', requires=['clue-1', 'clue-2'], result_clue_id='core', response='核对后才出现的补充信息。')]
    async def close_during_case_load(_):
        db.record.phase = 'case_closed'
        return deduction_case
    monkeypatch.setattr(cases.case_service, 'get_case', close_during_case_load)
    with pytest.raises(HTTPException) as error:
        if operation == 'discover':
            asyncio.run(investigations.discover_clue('inv-1', 'clue-3', db, analyze=False))
        elif operation == 'deduce':
            deduce(db, 'clue-1', 'clue-2')
        else:
            asyncio.run(investigations.question_witness('inv-1', 'q',
                investigations.QuestioningRequest(clue_ids=['clue-1', 'clue-2']), db))
    assert error.value.status_code == 409
    assert db.record.discovered_clue_ids == before


def test_late_board_save_returns_conflict_and_preserves_closed_time(monkeypatch):
    db = make_db('clue-1', 'clue-2')
    original_save = investigations.investigation_service.save_workspace
    async def close_before_save(*args, **kwargs):
        db.record.phase = 'case_closed'
        db.record.time_seconds = 123
        return await original_save(*args, **kwargs)
    monkeypatch.setattr(investigations.investigation_service, 'save_workspace', close_before_save)
    with pytest.raises(HTTPException) as error:
        asyncio.run(investigations.save_workspace('inv-1',
            investigations.SaveWorkspaceRequest(elapsed_seconds=999), db))
    assert error.value.status_code == 409
    assert db.record.time_seconds == 123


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


def test_retry_after_committed_but_lost_response_returns_only_the_known_public_deduction(deduction_case):
    db = make_db('clue-1', 'clue-2')
    first = deduce(db, 'clue-1', 'clue-2')
    saved = db.record.discovered_clue_ids
    repeated = deduce(db, 'clue-1', 'clue-2')
    assert not repeated['hit'] and repeated['already_discovered']
    assert repeated['deduction']['clue']['id'] == first['clue']['id']
    assert repeated['deduction']['requires'] == ['clue-1', 'clue-2']
    assert 'evidence_basis' not in json.dumps(repeated)
    assert 'core' not in json.dumps(repeated)
    assert db.record.discovered_clue_ids == saved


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


def test_recording_without_analysis_commits_without_waiting_for_model(deduction_case, monkeypatch):
    class UnavailableAgent:
        def __init__(self):
            raise AssertionError("Recording must not wait for AI analysis")

    monkeypatch.setattr(investigations, "InvestigationAgent", UnavailableAgent)
    deduction_case.clues[0].analysis = "已编写的线索解读"
    db = make_db()
    result = asyncio.run(investigations.discover_clue("inv-1", "clue-1", db, analyze=False))
    assert result["clue"]["id"] == "clue-1"
    assert result["analysis"] == "已编写的线索解读"
    assert "clue-1" in json.loads(db.record.discovered_clue_ids)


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


def test_alternative_recipe_does_not_expose_unrecorded_inputs_or_a_partial_replay(deduction_case):
    deduction_case.deductions.append(Deduction(id='alternative', requires=['clue-4', 'clue-5'],
        result_clue_id='inference', insight='尚未发现的替代来源推理'))
    visible = asyncio.run(cases.get_case(deduction_case.id, 'inv-1', make_db('clue-1', 'clue-2', 'inference')))
    assert [chain['id'] for chain in visible['deductions']] == ['chain-1']


def test_investigation_from_another_case_cannot_reveal_chain(deduction_case):
    db = make_db("inference")
    db.record.case_id = "other-case"
    with pytest.raises(HTTPException) as exc:
        asyncio.run(cases.get_case(deduction_case.id, "inv-1", db))
    assert exc.value.status_code == 404


@pytest.mark.parametrize("requires", [["clue-1", "clue-1"], [f"clue-{i}" for i in range(1, 5)]])
def test_validator_rejects_unplayable_input_counts(deduction_case, requires):
    deduction_case.deductions[0].requires = requires
    with pytest.raises(CaseValidationError):
        validate_case(deduction_case)


def test_validator_rejects_inference_embedded_in_site(deduction_case):
    deduction_case.sites[0].content_blocks[0].linked_clue_ids.append("core")
    with pytest.raises(CaseValidationError, match="deduction.*site"):
        validate_case(deduction_case)


@pytest.mark.parametrize("kind", ["cycle", "orphan"])
def test_validator_rejects_unreachable_inference(deduction_case, kind):
    if kind == "cycle":
        deduction_case.deductions[0].requires = ["core", "clue-1"]
    else:
        deduction_case.deductions = []
    with pytest.raises(CaseValidationError, match="unreachable"):
        validate_case(deduction_case)


def test_site_metadata_does_not_reveal_inference_titles(deduction_case):
    content = asyncio.run(sites.get_site_content("inv-1", "email", make_db()))
    assert "core" not in content["clue_metadata"]
    assert "inference" not in content["clue_metadata"]


def test_old_inference_blocks_are_hidden_without_losing_basic_evidence(deduction_case):
    source = deduction_case.sites[0]
    source.content_blocks[0].linked_clue_ids.remove("clue-1")
    source.content_blocks.append(SiteContentBlock(
        id="leaked", title="PREMATURE_INFERENCE", raw_content="PREMATURE_INFERENCE",
        linked_clue_ids=["clue-1", "core"],
    ))
    db = make_db()
    preview = asyncio.run(cases.get_case(deduction_case.id))
    content = asyncio.run(sites.get_site_content("inv-1", "email", db))
    search = asyncio.run(sites.search_site("inv-1", "email", "PREMATURE_INFERENCE", db))
    assert "PREMATURE_INFERENCE" not in json.dumps(preview)
    assert "PREMATURE_INFERENCE" not in json.dumps(content)
    assert search["results"] == []
    assert "clue-1" in content["discoverable_clues"]
    assert "core" not in content["discoverable_clues"]
    with pytest.raises(HTTPException) as exc:
        asyncio.run(sites.get_site_block("inv-1", "email", "leaked", db))
    assert exc.value.status_code == 404
    assert source.content_blocks[-1].id == "leaked"  # Projection never rewrites user archives.
