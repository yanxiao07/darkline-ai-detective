import asyncio

import pytest
from fastapi import HTTPException

from src.agent.case_generation_workflow import GenerationStage
from src.models.case import CrimeType, Difficulty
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
