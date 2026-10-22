import asyncio
import copy
import json

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from src.domain.case_validator import CaseValidationError, validate_case
from src.db.models import Base, InvestigationRecord
from src.models.case import VerdictClaim
from src.models.investigation import InvestigationPhase, Theory
from src.services.investigation_service import InvestigationService
from tests.test_case_validator import make_case
from tests.test_investigation_service import FakeDb, make_record


def test_late_failed_theory_cannot_reopen_or_rewrite_a_successful_verdict():
    async def scenario():
        class CountingDb(FakeDb):
            commits = 0

            async def commit(self):
                self.commits += 1

        record = make_record()
        db = CountingDb(record)
        service = InvestigationService()
        started = asyncio.Event()
        release = asyncio.Event()
        failed = Theory(content="较早提交的未闭合推理", score=3, case_solved=False, verdict_mode="local")
        solved = Theory(content="完整举证", score=10, case_solved=True, verdict_mode="local")

        async def late_failure():
            # Both requests were admitted while the investigation was still open.
            await service.require_open_investigation(db, record.id)
            started.set()
            await release.wait()
            await service.record_verdict(db, record.id, failed, elapsed_seconds=999)

        pending = asyncio.create_task(late_failure())
        await started.wait()
        try:
            await service.record_verdict(db, record.id, solved, elapsed_seconds=123)
            completed = copy.deepcopy(vars(record))
            assert record.phase == "case_closed"
            assert record.solved is True
            assert record.score == 100
            assert record.time_seconds == 123
            assert json.loads(record.theories_json) == [solved.model_dump()]
            assert json.loads(record.outcome_json)["solved"] is True
            release.set()
            with pytest.raises(RuntimeError):
                await pending

            assert vars(record) == completed
            assert db.commits == 1
        finally:
            release.set()
            await asyncio.gather(pending, return_exceptions=True)

    asyncio.run(scenario())


def test_late_discovery_phase_update_cannot_reopen_or_rewrite_a_closed_investigation():
    async def scenario():
        record = make_record()
        record.theories_json = json.dumps([
            Theory(content="已归档的正确推理", score=10, case_solved=True, verdict_mode="local").model_dump(),
        ])
        db = FakeDb(record)
        service = InvestigationService()
        started = asyncio.Event()
        release = asyncio.Event()

        async def late_discovery():
            await service.require_open_investigation(db, record.id)
            started.set()
            await release.wait()
            try:
                await service.update_phase(db, record.id, InvestigationPhase.EXPLORATION)
            except RuntimeError:
                # Rejecting a stale write and ignoring it both preserve the archive.
                pass

        pending = asyncio.create_task(late_discovery())
        await started.wait()
        try:
            await service.complete(db, record.id, solved=True, score=100, time_seconds=123)
            completed = copy.deepcopy(vars(record))
            release.set()
            await pending

            assert record.phase == "case_closed"
            assert vars(record) == completed
        finally:
            release.set()
            await asyncio.gather(pending, return_exceptions=True)

    asyncio.run(scenario())


def test_local_verdict_rejects_an_ambiguous_perpetrator_name():
    case = make_case()
    case.characters.append(case.characters[0].model_copy(update={"id": "different-person"}))
    case.solution.verdict_claims = [
        VerdictClaim(id=kind, title=kind, category=kind, evidence_sets=[[f"clue-{index}"]])
        for index, kind in enumerate(["identity", "opportunity", "result"], 1)
    ]

    with pytest.raises(CaseValidationError):
        validate_case(case)


@pytest.mark.parametrize("late_operation", ["verdict", "discovery", "workspace"])
def test_a_stale_independent_session_cannot_overwrite_a_completed_verdict(tmp_path, late_operation):
    async def scenario():
        engine = create_async_engine(f"sqlite+aiosqlite:///{(tmp_path / 'investigation.sqlite').as_posix()}")
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        service = InvestigationService()
        try:
            async with engine.begin() as connection:
                await connection.run_sync(Base.metadata.create_all)
            async with sessions() as seed:
                seed.add(InvestigationRecord(id="inv-1", case_id="case-1", phase="exploration"))
                await seed.commit()

            async with sessions() as stale, sessions() as successful:
                old_record = await service.get_record(stale, "inv-1")
                assert old_record.phase == "exploration"
                solved = Theory(content="完整举证", score=10, case_solved=True, verdict_mode="local")
                await service.record_verdict(successful, "inv-1", solved, elapsed_seconds=123)
                # Keep an ORM identity alive in the older request's identity map.
                assert old_record.phase == "exploration"

                if late_operation == "verdict":
                    failed = Theory(content="迟到的失败推理", score=0, case_solved=False, verdict_mode="local")
                    with pytest.raises(RuntimeError):
                        await service.record_verdict(stale, "inv-1", failed, elapsed_seconds=999)
                elif late_operation == 'discovery':
                    try:
                        await service.update_phase(stale, "inv-1", InvestigationPhase.EXPLORATION)
                    except RuntimeError:
                        pass
                else:
                    with pytest.raises(RuntimeError):
                        await service.save_workspace(stale, 'inv-1', elapsed_seconds=999,
                            board_clues=[{'clueId': 'late', 'x': 0, 'y': 0}])

            async with sessions() as verification:
                current = await service.get_record(verification, "inv-1")
                assert current.phase == "case_closed"
                assert current.solved is True
                assert current.score == 100
                assert current.time_seconds == 123
                assert json.loads(current.theories_json) == [solved.model_dump()]
                assert json.loads(current.outcome_json)["solved"] is True
        finally:
            await engine.dispose()

    asyncio.run(scenario())
