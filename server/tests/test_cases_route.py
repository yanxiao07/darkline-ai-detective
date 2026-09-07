import asyncio

import pytest
from fastapi import HTTPException

from src.agent.case_generation_workflow import GenerationStage
from src.models.case import CharacterRole, CrimeType, Difficulty
from src.models.schemas import GenerateCaseRequest
from src.routes import cases as cases_route
from tests.test_case_validator import make_case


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
        "message": "model unavailable",
    }


def test_retry_case_images_queues_only_an_existing_case(monkeypatch):
    case = make_case()
    case.image_generation = {"status": "completed_with_failures", "total": 4, "completed": 3, "failed": 1, "tasks": []}

    async def load_case(case_id):
        return case if case_id == case.id else None

    monkeypatch.setattr(cases_route.case_service, "get_case", load_case)
    monkeypatch.setattr(cases_route, "queue_case_image_generation", lambda queued_case: queued_case.id == case.id)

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
