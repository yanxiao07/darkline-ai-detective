import asyncio
import json

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from src.db.models import Base, InvestigationRecord
from src.models.investigation import Theory
from src.services.investigation_service import InvestigationService


@pytest.mark.parametrize('close_first', [False, True])
def test_independent_sessions_preserve_clues_and_the_closed_archive(tmp_path, close_first):
    async def scenario():
        engine = create_async_engine(f'sqlite+aiosqlite:///{(tmp_path / "game.db").as_posix()}')
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        service = InvestigationService()
        try:
            async with engine.begin() as connection:
                await connection.run_sync(Base.metadata.create_all)
            async with sessions() as db:
                db.add(InvestigationRecord(id='inv', case_id='case', phase='exploration', discovered_clue_ids='["base"]'))
                await db.commit()
            async with sessions() as first, sessions() as second:
                # Keep an independent stale identity alive across the competing write.
                stale = await service.get_record(second, 'inv')
                if close_first:
                    await service.record_verdict(first, 'inv', Theory(content='', score=10,
                        case_solved=True, verdict_mode='local'), elapsed_seconds=12)
                    with pytest.raises(RuntimeError):
                        await service.add_clue(second, 'inv', 'late')
                else:
                    entered, release = asyncio.Event(), asyncio.Event()
                    original_commit = first.commit
                    async def delayed_commit():
                        entered.set()
                        await release.wait()
                        await original_commit()
                    first.commit = delayed_commit
                    one = asyncio.create_task(service.add_clue(first, 'inv', 'one'))
                    await entered.wait()
                    two = asyncio.create_task(service.add_clue(second, 'inv', 'two'))
                    try:
                        # Before the fix the second commit overtakes the paused first
                        # one; with the shared lock it waits until the first commits.
                        await asyncio.wait({two}, timeout=0.5)
                    finally:
                        release.set()
                        await asyncio.gather(one, two)
                assert stale is not None
            async with sessions() as check:
                current = await service.get_record(check, 'inv')
                assert set(json.loads(current.discovered_clue_ids)) == ({'base'} if close_first else {'base', 'one', 'two'})
                assert current.phase == ('case_closed' if close_first else 'exploration')
        finally:
            await engine.dispose()
    asyncio.run(scenario())


def test_concurrent_notes_and_visits_survive_reload(tmp_path):
    from src.models.investigation import PlayerNote
    async def run():
        engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path.as_posix()}/notes.db")
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        service = InvestigationService()
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            async with sessions() as db:
                db.add(InvestigationRecord(id="i", case_id="c", phase="exploration"))
                await db.commit()
            async def edit(title, site):
                async with sessions() as db:
                    await service.add_note(db, "i", PlayerNote(title=title, content=title))
                    await service.add_visited_site(db, "i", site)
            await asyncio.gather(edit("one", "email"), edit("two", "news"))
            async with sessions() as db:
                row = await service.get_record(db, "i")
                assert {n["title"] for n in json.loads(row.notes_json)} == {"one", "two"}
                assert set(json.loads(row.visited_sites)) == {"email", "news"}
        finally:
            await engine.dispose()
    asyncio.run(run())
