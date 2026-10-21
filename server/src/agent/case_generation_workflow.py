"""Observable LangGraph wrapper around the playable-case generation path."""
from collections.abc import Awaitable, Callable
from enum import StrEnum
from typing import Any, TypedDict
import asyncio
import json
import logging
import uuid

from langgraph.graph import END, START, StateGraph

from src.domain.case_validator import CaseValidationError, validate_case
from src.models.case import Case, CrimeType, Difficulty
from src.services.generation_diagnostics import GenerationJournal


class GenerationStage(StrEnum):
    GENERATING = "generating"
    VALIDATING = "validating"
    PUBLISHING = "publishing"
    COMPLETED = "completed"
    FAILED = "failed"


class GenerationState(TypedDict, total=False):
    difficulty: Difficulty
    crime_type: CrimeType | None
    db: Any
    case: Case
    stage: GenerationStage
    stage_history: list[GenerationStage]
    failed_stage: GenerationStage
    error: str | None
    error_type: str
    validation_issues: list[str]
    usage: dict | None
    failed_step: str
    attempts: int
    run_id: str


Publisher = Callable[..., Awaitable[Case]]


class CaseGenerationWorkflow:
    """Run generation, deterministic validation, and publication as explicit stages."""

    # Transport retries belong to the failed call, never to the entire story.
    MAX_GENERATION_ATTEMPTS = 1

    def __init__(self, generator: Any, publisher: Publisher, *, journal: GenerationJournal | None = None):
        self.generator = generator
        self.publisher = publisher
        self.journal = journal
        self.graph = self._build_graph()

    @staticmethod
    def _record_stage(
        state: GenerationState,
        stage: GenerationStage,
    ) -> dict[str, object]:
        return {
            "stage": stage,
            "stage_history": [*state.get("stage_history", []), stage],
        }

    @staticmethod
    def _record_failure(
        state: GenerationState,
        failed_stage: GenerationStage,
        error: Exception,
    ) -> dict[str, object]:
        return {
            "stage": GenerationStage.FAILED,
            "stage_history": [
                *state.get("stage_history", []),
                failed_stage,
                GenerationStage.FAILED,
            ],
            "failed_stage": failed_stage,
            "error": str(error),
            "error_type": type(error).__name__,
            "validation_issues": error.issues if isinstance(error, CaseValidationError) else [],
        }

    async def _generate(self, state: GenerationState) -> dict[str, object]:
        last_error: Exception | None = None
        usage = []
        for attempt in range(1, self.MAX_GENERATION_ATTEMPTS + 1):
            self.generator.generation_attempt = attempt
            try:
                case = await self.generator.generate_case(
                    difficulty=state["difficulty"],
                    crime_type=state.get("crime_type"),
                    db=state.get("db"),
                )
            except CaseValidationError as error:
                usage.extend({**row, 'attempt': attempt} for row in getattr(self.generator, 'stage_usage', []))
                failure = self._record_failure(
                    {**state, 'stage_history': [*state.get('stage_history', []), GenerationStage.GENERATING]},
                    GenerationStage.VALIDATING, error,
                )
                return {**failure, 'failed_step': self._failed_step(error, 'case_validation'),
                        'attempts': attempt, 'usage': self._usage(usage)}
            except Exception as error:
                last_error = error
                usage.extend({**row, 'attempt': attempt} for row in getattr(self.generator, 'stage_usage', []))
            else:
                usage.extend({**row, 'attempt': attempt} for row in getattr(self.generator, 'stage_usage', []))
                if usage:
                    case.generation_usage = self._usage(usage)
                break
        else:
            assert last_error is not None
            return {**self._record_failure(state, GenerationStage.GENERATING, last_error),
                    'failed_step': self._failed_step(last_error, 'model_request'),
                    'attempts': self.MAX_GENERATION_ATTEMPTS, 'usage': self._usage(usage)}

        return {
            **self._record_stage(state, GenerationStage.GENERATING),
            "case": case,
            "usage": case.generation_usage,
            "attempts": attempt,
            "error": None,
        }

    def _failed_step(self, error: Exception, fallback: str) -> str:
        for note in reversed(getattr(error, '__notes__', [])):
            if note.startswith('generation_step='):
                return note.removeprefix('generation_step=')
        return getattr(self.generator, 'current_step', fallback)

    @staticmethod
    def _usage(rows: list[dict]) -> dict | None:
        if not rows:
            return None
        return {'stages': rows, 'totals': {key: sum(row.get(key, 0) for row in rows)
                for key in ['input_tokens', 'output_tokens', 'total_tokens', 'duration_ms']}}

    async def _validate(self, state: GenerationState) -> dict[str, object]:
        try:
            if state["case"].difficulty != state["difficulty"]:
                raise CaseValidationError(["generated case must match the requested difficulty"])
            validate_case(state["case"], generated=True)
        except Exception as error:
            return self._record_failure(state, GenerationStage.VALIDATING, error)
        return self._record_stage(state, GenerationStage.VALIDATING)

    async def _publish(self, state: GenerationState) -> dict[str, object]:
        try:
            case = await self.publisher(db=state["db"], case=state["case"])
        except Exception as error:
            return self._record_failure(state, GenerationStage.PUBLISHING, error)
        return {
            **self._record_stage(state, GenerationStage.PUBLISHING),
            "case": case,
        }

    async def _complete(self, state: GenerationState) -> dict[str, object]:
        return self._record_stage(state, GenerationStage.COMPLETED)

    async def _fail(self, state: GenerationState) -> dict[str, object]:
        return {}

    @staticmethod
    def _after_stage(state: GenerationState) -> str:
        return "fail" if state.get("stage") == GenerationStage.FAILED else "next"

    def _build_graph(self):
        graph = StateGraph(GenerationState)
        graph.add_node("generate", self._generate)
        graph.add_node("validate", self._validate)
        graph.add_node("publish", self._publish)
        graph.add_node("complete", self._complete)
        graph.add_node("fail", self._fail)
        graph.add_edge(START, "generate")
        graph.add_conditional_edges("generate", self._after_stage, {"next": "validate", "fail": "fail"})
        graph.add_conditional_edges("validate", self._after_stage, {"next": "publish", "fail": "fail"})
        graph.add_conditional_edges("publish", self._after_stage, {"next": "complete", "fail": "fail"})
        graph.add_edge("complete", END)
        graph.add_edge("fail", END)
        return graph.compile()

    async def run(
        self,
        *,
        difficulty: Difficulty,
        crime_type: CrimeType | None = None,
        db: Any = None,
    ) -> GenerationState:
        run_id = uuid.uuid4().hex
        self.generator.run_id = run_id
        result = await self.graph.ainvoke({
            "difficulty": difficulty,
            "crime_type": crime_type,
            "db": db,
            "stage_history": [],
            "error": None,
            "run_id": run_id,
        })
        if self.journal:
            try:
                await asyncio.to_thread(self.journal.write, run_id, result,
                                        getattr(self.generator, 'provenance_draft', None))
            except Exception:
                logging.getLogger(__name__).warning(json.dumps({'event': 'generation.journal_unavailable', 'run_id': run_id}))
        logging.getLogger(__name__).info(json.dumps({'event': 'generation.finished', 'run_id': run_id,
            'stage': str(result.get('stage')), 'failed_step': result.get('failed_step'), 'attempts': result.get('attempts')}))
        return result
