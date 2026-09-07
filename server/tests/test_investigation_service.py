import asyncio
from datetime import datetime
from types import SimpleNamespace

from src.services.investigation_service import InvestigationService


class FakeResult:
    def __init__(self, record):
        self.record = record

    def scalar_one_or_none(self):
        return self.record


class FakeDb:
    def __init__(self, record):
        self.record = record

    async def execute(self, statement):
        return FakeResult(self.record)

    async def commit(self):
        return None


def make_record(*, elapsed=0.0):
    return SimpleNamespace(
        id="inv-1",
        case_id="case-1",
        case_title="Test case",
        phase="exploration",
        discovered_clue_ids="[]",
        visited_sites="[]",
        open_site_types="[]",
        active_site_type=None,
        notes_json="[]",
        theories_json="[]",
        hint_count=0,
        hints_used="[]",
        board_clues="[]",
        board_connections="[]",
        reasoning_deadline=None,
        started_at=datetime(2026, 1, 1),
        completed_at=None,
        outcome_json=None,
        time_seconds=elapsed,
        total_clues=10,
    )


def test_save_workspace_persists_accumulated_investigation_time():
    record = make_record()
    service = InvestigationService()

    asyncio.run(service.save_workspace(
        FakeDb(record),
        "inv-1",
        elapsed_seconds=42.5,
    ))

    assert record.time_seconds == 42.5


def test_save_workspace_can_clear_active_site_when_explicitly_provided():
    record = make_record()
    record.active_site_type = "bank"
    service = InvestigationService()

    asyncio.run(service.save_workspace(
        FakeDb(record),
        "inv-1",
        active_site_type=None,
        active_site_type_provided=True,
    ))

    assert record.active_site_type is None


def test_get_exposes_accumulated_investigation_time():
    service = InvestigationService()

    progress = asyncio.run(service.get(FakeDb(make_record(elapsed=42.5)), "inv-1"))

    assert progress is not None
    assert progress.elapsed_seconds == 42.5
