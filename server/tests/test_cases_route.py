import asyncio
import json

import pytest
from fastapi import HTTPException

from src.agent.case_generation_workflow import GenerationStage
from src.models.case import CharacterRole, CrimeType, Difficulty, TimelineEvent
from src.models.schemas import GenerateCaseRequest
from src.routes import cases as cases_route
from tests.test_case_validator import make_case
from tests.test_investigation_service import FakeDb, make_record


class StubWorkflow:
    def __init__(self, state):
        self.state = state
        self.calls = []

    async def run(self, **kwargs):
        self.calls.append(kwargs)
        return self.state


def test_generate_case_returns_existing_success_contract(monkeypatch):
    case = make_case()
    workflow = StubWorkflow({
        "case": case,
        "stage": GenerationStage.COMPLETED,
        "error": None,
    })
    monkeypatch.setattr(cases_route, "build_case_generation_workflow", lambda: workflow)
    db = object()
    request = GenerateCaseRequest(
        difficulty=Difficulty.EASY,
        crime_type=CrimeType.FRAUD,
    )

    response = asyncio.run(cases_route.generate_case(request, db))

    assert response["case_id"] == case.id
    assert response["title"] == case.title
    assert response["clue_count"] == len(case.clues)
    assert workflow.calls == [{
        "difficulty": Difficulty.EASY,
        "crime_type": CrimeType.FRAUD,
        "db": db,
    }]


def test_generate_case_maps_workflow_failure_to_gateway_error(monkeypatch):
    workflow = StubWorkflow({
        "stage": GenerationStage.FAILED,
        "failed_stage": GenerationStage.GENERATING,
        "error": "model unavailable",
    })
    monkeypatch.setattr(cases_route, "build_case_generation_workflow", lambda: workflow)
    request = GenerateCaseRequest(difficulty=Difficulty.EASY)

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(cases_route.generate_case(request, object()))

    assert exc_info.value.status_code == 502
    assert exc_info.value.detail == {
        "stage": "generating",
        "message": "案件生成未完成，请根据运行记录检查失败阶段。",
    }


def test_generate_route_does_not_expose_provider_credentials(monkeypatch):
    workflow = StubWorkflow({'stage': GenerationStage.FAILED, 'error': 'Authorization: SECRET_KEY',
        'run_id': 'a' * 32, 'failed_step': 'characters'})
    monkeypatch.setattr(cases_route, 'build_case_generation_workflow', lambda: workflow)
    with pytest.raises(HTTPException) as caught:
        asyncio.run(cases_route.generate_case(GenerateCaseRequest(difficulty=Difficulty.EASY), object()))
    assert 'SECRET_KEY' not in json.dumps(caught.value.detail)
    assert caught.value.detail['run_id'] == 'a' * 32


@pytest.mark.parametrize('step, issues, code', [
    ('clues:retry', ['model_output_json:incomplete_json'], 'clue_output_incomplete'),
    ('clues:proof-recovery', ['model_output_json:incomplete_json'], 'clue_output_incomplete'),
    ('clues:retry', ['model_output_json:invalid_json'], 'clue_output_format'),
    ('clues', ['clues stage must return a JSON object containing a clues array'], 'clue_output_format'),
    ('clues:retry', ['clue C1 evidence_basis is missing: PRIVATE_AUTHOR'], None),
    ('characters', ['model_output_json:incomplete_json'], None),
])
def test_generation_failure_exposes_only_allowlisted_format_code(monkeypatch, step, issues, code):
    workflow = StubWorkflow({'stage': GenerationStage.FAILED, 'failed_stage': GenerationStage.VALIDATING,
        'run_id': 'a' * 32, 'failed_step': step, 'validation_issues': issues,
        'rejected_outputs': [{'text': 'PRIVATE_AUTHOR'}]})
    monkeypatch.setattr(cases_route, 'build_case_generation_workflow', lambda: workflow)
    with pytest.raises(HTTPException) as caught:
        asyncio.run(cases_route.generate_case(GenerateCaseRequest(difficulty=Difficulty.EASY), object()))
    assert caught.value.detail.get('failure_code') == code
    assert 'validation_issues' not in caught.value.detail
    assert 'PRIVATE_AUTHOR' not in json.dumps(caught.value.detail)


