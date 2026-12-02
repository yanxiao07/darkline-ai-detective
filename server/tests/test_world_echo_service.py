import asyncio

from src.services.case_memory_service import CaseMemoryService
from src.services.world_echo_service import WorldEchoService
from src.models.case import TimelineEvent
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


def test_unsolved_case_never_becomes_a_background_echo(tmp_path):
    write_case(tmp_path, "ongoing-case", "2026年9月1日")

    echoes = recent_echoes(tmp_path, "2026年9月10日")

    assert echoes == []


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

    assert echoes == []


def test_unpublished_case_file_is_not_exposed_as_a_world_echo(tmp_path):
    write_case(tmp_path, "draft-case", "2026年9月1日", status="generating")

    assert recent_echoes(tmp_path, "2026年9月10日") == []


def test_virtual_timeline_limits_resolved_echoes_and_excludes_all_unsolved(tmp_path):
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
        ("resolved-new", "resolved"),
        ("resolved-middle", "resolved"),
    ]


def test_case_id_from_windows_path_uses_path_stem():
    assert WorldEchoService.case_id_from_path(
        r"D:\\game-data\\cases\\solved-case.json"
    ) == "solved-case"


def test_old_case_must_finish_before_the_new_case_virtual_date(tmp_path):
    write_case(tmp_path, 'later-resolution', '2026年9月1日—2026年9月20日')
    assert recent_echoes(tmp_path, '2026年9月10日', ['later-resolution']) == []


def test_confirmed_later_investigation_event_also_delays_the_old_case_echo(tmp_path):
    write_case(tmp_path, 'later-report', '2026年9月1日')
    memory = CaseMemoryService(tmp_path)
    path = memory._case_path('later-report')
    from src.models.case import Case
    case = Case.model_validate_json(path.read_text(encoding='utf-8'))
    case.timeline.append(TimelineEvent(timestamp='2026-09-12 14:00', description='调查报告出具', confirmed=True))
    path.write_text(case.model_dump_json(), encoding='utf-8')
    assert recent_echoes(tmp_path, '2026年9月10日', ['later-report']) == []
    assert len(recent_echoes(tmp_path, '2026年9月13日', ['later-report'])) == 1


def test_database_unavailable_never_assumes_a_case_is_solved(tmp_path):
    write_case(tmp_path, 'unknown-progress', '2026年9月1日')
    assert asyncio.run(WorldEchoService(tmp_path).recent_echoes(None, target_time_period='2026年9月10日')) == []


def test_short_chinese_end_date_postpones_publication(tmp_path):
    write_case(tmp_path, 'followup', '2024年3月12日 14:00–15:00；调查截至3月13日10:00')
    assert recent_echoes(tmp_path, '2024年3月13日', ['followup']) == []
    assert len(recent_echoes(tmp_path, '2024-03-14', ['followup'])) == 1


def test_short_range_crossing_new_year_and_unknown_dates(tmp_path):
    write_case(tmp_path, 'new-year', '2025年12月30日至1月2日')
    assert recent_echoes(tmp_path, '2026年1月2日', ['new-year']) == []
    assert len(recent_echoes(tmp_path, '2026年1月3日', ['new-year'])) == 1
    assert recent_echoes(tmp_path, '汛期结束后的第二天', ['new-year']) == []


def test_echo_placement_survives_reordering_and_skips_unavailable_channels(tmp_path):
    from src.models.case import SiteType
    write_case(tmp_path, 'old', '2025年10月9日')
    write_case(tmp_path, 'older', '2025年10月8日')
    newer, older = recent_echoes(tmp_path, '2025年10月10日', ['old', 'older'])
    echoes = [newer.model_copy(update={'state': 'ongoing'}), newer, newer, older]
    options = dict(target_time_period='2025年10月10日', target_title='后来的案件', available_authors=[])
    sites = [SiteType.CHAT, SiteType.NEWS, SiteType.SOCIAL, SiteType.BANK]
    first = WorldEchoService.site_backgrounds(echoes, sites, **options)
    second = WorldEchoService.site_backgrounds(echoes, list(reversed(sites)), **options)
    assert set(first) == {SiteType.NEWS, SiteType.SOCIAL}
    refs = {st: block.metadata['referenced_case_id'] for st, block in first.items()}
    assert set(refs.values()) == {'old', 'older'}
    assert refs == {st: block.metadata['referenced_case_id'] for st, block in second.items()}
    assert first[SiteType.NEWS].raw_content != first[SiteType.SOCIAL].raw_content
    assert all(block.linked_clue_ids == [] for block in first.values())


def test_confirmed_timestamp_without_day_suffix_counts_for_old_archives():
    case = make_case()
    case.time_period = '2024年3月12日'
    case.timeline = [TimelineEvent(timestamp='2024年3月15 09:00', description='报告出具', confirmed=True)]
    assert WorldEchoService.latest_case_date(case).isoformat() == '2024-03-15'
