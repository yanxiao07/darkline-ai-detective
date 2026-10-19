import asyncio
import json
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine

from src import main
from src.db.models import Base, CaseRecord, InvestigationRecord


@pytest.mark.parametrize('bundled', [False, True])
@pytest.mark.parametrize('existing', [False, True])
def test_startup_registers_fixed_case_once_and_preserves_player_content_and_progress(tmp_path, monkeypatch, bundled, existing):
    server = Path(__file__).parents[1]
    data_dir = tmp_path / 'player-data'
    cases = data_dir / 'cases'
    cases.mkdir(parents=True)
    authored = json.loads((server / 'seed/cases/short_001.json').read_text(encoding='utf-8'))
    if bundled:
        bundle = tmp_path / 'bundle'
        seed = bundle / 'seed'
        (seed / 'cases').mkdir(parents=True)
        shutil.copyfile(server / 'data/cases/tutorial_001.json', seed / 'tutorial_001.json')
        authored['title'] = '来自发行种子的短案'
        (seed / 'cases/short_001.json').write_text(json.dumps(authored), encoding='utf-8')
        monkeypatch.setattr(main, 'BUNDLE_DIR', bundle)
    if existing:
        authored['title'] = '玩家保留的案卷'
        (cases / 'short_001.json').write_text(json.dumps(authored), encoding='utf-8')
        original = (cases / 'short_001.json').read_bytes()
    engine = create_async_engine(f'sqlite+aiosqlite:///{(data_dir / "game.db").as_posix()}')
    monkeypatch.setattr(main, 'engine', engine)
    monkeypatch.setattr(main, 'app_settings', SimpleNamespace(
        data_dir=data_dir, cases_dir=cases, investigations_dir=data_dir / 'investigations'))

    async def run():
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
            await connection.execute(InvestigationRecord.__table__.insert().values(
                id='saved-short', case_id='short_001', phase='exploration',
                discovered_clue_ids='["short_clue_02"]', board_clues='[{"clueId":"short_clue_02","x":12,"y":34}]'))
        for _ in range(2):
            async with main.lifespan(main.app):
                assert (cases / 'short_001.json').is_file()
                if existing: assert (cases / 'short_001.json').read_bytes() == original
                async with engine.connect() as connection:
                    row = (await connection.execute(select(CaseRecord.__table__).where(CaseRecord.id == 'short_001'))).mappings().one()
                    assert row['title'] == authored['title']
                    assert row['clue_count'] == len(authored['clues'])
                    progress = (await connection.execute(select(InvestigationRecord.__table__).where(InvestigationRecord.id == 'saved-short'))).mappings().one()
                    assert progress['discovered_clue_ids'] == '["short_clue_02"]'
                    assert json.loads(progress['board_clues'])[0]['x'] == 12
    asyncio.run(run())