def test_generation_status_http_contract_keeps_author_artifacts_private(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from tests.test_generation_runs import workflow
    runner, _, _ = workflow(tmp_path, fail_stage='validate')
    state = asyncio.run(runner.run(difficulty=Difficulty.EASY))
    monkeypatch.setattr(cases_route, 'build_generation_run_store', lambda: runner.run_store)
    app = FastAPI()
    app.include_router(cases_route.router)
    with TestClient(app) as client:
        response = client.get(f"/api/cases/generation-runs/{state['run_id']}")
        assert response.status_code == 200
        assert response.json()['status'] == 'failed'
        assert response.json()['resumable']
        assert 'draft' not in response.json()
        assert 'Lin Mei' not in response.text
        assert client.get('/api/cases/generation-runs/not-a-run-id').status_code == 404
        assert client.get('/api/cases/generation-runs/' + 'f' * 32).status_code == 404


def test_retry_case_images_queues_only_an_existing_case(monkeypatch):
    case = make_case()
    case.image_generation = {"status": "completed_with_failures", "total": 4, "completed": 3, "failed": 1, "tasks": []}

    async def load_case(case_id):
        return case if case_id == case.id else None

    monkeypatch.setattr(cases_route.case_service, "get_case", load_case)
    async def queue(queued_case): return queued_case.id == case.id
    monkeypatch.setattr(cases_route, "queue_case_image_generation", queue)

    response = asyncio.run(cases_route.retry_case_images(case.id))

    assert response == {"queued": True, "image_generation": case.image_generation}


def test_get_case_does_not_expose_red_herring_metadata(monkeypatch):
    case = make_case()
    case.clues[0].is_red_herring = True

    async def load_case(case_id):
        return case if case_id == case.id else None

    monkeypatch.setattr(cases_route.case_service, "get_case", load_case)

    response = asyncio.run(cases_route.get_case(case.id))

    assert "is_red_herring" not in response["clues"][0]


def test_get_case_hides_perpetrator_role(monkeypatch):
    case = make_case()
    case.characters[0].role_in_case = CharacterRole.PERPETRATOR

    async def load_case(case_id):
        return case if case_id == case.id else None

    monkeypatch.setattr(cases_route.case_service, "get_case", load_case)

    response = asyncio.run(cases_route.get_case(case.id))

    assert response["characters"][0]["role_in_case"] == "suspect"


def test_start_investigation_hides_perpetrator_role(monkeypatch):
    case = make_case()
    case.characters[0].role_in_case = CharacterRole.PERPETRATOR

    async def load_case(case_id):
        return case if case_id == case.id else None

    class StubInvestigation:
        id = "investigation-1"

    async def create_investigation(*args, **kwargs):
        return StubInvestigation()

    monkeypatch.setattr(cases_route.case_service, "get_case", load_case)
    monkeypatch.setattr(cases_route.investigation_service, "create", create_investigation)

    response = asyncio.run(cases_route.start_investigation(case.id, object()))

    assert response["characters"][0]["role_in_case"] == "suspect"


@pytest.mark.parametrize("state", ["preview", "investigating", "unlocked", "archived"])
def test_case_visibility_follows_the_current_investigation(monkeypatch, state):
    from src.models.case import Clue, Deduction, SiteType

    case = make_case()
    case.characters[0].secrets = ["HIDDEN_CHARACTER_SECRET"]
    case.characters[0].background = "HIDDEN_BACKGROUND"
    case.characters[0].alibi = "HIDDEN_ALIBI"
    case.characters[0].avatar_prompt = "HIDDEN_AVATAR_PROMPT"
    case.clues[0].analysis = "DISCOVERED_ANALYSIS"
    case.clues[1].analysis = "UNRECORDED_ANALYSIS"
    case.clues[0].tags = ["financial", "red_herring"]
    case.clues[0].connects_to_clue_ids = ["hidden-inference"]
    case.clues[0].prerequisite_clue_ids = ["hidden-inference"]
    case.clues.append(Clue(id="hidden-inference", title="INFERENCE_TITLE", description="INFERENCE_TEXT",
                           site_type=SiteType.EMAIL, tier=2, analysis="INFERENCE_ANALYSIS"))
    case.deductions = [Deduction(id="private-recipe", requires=["clue-1", "clue-3"],
                                result_clue_id="hidden-inference", insight="INFERENCE_EXPLANATION")]
    case.timeline = [TimelineEvent(timestamp="12:00", description="AUTHOR_TIMELINE_SECRET")]
    case.visual_bible = {"private": "HIDDEN_VISUAL_NOTES"}
    original = case.model_dump_json()

    async def load_case(case_id):
        return case

    monkeypatch.setattr(cases_route.case_service, "get_case", load_case)
    record = make_record()
    ids = [] if state == "preview" else ["clue-1"]
    if state == "unlocked":
        ids.extend(["clue-3", "hidden-inference"])
    record.discovered_clue_ids = json.dumps(ids)
    if state == "archived":
        record.phase = "case_closed"
        record.outcome_json = json.dumps({"solved": True})
    response = asyncio.run(cases_route.get_case(case.id, None if state == "preview" else "inv-1", FakeDb(record)))
    encoded = json.dumps(response)

    for hidden in ["HIDDEN_CHARACTER_SECRET", "HIDDEN_BACKGROUND", "HIDDEN_ALIBI", "HIDDEN_AVATAR_PROMPT",
                   "HIDDEN_VISUAL_NOTES", "UNRECORDED_ANALYSIS", "supports_truth", "red_herring"]:
        assert hidden not in encoded
    base = next(item for item in response["clues"] if item["id"] == "clue-1")
    assert base["analysis"] == ("" if state == "preview" else "DISCOVERED_ANALYSIS")
    assert base["tags"] == ["financial"]
    assert not base.get("connects_to_clue_ids")
    assert not base.get("prerequisite_clue_ids")
    assert ("AUTHOR_TIMELINE_SECRET" in encoded) == (state == "archived")
    assert ("INFERENCE_TEXT" in encoded) == (state == "unlocked")
    assert ("private-recipe" in encoded) == (state == "unlocked")
    assert case.model_dump_json() == original


def test_discovery_and_site_metadata_do_not_expose_truth_annotations(monkeypatch):
    from src.routes import investigations, sites

    case = make_case()
    case.clues[0].tags = ["financial", "red_herring"]
    case.clues[0].analysis = "已记录后可以查看的解读"
    case.clues[0].connects_to_clue_ids = ["HIDDEN_RELATED_ID"]

    async def load_case(case_id):
        return case

    monkeypatch.setattr(cases_route.case_service, "get_case", load_case)
    db = FakeDb(make_record())
    content = asyncio.run(sites.get_site_content("inv-1", "email", db))
    assert content["clue_metadata"]["clue-1"]["tags"] == ["financial"]
    result = asyncio.run(investigations.discover_clue("inv-1", "clue-1", db, analyze=False))
    assert result["analysis"] == "已记录后可以查看的解读"
    assert result["clue"]["analysis"] == result["analysis"]
    assert result["clue"]["tags"] == ["financial"]
    assert "supports_truth" not in result["clue"]
    assert "HIDDEN_RELATED_ID" not in json.dumps(result)


def test_successful_theory_returns_the_newly_visible_timeline(monkeypatch):
    from src.models.investigation import Theory
    from src.models.schemas import SubmitTheoryRequest
    from src.routes import investigations

    case = make_case()
    case.timeline = [TimelineEvent(timestamp="12:00", description="归档事件")]

    async def load_case(case_id):
        return case

    class OfflineEvaluator:
        async def evaluate_theory(self, *args):
            return Theory(content="举证推理", score=8)

    monkeypatch.setattr(cases_route.case_service, "get_case", load_case)
    monkeypatch.setattr(investigations, "InvestigationAgent", OfflineEvaluator)
    response = asyncio.run(investigations.submit_theory("inv-1", SubmitTheoryRequest(content="举证推理"), FakeDb(make_record())))
    assert response["case_solved"] is True
    public_fields = {'id', 'timestamp', 'description', 'confirmed', 'source_clue_id'}
    assert response["timeline"] == [event.model_dump(include=public_fields) for event in case.timeline]


@pytest.mark.parametrize("ids, expected", [([], []), (["clue-1"], ["known-1"]),
                                         (["clue-1", "clue-2"], ["known-1", "known-2"])])
def test_active_timeline_only_contains_confirmed_events_from_discovered_sources(monkeypatch, ids, expected):
    case = make_case()
    case.timeline = [
        TimelineEvent(id="known-1", timestamp="12:00", description="记录一的时间事实", confirmed=True, source_clue_id="clue-1"),
        TimelineEvent(id="known-2", timestamp="12:30", description="记录二的时间事实", confirmed=True, source_clue_id="clue-2"),
        TimelineEvent(id="unknown", timestamp="13:00", description="UNSEEN_SOURCE_EVENT", confirmed=True, source_clue_id="clue-3"),
        TimelineEvent(id="speculation", timestamp="13:30", description="UNCONFIRMED_EVENT", confirmed=False, source_clue_id="clue-1"),
        TimelineEvent(id="author", timestamp="14:00", description="AUTHOR_ONLY_EVENT", confirmed=True),
    ]

    async def load_case(case_id):
        return case

    monkeypatch.setattr(cases_route.case_service, "get_case", load_case)
    record = make_record()
    record.discovered_clue_ids = json.dumps(ids)
    result = asyncio.run(cases_route.get_case(case.id, "inv-1", FakeDb(record)))
    assert [event["id"] for event in result["timeline"]] == expected
    assert all(hidden not in json.dumps(result) for hidden in ["UNSEEN_SOURCE_EVENT", "UNCONFIRMED_EVENT", "AUTHOR_ONLY_EVENT"])


def test_recording_a_source_returns_its_time_facts_immediately(monkeypatch):
    from src.routes import investigations

    case = make_case()
    case.timeline = [TimelineEvent(id="known-1", timestamp="12:00", description="来源时间事实", confirmed=True, source_clue_id="clue-1")]

    async def load_case(case_id):
        return case

    monkeypatch.setattr(cases_route.case_service, "get_case", load_case)
    result = asyncio.run(investigations.discover_clue("inv-1", "clue-1", FakeDb(make_record()), analyze=False))
    assert [event["id"] for event in result["timeline"]] == ["known-1"]


def test_resume_reuses_saved_inputs_and_run_id(monkeypatch):
    from types import SimpleNamespace
    rid = "b" * 32
    store = SimpleNamespace(read=lambda key: {"request": {"difficulty": "hard", "crime_type": "fraud"}})
    monkeypatch.setattr(cases_route, "build_generation_run_store", lambda: store)
    workflow = StubWorkflow({"stage": GenerationStage.FAILED})
    monkeypatch.setattr(cases_route, "build_case_generation_workflow", lambda: workflow)
    with pytest.raises(HTTPException):
        asyncio.run(cases_route.resume_generation(rid, None))
    assert workflow.calls == [{"difficulty": Difficulty.HARD, "crime_type": CrimeType.FRAUD,
                               "db": None, "run_id": rid, "resume": True}]
