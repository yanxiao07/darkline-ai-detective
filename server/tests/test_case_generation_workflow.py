import asyncio
from collections.abc import Awaitable, Callable

import pytest

from src.agent.case_generation_workflow import (
    CaseGenerationWorkflow,
    GenerationStage,
)
from src.models.case import Difficulty
from src.domain.case_validator import CaseValidationError
from tests.test_case_validator import make_case
from tests.test_deduction_validation import make_generated_case


class StubGenerator:
    def __init__(self, case):
        self.case = case
        self.calls = 0

    async def generate_case(self, *, difficulty, crime_type=None, db=None):
        self.calls += 1
        return self.case


class RetryOnceGenerator(StubGenerator):
    async def generate_case(self, *, difficulty, crime_type=None, db=None):
        self.calls += 1
        if self.calls == 1:
            raise ValueError("transient generation failure")
        return self.case


def recording_publisher(
    published: list[str],
) -> Callable[..., Awaitable[object]]:
    async def publish(*, db, case):
        published.append(case.id)
        return case

    return publish


def test_workflow_tracks_generation_validation_and_publication():
    case = make_generated_case()
    generator = StubGenerator(case)
    published: list[str] = []
    workflow = CaseGenerationWorkflow(
        generator=generator,
        publisher=recording_publisher(published),
    )

    state = asyncio.run(workflow.run(difficulty=Difficulty.EASY, db=object()))

    assert state["case"] == case
    assert state["error"] is None
    assert state["stage"] == GenerationStage.COMPLETED
    assert state["stage_history"] == [
        GenerationStage.GENERATING,
        GenerationStage.VALIDATING,
        GenerationStage.PUBLISHING,
        GenerationStage.COMPLETED,
    ]
    assert generator.calls == 1
    assert published == [case.id]


def test_workflow_does_not_publish_an_invalid_case():
    generator = StubGenerator(make_generated_case(key_clue_ids=[]))
    published: list[str] = []
    workflow = CaseGenerationWorkflow(
        generator=generator,
        publisher=recording_publisher(published),
    )

    state = asyncio.run(workflow.run(difficulty=Difficulty.EASY, db=object()))

    assert state["stage"] == GenerationStage.FAILED
    assert state["failed_stage"] == GenerationStage.VALIDATING
    assert "key_clue_ids" in state["error"]
    assert state["stage_history"] == [
        GenerationStage.GENERATING,
        GenerationStage.VALIDATING,
        GenerationStage.FAILED,
    ]
    assert published == []


def test_workflow_reports_publication_failure():
    async def failing_publisher(*, db, case):
        raise OSError("database unavailable")

    workflow = CaseGenerationWorkflow(
        generator=StubGenerator(make_generated_case()),
        publisher=failing_publisher,
    )

    state = asyncio.run(workflow.run(difficulty=Difficulty.EASY, db=object()))

    assert state["stage"] == GenerationStage.FAILED
    assert state["failed_stage"] == GenerationStage.PUBLISHING
    assert state["error"] == "database unavailable"
    assert state["stage_history"][-2:] == [
        GenerationStage.PUBLISHING,
        GenerationStage.FAILED,
    ]


def test_workflow_retries_transient_generation_failure_before_failing():
    case = make_generated_case()
    generator = RetryOnceGenerator(case)
    published: list[str] = []
    workflow = CaseGenerationWorkflow(
        generator=generator,
        publisher=recording_publisher(published),
    )

    state = asyncio.run(workflow.run(difficulty=Difficulty.EASY, db=object()))

    assert state["stage"] == GenerationStage.COMPLETED
    assert generator.calls == 2
    assert published == [case.id]


def test_exhausted_validation_failure_does_not_regenerate_the_entire_story():
    class RejectedGenerator(StubGenerator):
        current_step = 'timeline_sources'
        async def generate_case(self, **kwargs):
            self.calls += 1
            raise CaseValidationError(['timeline[14] timestamp must appear verbatim in the source excerpt'])
    generator = RejectedGenerator(None)
    published = []
    state = asyncio.run(CaseGenerationWorkflow(generator, recording_publisher(published)).run(difficulty=Difficulty.EASY))
    assert generator.calls == 1 and published == []
    assert state['failed_stage'] == GenerationStage.VALIDATING
    assert state['failed_step'] == 'timeline_sources'


def test_attempt_usage_is_accumulated_instead_of_losing_failed_attempt_cost():
    class CostedGenerator(StubGenerator):
        async def generate_case(self, **kwargs):
            self.calls += 1
            self.stage_usage = [{'stage': 'skeleton', 'input_tokens': 10, 'output_tokens': 5,
                                 'total_tokens': 15, 'duration_ms': 20}]
            if self.calls == 1:
                raise TimeoutError('transient model failure')
            return self.case
    case = make_generated_case()
    state = asyncio.run(CaseGenerationWorkflow(CostedGenerator(case), recording_publisher([])).run(difficulty=Difficulty.EASY))
    assert state['stage'] == GenerationStage.COMPLETED
    assert state['case'].generation_usage['totals']['total_tokens'] == 30
    assert [row['attempt'] for row in state['case'].generation_usage['stages']] == [1, 2]


def test_workflow_refuses_to_publish_an_otherwise_valid_case_without_deductions():
    published = []
    workflow = CaseGenerationWorkflow(StubGenerator(make_case()), recording_publisher(published))
    state = asyncio.run(workflow.run(difficulty=Difficulty.EASY, db=object()))
    assert state['stage'] == GenerationStage.FAILED
    assert state['failed_stage'] == GenerationStage.VALIDATING
    assert 'deduction' in state['error']
    assert published == []


@pytest.mark.parametrize('difficulty', [Difficulty.MEDIUM, Difficulty.HARD])
def test_workflow_cannot_publish_a_case_downgraded_below_the_requested_difficulty(difficulty):
    published = []
    workflow = CaseGenerationWorkflow(StubGenerator(make_generated_case()), recording_publisher(published))
    state = asyncio.run(workflow.run(difficulty=difficulty, db=object()))
    assert state['stage'] == GenerationStage.FAILED
    assert state['failed_stage'] == GenerationStage.VALIDATING
    assert 'requested difficulty' in state['error']
    assert published == []


@pytest.mark.parametrize('difficulty', list(Difficulty))
def test_workflow_publishes_a_case_with_the_requested_difficulty_and_inference_budget(difficulty):
    published = []
    case = make_generated_case(difficulty)
    state = asyncio.run(CaseGenerationWorkflow(StubGenerator(case), recording_publisher(published)).run(difficulty=difficulty, db=object()))
    assert state['stage'] == GenerationStage.COMPLETED
    assert published == [case.id]
