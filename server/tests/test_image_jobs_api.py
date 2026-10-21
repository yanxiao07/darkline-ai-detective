import asyncio

from fastapi import FastAPI
import httpx

from src.agent import image_generator
from src.config import settings
from src.db.engine import get_db
from src.routes import cases
from src.services.image_jobs import ImageJobs
from tests.test_case_publication import database
from tests.test_case_validator import make_case
from tests.test_image_write_coordination import CONFIG, asset


async def setup_api(tmp_path, monkeypatch):
    from src import config
    engine, sessions, store = await database(tmp_path)
    case = make_case()
    case.briefing = ''
    async with sessions() as db: await store.save_case(db, case)
    monkeypatch.setattr(cases, 'case_service', store)
    jobs = ImageJobs()
    monkeypatch.setattr(cases, 'image_jobs', jobs)
    monkeypatch.setattr(settings, 'data_dir', tmp_path)
    monkeypatch.setattr(config, 'get_image_llm_config', lambda: CONFIG)
    monkeypatch.setattr(config, 'get_pexels_config', lambda: {})
    monkeypatch.setattr(config, 'get_llm_config', lambda: {})
    app = FastAPI()
    app.include_router(cases.router)
    async def db():
        async with sessions() as session: yield session
    app.dependency_overrides[get_db] = db
    return app, engine, sessions, store, case, jobs


def test_retry_http_response_is_durable_and_duplicates_do_not_request_more_images(tmp_path, monkeypatch):
    async def run():
        app, engine, sessions, store, case, jobs = await setup_api(tmp_path, monkeypatch)
        started, release = asyncio.Event(), asyncio.Event()
        calls = []
        async def generate(config, prompt, path, size=None):
            calls.append(path.stem)
            started.set()
            await release.wait()
            return asset(path)
        monkeypatch.setattr(image_generator, 'generate_image', generate)
        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
                first = await client.post(f'/api/cases/{case.id}/images/retry')
                assert first.status_code == 200
                assert first.json()['image_generation']['status'] == 'running'
                assert first.json()['image_generation']['revision'] >= 1
                assert 'job_id' not in first.json()['image_generation']
                await started.wait()
                again = await asyncio.gather(*[client.post(f'/api/cases/{case.id}/images/retry') for _ in range(2)])
                assert all(response.status_code == 200 for response in again)
                assert len(calls) == 1
                # Publication replay coordinates with in-progress media writes.
                async with sessions() as db: await store.save_case(db, case)
                job = next(iter(jobs.active.values()))
                release.set()
                await job.task
                latest = await client.get(f'/api/cases/{case.id}')
                assert latest.status_code == 200
                assert latest.json()['image_generation']['status'] == 'completed'
                assert latest.json()['characters'][0]['portrait_url']
        finally:
            await jobs.shutdown()
            await engine.dispose()
    asyncio.run(asyncio.wait_for(run(), timeout=3))


def test_delete_cancels_owned_work_before_removing_archive(tmp_path, monkeypatch):
    async def run():
        app, engine, _, store, case, jobs = await setup_api(tmp_path, monkeypatch)
        cancelled = asyncio.Event()
        async def generate(*args, **kwargs):
            try: await asyncio.Event().wait()
            finally: cancelled.set()
        monkeypatch.setattr(image_generator, 'generate_image', generate)
        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
                assert (await client.post(f'/api/cases/{case.id}/images/retry')).status_code == 200
                await asyncio.sleep(0)
                response = await client.delete(f'/api/cases/{case.id}')
                assert response.status_code == 200
                assert cancelled.is_set()
                assert store.archive.read(case.id) is None
                assert not jobs.active
        finally:
            await jobs.shutdown()
            await engine.dispose()
    asyncio.run(asyncio.wait_for(run(), timeout=3))


def test_retry_reports_initial_storage_failure_without_exposing_details_or_spending(tmp_path, monkeypatch):
    async def run():
        from pathlib import Path
        app, engine, _, store, case, jobs = await setup_api(tmp_path, monkeypatch)
        before = store.archive.path(case.id).read_bytes()
        calls = []
        async def generate(*args, **kwargs): calls.append('called')
        monkeypatch.setattr(image_generator, 'generate_image', generate)
        def fail(*args): raise OSError('PRIVATE_FILESYSTEM_DETAILS')
        monkeypatch.setattr(Path, 'replace', fail)
        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
                response = await client.post(f'/api/cases/{case.id}/images/retry')
                assert response.status_code == 503
                assert 'PRIVATE_FILESYSTEM_DETAILS' not in response.text
                assert calls == []
                assert store.archive.path(case.id).read_bytes() == before
        finally:
            await jobs.shutdown()
            await engine.dispose()
    asyncio.run(asyncio.wait_for(run(), timeout=3))


def test_malformed_archive_id_is_rejected_at_http_boundary(tmp_path, monkeypatch):
    async def run():
        app, engine, _, _, _, jobs = await setup_api(tmp_path, monkeypatch)
        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
                assert (await client.get('/api/cases/invalid.id')).status_code == 422
                assert (await client.post('/api/cases/invalid.id/images/retry')).status_code == 422
        finally:
            await jobs.shutdown()
            await engine.dispose()
    asyncio.run(run())
