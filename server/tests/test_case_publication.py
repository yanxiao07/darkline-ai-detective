import asyncio
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from src.db.models import Base, CaseRecord
from src.services.case_memory_service import CaseMemoryService
from src.services.case_service import CaseService
from tests.test_case_validator import make_case


async def database(tmp_path):
    engine = create_async_engine(f'sqlite+aiosqlite:///{(tmp_path / "game.db").as_posix()}')
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    store = CaseService()
    store.cases_dir = tmp_path / 'cases'
    store.memory_service = CaseMemoryService(tmp_path)
    return engine, async_sessionmaker(engine, expire_on_commit=False), store


@pytest.mark.parametrize('failure', ['commit', 'replace', 'cancel'])
def test_failed_publication_leaves_no_lobby_entry_or_partial_archive(tmp_path, monkeypatch, failure):
    async def run():
        engine, sessions, store = await database(tmp_path)
        case = make_case()
        case.sites[0].content_blocks[0].metadata['has_image'] = 'true'
        try:
            async with sessions() as db:
                if failure in {'commit', 'cancel'}:
                    async def fail():
                        if failure == 'cancel': raise asyncio.CancelledError()
                        raise OSError('database unavailable')
                    monkeypatch.setattr(db, 'commit', fail)
                else:
                    def fail(*args): raise OSError('replace denied')
                    monkeypatch.setattr(Path, 'replace', fail)
                with pytest.raises(asyncio.CancelledError if failure == 'cancel' else OSError):
                    await store.save_case(db, case)
            async with sessions() as db:
                assert await db.get(CaseRecord, case.id) is None
            assert not (store.cases_dir / f'{case.id}.json').exists()
            assert not list(store.cases_dir.glob('*.tmp'))
            assert case.id not in store._cache
        finally:
            await engine.dispose()
    asyncio.run(run())


def test_publication_retry_preserves_enriched_archive_and_does_not_reorder_lobby(tmp_path):
    async def run():
        engine, sessions, store = await database(tmp_path)
        case = make_case()
        try:
            async with sessions() as db: await store.save_case(db, case)
            path = store.cases_dir / f'{case.id}.json'
            enriched = case.model_copy(deep=True)
            enriched.characters[0].portrait_url = '/media/portrait.png'
            enriched.scene_images = [{'url': '/media/scene.png', 'caption': '现场'}]
            block = enriched.sites[0].content_blocks[0]
            block.metadata.update(image_url='/media/record.png', image_source={'provider': 'image_llm'},
                image_description=f"{block.title or '内容配图'}：{block.raw_content[:220]}")
            path.write_text(enriched.model_dump_json(), encoding='utf-8')
            before = path.read_bytes()
            async with sessions() as db:
                created = (await db.get(CaseRecord, case.id)).generated_at
                result = await store.save_case(db, case)
                assert result.characters[0].portrait_url == '/media/portrait.png'
                assert (await db.get(CaseRecord, case.id)).generated_at == created
                assert len((await db.execute(select(CaseRecord))).scalars().all()) == 1
            assert path.read_bytes() == before
        finally:
            await engine.dispose()
    asyncio.run(run())


def test_same_id_cannot_overwrite_a_different_story(tmp_path):
    async def run():
        engine, sessions, store = await database(tmp_path)
        case = make_case()
        try:
            async with sessions() as db: await store.save_case(db, case)
            before = (store.cases_dir / f'{case.id}.json').read_bytes()
            altered = case.model_copy(update={'briefing': 'another story'})
            async with sessions() as db:
                with pytest.raises(ValueError): await store.save_case(db, altered)
            assert (store.cases_dir / f'{case.id}.json').read_bytes() == before
        finally:
            await engine.dispose()
    asyncio.run(run())


def test_commit_response_loss_keeps_archive_and_can_reconcile_on_retry(tmp_path, monkeypatch):
    async def run():
        engine, sessions, store = await database(tmp_path)
        case = make_case()
        try:
            async with sessions() as db:
                commit = db.commit
                async def commit_then_fail():
                    await commit()
                    raise OSError('lost acknowledgement')
                monkeypatch.setattr(db, 'commit', commit_then_fail)
                with pytest.raises(OSError): await store.save_case(db, case)
            assert (store.cases_dir / f'{case.id}.json').exists()
            async with sessions() as db:
                restored = await store.save_case(db, case)
                assert restored.id == case.id
                assert len((await db.execute(select(CaseRecord))).scalars().all()) == 1
        finally:
            await engine.dispose()
    asyncio.run(run())
