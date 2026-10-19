import asyncio
import json
from types import SimpleNamespace

from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.testclient import TestClient

from src import main
from src.db.models import Base, CaseRecord, InvestigationRecord


def test_startup_refreshes_tutorial_counts_without_resetting_saved_progress(tmp_path, monkeypatch):
    engine = create_async_engine(f'sqlite+aiosqlite:///{(tmp_path / "game.db").as_posix()}')
    cases_dir = tmp_path / 'cases'
    monkeypatch.setattr(main, 'engine', engine)
    monkeypatch.setattr(main, 'app_settings', SimpleNamespace(
        data_dir=tmp_path, cases_dir=cases_dir, investigations_dir=tmp_path / 'investigations'))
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
                    metadata = (await conn.execute(select(CaseRecord.__table__).where(CaseRecord.id == 'tutorial_001'))).mappings().one()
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


def test_release_repairs_missing_tutorial_images_without_overwriting_player_files(tmp_path, monkeypatch):
    bundle = tmp_path / 'bundle'
    seed = bundle / 'seed'
    seed.mkdir(parents=True)
    (seed / 'tutorial_001.json').write_text(json.dumps({
        'id': 'tutorial_001', 'title': 'Tutorial', 'clues': [], 'characters': [],
    }), encoding='utf-8')
    images = seed / 'images/tutorial_001'
    images.mkdir(parents=True)
    (images / 'character_王建国.png').write_bytes(b'\x89PNG\r\n\x1a\nportrait')
    (images / 'scene_main.png').write_bytes(b'\x89PNG\r\n\x1a\nscene')
    data_dir = tmp_path / 'player-data'
    media = data_dir / 'images'
    existing = media / 'tutorial_001/scene_main.png'
    existing.parent.mkdir(parents=True)
    existing.write_bytes(b'player-owned-scene')
    monkeypatch.setattr(main, 'BUNDLE_DIR', bundle)
    monkeypatch.setattr(main, 'engine', create_async_engine(
        f'sqlite+aiosqlite:///{(data_dir / "game.db").as_posix()}'))
    monkeypatch.setattr(main, 'app_settings', SimpleNamespace(
        data_dir=data_dir, cases_dir=data_dir / 'cases',
        investigations_dir=data_dir / 'investigations'))
    app = FastAPI(lifespan=main.lifespan)
    app.mount('/media', StaticFiles(directory=media))
    for _ in range(2):
        with TestClient(app) as client:
            response = client.get('/media/tutorial_001/character_王建国.png')
            assert response.status_code == 200
            assert response.headers['content-type'] == 'image/png'
            assert response.content == b'\x89PNG\r\n\x1a\nportrait'
            assert existing.read_bytes() == b'player-owned-scene'
