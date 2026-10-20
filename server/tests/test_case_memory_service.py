from src.services.case_memory_service import CaseMemoryService
from tests.test_case_validator import make_case


def test_memory_record_keeps_compact_case_fingerprint_without_full_solution(tmp_path):
    service = CaseMemoryService(tmp_path)
    case = make_case()
    case.title = "雾港的账本"
    case.location = "临港旧仓库"
    case.time_period = "2026年9月5日"
    case.solution.full_explanation = "This must never be stored in the generation memory index."

    record = service.build_record(case)

    assert record.title == "雾港的账本"
    assert record.character_names == ["Lin Mei"]
    assert record.occupations == ["Accountant"]
    assert record.motive == "Debt"
    assert record.method == "Forged transfer"
    assert "full_explanation" not in record.model_dump()


def test_rebuilds_recent_memory_from_case_files_and_bounds_avoidance_context(tmp_path):
    service = CaseMemoryService(tmp_path)
    older = make_case()
    older.id = "case-old"
    older.title = "旧港的铃声"
    older.generated_at = "2026-01-01T00:00:00"
    newer = make_case()
    newer.id = "case-new"
    newer.title = "雨幕下的密钥"
    newer.generated_at = "2026-02-01T00:00:00"
    service.cases_dir.mkdir(parents=True)
    service._case_path(older.id).write_text(older.model_dump_json(), encoding="utf-8")
    service._case_path(newer.id).write_text(newer.model_dump_json(), encoding="utf-8")

    records = service.recent_records(limit=8)
    context = service.render_avoidance_context(records, max_chars=260)

    assert [record.case_id for record in records] == ["case-new", "case-old"]
    assert service.memory_path.exists()
    assert "雨幕下的密钥" in context
    assert "Lin Mei" not in context
    assert len(context) <= 260
