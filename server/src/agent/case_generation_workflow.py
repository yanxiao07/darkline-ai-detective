"""Observable LangGraph wrapper around the playable-case generation path."""
from collections.abc import Awaitable, Callable
from enum import StrEnum
from typing import Any, TypedDict
from contextlib import nullcontext
import asyncio
import json
import logging
import uuid

from langgraph.graph import END, START, StateGraph

from src.domain.case_validator import CaseValidationError, validate_case
from src.models.case import Case, CrimeType, Difficulty
from src.services.generation_diagnostics import GenerationJournal
from src.services.generation_runs import GenerationRunStore
from src.services.case_archive import CaseArchive
from src.agent.generation_policy import is_transient


class GenerationStage(StrEnum):
    GENERATING = "generating"
    VALIDATING = "validating"
    PUBLISHING = "publishing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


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
    retryable: bool


Publisher = Callable[..., Awaitable[Case]]


class CaseGenerationWorkflow:
    """Run generation, deterministic validation, and publication as explicit stages."""

    AUTHORING_TIMEOUT_SECONDS = 20 * 60

    def __init__(self, generator: Any, publisher: Publisher, *, journal: GenerationJournal | None = None,
                 run_store: GenerationRunStore | None = None):
        self.generator = generator
        self.publisher = publisher
        self.journal = journal
        self.run_store = run_store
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
            "retryable": is_transient(error),
        }

    async def _generate(self, state: GenerationState) -> dict[str, object]:
        attempt = self.generator.generation_attempt
        try:
            async with asyncio.timeout(self.AUTHORING_TIMEOUT_SECONDS):
                case = await self.generator.generate_case(
                    difficulty=state['difficulty'], crime_type=state.get('crime_type'), db=state.get('db'))
        except Exception as error:
            failed_stage = GenerationStage.GENERATING
            if isinstance(error, CaseValidationError):
                state = {**state, 'stage_history': [*state.get('stage_history', []), GenerationStage.GENERATING]}
                failed_stage = GenerationStage.VALIDATING
            return {**self._record_failure(state, failed_stage, error),
                    'failed_step': self._failed_step(error, 'model_request'),
                    'attempts': attempt, 'usage': self._generator_usage()}
        if usage := self._generator_usage():
            case.generation_usage = usage
        return {
            **self._record_stage(state, GenerationStage.GENERATING),
            "case": case,
            "usage": case.generation_usage,
            "attempts": attempt,
            "error": None,
        }

    def _generator_usage(self):
        return self._usage([{'attempt': self.generator.generation_attempt, **row}
                            for row in getattr(self.generator, 'stage_usage', [])])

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
        if run := getattr(self.generator, 'run_context', None):
            run.enter('case_validation')
        try:
            if state["case"].difficulty != state["difficulty"]:
                raise CaseValidationError(["generated case must match the requested difficulty"])
            validate_case(state["case"], generated=True)
        except Exception as error:
            return self._record_failure(state, GenerationStage.VALIDATING, error)
        return self._record_stage(state, GenerationStage.VALIDATING)

    async def _publish(self, state: GenerationState) -> dict[str, object]:
        if run := getattr(self.generator, 'run_context', None):
            run.enter('publication')
        try:
            case = await self.publisher(db=state["db"], case=state["case"])
        except Exception as error:
            return {**self._record_failure(state, GenerationStage.PUBLISHING, error),
                    'failed_step': 'publication', 'retryable': not isinstance(error, ValueError)}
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
        run_id: str | None = None,
        resume: bool = False,
    ) -> GenerationState:
        with self.run_store.lease() if self.run_store else nullcontext():
            run_id = run_id or uuid.uuid4().hex
            if self.run_store:
                self.run_store.path(run_id)
            activity = CaseArchive(self.run_store.directory).lease(run_id) if self.run_store else nullcontext()
            async with activity:
                return await self._run(difficulty=difficulty, crime_type=crime_type, db=db,
                                       run_id=run_id, resume=resume)

    async def _run(self, *, difficulty, crime_type, db, run_id, resume):
        run_id = run_id or uuid.uuid4().hex
        self.generator.run_id = run_id
        run = self.run_store.open(run_id, difficulty=difficulty, crime_type=crime_type,
                                  resume=resume) if self.run_store else None
        self.generator.run_context = run
        self.generator.generation_attempt = run.record['execution'] if run else 1
        initial = {
            "difficulty": difficulty,
            "crime_type": crime_type,
            "db": db,
            "stage_history": [],
            "error": None,
            "run_id": run_id,
        }
        try:
            result = await self.graph.ainvoke(initial)
        except asyncio.CancelledError:
            result = {**initial, 'stage': GenerationStage.CANCELLED,
                'failed_step': run.record.get('step') if run else getattr(self.generator, 'current_step', 'generating'),
                'error_type': 'CancelledError', 'usage': self._generator_usage()}
            if run:
                run.usage(getattr(self.generator, 'stage_usage', run.record['usage']))
                run.finish(result, resumable=True)
            self._write_journal(run_id, result)
            raise
        except Exception as error:
            if run:
                run.finish({'stage': GenerationStage.FAILED, 'error_type': type(error).__name__}, resumable=False)
            raise
        if run:
            run.usage(getattr(self.generator, 'stage_usage', run.record['usage']))
            run.finish(result, resumable=bool(result.get('retryable')))
        self._write_journal(run_id, result)
        logging.getLogger(__name__).info(json.dumps({'event': 'generation.finished', 'run_id': run_id,
            'stage': str(result.get('stage')), 'failed_step': result.get('failed_step'), 'attempts': result.get('attempts')}))
        return result

    def _write_journal(self, run_id, result):
        if self.journal:
            try:
                self.journal.write(run_id, {**result,
                    'rejected_outputs': getattr(self.generator, 'rejected_outputs', []),
                    'json_repairs': getattr(self.generator, 'json_repairs', [])},
                    getattr(self.generator, 'provenance_draft', None))
            except Exception:
                logging.getLogger(__name__).warning(json.dumps({'event': 'generation.journal_unavailable', 'run_id': run_id}))
