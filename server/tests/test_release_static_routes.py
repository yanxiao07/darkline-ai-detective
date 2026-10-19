from fastapi.testclient import TestClient

from src.main import app


def test_clean_bundled_startup_exposes_the_fixed_case_and_can_start_it_offline(tmp_path, monkeypatch):
    from pathlib import Path
    from types import SimpleNamespace
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from src import main
    from src.db.engine import get_db
    from src.release_seed import stage_release_seed
    from src.services.case_service import case_service

    server = Path(__file__).resolve().parents[1]
    bundle = tmp_path / 'bundle'
    stage_release_seed(server, bundle / 'seed')
    data = tmp_path / 'player-data'
    data.mkdir()
    engine = create_async_engine(f'sqlite+aiosqlite:///{(data / "game.db").as_posix()}')
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    async def database():
        async with sessions() as session:
            yield session
    monkeypatch.setattr(main, 'BUNDLE_DIR', bundle)
    monkeypatch.setattr(main, 'engine', engine)
    monkeypatch.setattr(main, 'app_settings', SimpleNamespace(
        data_dir=data, cases_dir=data / 'cases', investigations_dir=data / 'investigations'))
    monkeypatch.setattr(case_service, 'cases_dir', data / 'cases')
    monkeypatch.setattr(case_service, '_cache', {})
    monkeypatch.setitem(app.dependency_overrides, get_db, database)
    with TestClient(app) as client:
        assert any(case['id'] == 'short_001' for case in client.get('/api/cases').json()['cases'])
        case = client.get('/api/cases/short_001').json()
        assert case['verdict']['mode'] == 'local' and not case['is_tutorial']
        assert case['timeline'] == []
        assert 'evidence_sets' not in str(case)
        started = client.post('/api/cases/short_001/investigate')
        assert started.status_code == 200
        assert started.json()['total_clues'] == 12


def test_health_route_remains_an_api_response_when_web_fallback_is_enabled():
    response = TestClient(app).get("/api/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
