import asyncio
import json
import os

from src.services.case_service import CaseService
from src.services.case_memory_service import CaseMemoryService
from tests.test_case_validator import make_case


def test_get_case_reloads_images_written_by_background_generation(tmp_path):
    service = CaseService()
    service.cases_dir = tmp_path
    case = make_case()
    path = tmp_path / f"{case.id}.json"
    path.write_text(json.dumps(case.model_dump()), encoding="utf-8")

    initially_loaded = asyncio.run(service.get_case(case.id))
    assert initially_loaded is not None
    assert initially_loaded.characters[0].portrait_url == ""
    initial_mtime = path.stat().st_mtime_ns

    generated = case.model_dump()
    generated["characters"][0]["portrait_url"] = "/media/images/case-1/character_Lin_Mei.png"
    path.write_text(json.dumps(generated), encoding="utf-8")
    os.utime(path, ns=(initial_mtime + 1_000_000_000, initial_mtime + 1_000_000_000))

    refreshed = asyncio.run(service.get_case(case.id))

    assert refreshed is not None
    assert refreshed.characters[0].portrait_url == "/media/images/case-1/character_Lin_Mei.png"


def test_get_case_promotes_legacy_site_portrait_to_image_url(tmp_path):
    service = CaseService()
    service.cases_dir = tmp_path
    case = make_case()
    data = case.model_dump()
    data["sites"][0]["content_blocks"][0]["portrait_url"] = "/media/images/case-1/email_block-1.png"
    (tmp_path / f"{case.id}.json").write_text(json.dumps(data), encoding="utf-8")

    loaded = asyncio.run(service.get_case(case.id))

    assert loaded is not None
    assert loaded.sites[0].content_blocks[0].metadata["image_url"] == "/media/images/case-1/email_block-1.png"


def test_save_and_delete_keep_case_memory_in_sync(tmp_path):
    class FakeRecordResult:
        def scalar_one_or_none(self):
            return object()

    class FakeDb:
        async def scalar(self, statement):
            return None

        async def get(self, *args, **kwargs):
            return None

        async def flush(self):
            return None

        async def merge(self, record):
            return record

        async def commit(self):
            return None

        async def execute(self, statement):
            return FakeRecordResult()

        async def delete(self, record):
            return None

    service = CaseService()
    service.cases_dir = tmp_path / "cases"
    service.memory_service = CaseMemoryService(tmp_path)
    case = make_case()

    asyncio.run(service.save_case(FakeDb(), case))

    assert service.memory_service.memory_path.exists()
    assert [record.case_id for record in service.memory_service.recent_records()] == [case.id]

    assert asyncio.run(service.delete_case(FakeDb(), case.id)) is True
    assert service.memory_service._read_index() == []
