import asyncio
import json
from pathlib import Path

import pytest

from src.services.case_archive import CaseArchive, ArchiveBusy


def test_atomic_replace_failure_preserves_the_readable_archive(tmp_path, monkeypatch):
    archive = CaseArchive(tmp_path)
    archive.write('case-1', {'id': 'case-1', 'title': 'original'})
    def fail(*args): raise OSError('replace denied')
    monkeypatch.setattr(Path, 'replace', fail)
    with pytest.raises(OSError): archive.write('case-1', {'id': 'case-1', 'title': 'new'})
    assert archive.read('case-1')['title'] == 'original'
    assert not list(tmp_path.glob('*.tmp'))


@pytest.mark.parametrize('case_id', ['../outside', 'case/1', '', 'a' * 81])
def test_archive_ids_cannot_escape_the_cases_directory(tmp_path, case_id):
    with pytest.raises(ValueError): CaseArchive(tmp_path).path(case_id)


def test_same_case_lock_is_shared_between_instances_and_separate_from_image_execution(tmp_path):
    first, second = CaseArchive(tmp_path), CaseArchive(tmp_path)
    with first.try_lease('case-1'):
        with pytest.raises(ArchiveBusy):
            with second.try_lease('case-1'): pass
        with second.try_lease('case-2'): pass
        with second.try_lease('case-1', kind='images'): pass
    with second.try_lease('case-1'): pass


def test_waiting_for_a_short_write_lock_does_not_block_the_event_loop(tmp_path):
    async def run():
        archive = CaseArchive(tmp_path)
        started = asyncio.Event()
        completed = asyncio.Event()
        async def writer():
            started.set()
            async with archive.lease('case-1'):
                archive.write('case-1', {'id': 'case-1', 'value': 2})
                completed.set()
        with archive.try_lease('case-1'):
            task = asyncio.create_task(writer())
            await started.wait()
            await asyncio.sleep(0.03)
            assert not completed.is_set()
        await asyncio.wait_for(task, timeout=1)
        assert archive.read('case-1')['value'] == 2
    asyncio.run(run())


def test_cache_refreshes_after_atomic_replace_even_when_mtime_and_size_match(tmp_path):
    import os
    from src.services.case_service import CaseService
    from tests.test_case_validator import make_case
    service = CaseService()
    service.cases_dir = tmp_path
    case = make_case()
    service.archive.write(case.id, case.model_dump())
    first = asyncio.run(service.get_case(case.id))
    before = service.archive.path(case.id).stat()
    data = case.model_dump()
    data['title'] = 'X' * len(data['title'])
    service.archive.write(case.id, data)
    os.utime(service.archive.path(case.id), ns=(before.st_atime_ns, before.st_mtime_ns))
    assert service.archive.path(case.id).stat().st_size == before.st_size
    assert asyncio.run(service.get_case(case.id)).title == data['title']
    assert first.title != data['title']


def test_delete_commit_failure_restores_archive_and_preserves_index(tmp_path, monkeypatch):
    from src.db.models import CaseRecord
    from tests.test_case_publication import database
    from tests.test_case_validator import make_case
    async def run():
        engine, sessions, service = await database(tmp_path)
        case = make_case()
        try:
            async with sessions() as db:
                await service.save_case(db, case)
            before = service.archive.path(case.id).read_bytes()
            async with sessions() as db:
                async def fail(): raise OSError('commit denied')
                monkeypatch.setattr(db, 'commit', fail)
                with pytest.raises(OSError): await service.delete_case(db, case.id)
            assert service.archive.path(case.id).read_bytes() == before
            async with sessions() as db:
                assert await db.get(CaseRecord, case.id) is not None
        finally:
            await engine.dispose()
    asyncio.run(run())


def test_archive_lock_is_shared_with_another_interpreter(tmp_path):
    import subprocess
    import sys
    code = '''
import sys
from pathlib import Path
from src.services.case_archive import CaseArchive, ArchiveBusy
try:
    with CaseArchive(Path(sys.argv[1])).try_lease('case-1'):
        print('acquired')
except ArchiveBusy:
    print('busy')
'''
    def inspect():
        return subprocess.run([sys.executable, '-c', code, str(tmp_path)],
            cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True,
            timeout=10, check=True).stdout.strip()
    with CaseArchive(tmp_path).try_lease('case-1'):
        assert inspect() == 'busy'
    assert inspect() == 'acquired'


def test_delete_preserves_case_with_saved_investigation(tmp_path):
    from src.db.models import InvestigationRecord
    from tests.test_case_publication import database
    from tests.test_case_validator import make_case
    case = make_case()

    async def run():
        engine, sessions, service = await database(tmp_path)
        try:
            async with sessions() as db:
                await service.save_case(db, case)
                db.add(InvestigationRecord(id="saved", case_id=case.id))
                await db.commit()
                with pytest.raises(ValueError, match="调查"):
                    await service.delete_case(db, case.id)
                assert await service.get_case(case.id)
        finally:
            await engine.dispose()
    asyncio.run(run())
