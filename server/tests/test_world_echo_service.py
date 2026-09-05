import asyncio

from src.services.case_memory_service import CaseMemoryService
from src.services.world_echo_service import WorldEchoService
from tests.test_case_validator import make_case


class FakeResult:
    def __init__(self, case_ids: list[str]):
        self.case_ids = case_ids

    def scalars(self):
        return self

    def all(self):
        return self.case_ids


class FakeDb:
    def __init__(self, solved_case_ids: list[str]):
        self.solved_case_ids = solved_case_ids

    async def execute(self, statement):
        return FakeResult(self.solved_case_ids)


def write_case(data_dir, case_id: str, date_text: str, *, title: str | None = None,
               status: str = "ready"):
    memory_service = CaseMemoryService(data_dir)
    case = make_case()
    case.id = case_id
    case.title = title or f"{case_id}标题"
    case.location = "临港区"
    case.time_period = date_text
    case.briefing = "警方正在核查公开报案信息。"
    case.solution.perpetrator = "李某"
    case.solution.motive = "不应公开的动机"
    case.solution.method = "不应公开的手法"
    case.status = status
    memory_service.cases_dir.mkdir(parents=True, exist_ok=True)
    memory_service._case_path(case_id).write_text(
        case.model_dump_json(), encoding="utf-8"
    )


def recent_echoes(data_dir, target_date: str, solved_case_ids: list[str] | None = None):
    service = WorldEchoService(data_dir)
    return asyncio.run(service.recent_echoes(
        FakeDb(solved_case_ids or []),
        target_time_period=target_date,
    ))


def test_ongoing_echo_exposes_only_public_case_information(tmp_path):
    write_case(tmp_path, "ongoing-case", "2026年9月1日")

    echoes = recent_echoes(tmp_path, "2026年9月10日")

    assert len(echoes) == 1
    echo = echoes[0]
    assert echo.state == "ongoing"
    assert echo.perpetrator is None
    assert echo.official_outcome is None
    dumped = echo.model_dump_json()
    assert "不应公开的动机" not in dumped
    assert "不应公开的手法" not in dumped
    assert "李某" not in dumped


def test_resolved_echo_contains_only_offender_and_brief_official_outcome(tmp_path):
    write_case(tmp_path, "resolved-case", "2026年9月1日")

    echoes = recent_echoes(
        tmp_path,
        "2026年9月10日",
        solved_case_ids=["resolved-case"],
    )

    assert len(echoes) == 1
    echo = echoes[0]
    assert echo.state == "resolved"
    assert echo.perpetrator == "李某"
    assert echo.official_outcome == "警方已确认李某涉嫌本案，案件已侦破。"
    dumped = echo.model_dump_json()
    assert "不应公开的动机" not in dumped
    assert "不应公开的手法" not in dumped


def test_virtual_timeline_excludes_future_stale_and_same_day_resolutions(tmp_path):
    write_case(tmp_path, "future-case", "2026年9月12日")
    write_case(tmp_path, "stale-case", "2026年8月1日")
    write_case(tmp_path, "same-day-solved", "2026年9月10日")
    write_case(tmp_path, "recent-ongoing", "2026年9月4日")

    echoes = recent_echoes(
        tmp_path,
        "2026年9月10日",
        solved_case_ids=["same-day-solved"],
    )

    assert [(echo.case_id, echo.state) for echo in echoes] == [
        ("recent-ongoing", "ongoing"),
    ]


def test_unpublished_case_file_is_not_exposed_as_a_world_echo(tmp_path):
    write_case(tmp_path, "draft-case", "2026年9月1日", status="generating")

    assert recent_echoes(tmp_path, "2026年9月10日") == []


def test_virtual_timeline_limits_resolved_and_ongoing_echoes_independently(tmp_path):
    write_case(tmp_path, "resolved-old", "2026年8月1日")
    write_case(tmp_path, "resolved-middle", "2026年8月2日")
    write_case(tmp_path, "resolved-new", "2026年8月3日")
    write_case(tmp_path, "ongoing-old", "2026年9月1日")
    write_case(tmp_path, "ongoing-new", "2026年9月2日")

    echoes = recent_echoes(
        tmp_path,
        "2026年9月10日",
        solved_case_ids=["resolved-old", "resolved-middle", "resolved-new"],
    )

    assert [(echo.case_id, echo.state) for echo in echoes] == [
        ("ongoing-new", "ongoing"),
        ("resolved-new", "resolved"),
        ("resolved-middle", "resolved"),
    ]


def test_case_id_from_windows_path_uses_path_stem():
    assert WorldEchoService.case_id_from_path(
        r"D:\\game-data\\cases\\solved-case.json"
    ) == "solved-case"
