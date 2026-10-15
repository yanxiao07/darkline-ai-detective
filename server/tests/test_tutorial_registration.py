import asyncio
import json
from types import SimpleNamespace

from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine

from src import main
from src.db.models import Base, CaseRecord, InvestigationRecord


def test_startup_refreshes_tutorial_counts_without_resetting_saved_progress(tmp_path, monkeypatch):
    engine = create_async_engine(f'sqlite+aiosqlite:///{(tmp_path / "game.db").as_posix()}')
    cases_dir = tmp_path / 'cases'
    monkeypatch.setattr(main, 'engine', engine)
    monkeypatch.setattr(main, 'app_settings', SimpleNamespace(
        cases_dir=cases_dir, investigations_dir=tmp_path / 'investigations'))
    saved_board = json.dumps([{'clueId': 'tut_clue_04', 'x': 123, 'y': 246}])

    async def run():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
            await conn.execute(CaseRecord.__table__.insert().values(
                id='tutorial_001', title='Existing tutorial', crime_type='theft', difficulty='easy',
                clue_count=8, character_count=1, json_path=str(cases_dir / 'tutorial_001.json')))
            await conn.execute(InvestigationRecord.__table__.insert().values(
                id='saved-inv', case_id='tutorial_001', phase='exploration',
                discovered_clue_ids='["tut_clue_04"]', board_clues=saved_board))
        for _ in range(2):
            async with main.lifespan(main.app):
                async with engine.connect() as conn:
                    metadata = (await conn.execute(select(CaseRecord.__table__))).mappings().one()
                    content = json.loads((cases_dir / 'tutorial_001.json').read_text(encoding='utf-8'))
                    assert metadata['clue_count'] == len(content['clues'])
                    assert metadata['character_count'] == len(content['characters'])
                    assert metadata['title'] == 'Existing tutorial'
                    progress = (await conn.execute(select(InvestigationRecord.__table__))).mappings().one()
                    assert progress['id'] == 'saved-inv'
                    assert progress['phase'] == 'exploration'
                    assert progress['discovered_clue_ids'] == '["tut_clue_04"]'
                    assert progress['board_clues'] == saved_board

    asyncio.run(run())
