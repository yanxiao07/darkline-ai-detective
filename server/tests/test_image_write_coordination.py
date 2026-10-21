import asyncio
from copy import deepcopy
from pathlib import Path

import pytest

from src.agent import image_generator
from src.services.case_archive import CaseArchive
from tests.test_case_validator import make_case


CONFIG = {'enabled': True, 'api_key': 'offline', 'base_url': 'https://example.invalid', 'model': 'test'}


def setup_archive(tmp_path, *, people=1):
    case = make_case().model_dump()
    case['briefing'] = ''
    if people == 2:
        case['characters'].append({**case['characters'][0], 'id': 'person-2', 'name': 'Li Lan'})
    archive = CaseArchive(tmp_path / 'cases')
    archive.write(case['id'], case)
    return archive, case


def asset(path):
    return image_generator.ImageResult(url=f'/media/case-1/{path.name}',
        source={'provider': 'image_llm', 'model': 'test'},
        usage={'input_tokens': 10, 'output_tokens': 0, 'total_tokens': 10, 'usage_source': 'provider'})


def test_retry_reads_latest_assets_before_spending_on_a_stale_snapshot(tmp_path, monkeypatch):
    archive, old = setup_archive(tmp_path)
    latest = deepcopy(old)
    latest['characters'][0]['portrait_url'] = '/media/newer.png'
    latest['clues'][0]['analysis'] = 'A newer authored analysis'
    archive.write(old['id'], latest)
    calls = []
    async def forbidden(*args):
        calls.append('called')
        raise AssertionError('Already completed asset must not be requested again')
    monkeypatch.setattr(image_generator, 'generate_image', forbidden)
    assert asyncio.run(image_generator.generate_case_images(old, CONFIG, tmp_path / 'images')) == 0
    assert archive.read(old['id'])['characters'][0]['portrait_url'] == '/media/newer.png'
    assert archive.read(old['id'])['clues'][0]['analysis'] == 'A newer authored analysis'
    assert calls == []


def test_two_completions_merge_into_newer_archive_facts(tmp_path, monkeypatch):
    async def run():
        archive, case = setup_archive(tmp_path, people=2)
        started, release = asyncio.Event(), asyncio.Event()
        calls = []
        async def generate(config, prompt, path, size=None):
            calls.append(path.stem)
            if len(calls) == 2: started.set()
            await release.wait()
            return asset(path)
        monkeypatch.setattr(image_generator, 'generate_image', generate)
        task = asyncio.create_task(image_generator.generate_case_images(case, CONFIG, tmp_path / 'images'))
        await started.wait()
        async with archive.lease(case['id']):
            current = archive.read(case['id'])
            current['title'] = 'The newer title'
            current['clues'][0]['analysis'] = 'A newer analysis'
            current['scene_images'] = [{'url': '/media/manual.png', 'caption': 'A separate scene'}]
            archive.write(case['id'], current)
        release.set()
        assert await task == 2
        saved = archive.read(case['id'])
        assert saved['title'] == 'The newer title'
        assert saved['clues'][0]['analysis'] == 'A newer analysis'
        assert saved['scene_images'][0]['url'] == '/media/manual.png'
        assert all(person['portrait_url'] for person in saved['characters'])
        assert saved['image_generation']['usage']['total_tokens'] == 20
    asyncio.run(asyncio.wait_for(run(), timeout=2))


def test_repeated_retry_while_running_is_coalesced_before_provider_calls(tmp_path, monkeypatch):
    async def run():
        _, case = setup_archive(tmp_path)
        started, release = asyncio.Event(), asyncio.Event()
        calls = []
        async def generate(config, prompt, path, size=None):
            calls.append(path.stem)
            started.set()
            await release.wait()
            return asset(path)
        monkeypatch.setattr(image_generator, 'generate_image', generate)
        first = asyncio.create_task(image_generator.generate_case_images(deepcopy(case), CONFIG, tmp_path / 'images'))
        await started.wait()
        try:
            assert await asyncio.wait_for(image_generator.generate_case_images(
                deepcopy(case), CONFIG, tmp_path / 'images'), timeout=0.2) == 0
        finally:
            release.set()
            await first
        assert len(calls) == 1
    asyncio.run(asyncio.wait_for(run(), timeout=2))


def test_fast_completion_is_saved_before_slow_sibling_and_survives_cancellation(tmp_path, monkeypatch):
    async def run():
        archive, case = setup_archive(tmp_path, people=2)
        slow_started, slow_cancelled = asyncio.Event(), asyncio.Event()
        async def generate(config, prompt, path, size=None):
            if path.stem.endswith('Li Lan'):
                slow_started.set()
                try: await asyncio.Event().wait()
                finally: slow_cancelled.set()
            return asset(path)
        monkeypatch.setattr(image_generator, 'generate_image', generate)
        task = asyncio.create_task(image_generator.generate_case_images(case, CONFIG, tmp_path / 'images'))
        await slow_started.wait()
        async def wait_for_saved():
            while archive.read(case['id'])['image_generation']['completed'] != 1:
                await asyncio.sleep(0.005)
        try:
            await asyncio.wait_for(wait_for_saved(), timeout=0.3)
        finally:
            task.cancel()
            with pytest.raises(asyncio.CancelledError): await task
        saved = archive.read(case['id'])
        assert slow_cancelled.is_set()
        assert saved['characters'][0]['portrait_url']
        assert saved['image_generation']['completed'] == 1
        assert saved['image_generation']['failed'] == 1
        assert saved['image_generation']['status'] == 'completed_with_failures'
    asyncio.run(asyncio.wait_for(run(), timeout=2))


def test_one_provider_exception_keeps_the_other_success_and_does_not_store_secrets(tmp_path, monkeypatch):
    archive, case = setup_archive(tmp_path, people=2)
    async def generate(config, prompt, path, size=None):
        if path.stem.endswith('Li Lan'): raise RuntimeError('PRIVATE_PROVIDER_CREDENTIAL')
        return asset(path)
    monkeypatch.setattr(image_generator, 'generate_image', generate)
    assert asyncio.run(image_generator.generate_case_images(case, CONFIG, tmp_path / 'images')) == 1
    job = archive.read(case['id'])['image_generation']
    assert job['completed'] == 1 and job['failed'] == 1
    assert 'PRIVATE_PROVIDER_CREDENTIAL' not in archive.path(case['id']).read_text(encoding='utf-8')


def test_delete_during_generation_cannot_be_undone_by_late_completion(tmp_path, monkeypatch):
    async def run():
        archive, case = setup_archive(tmp_path)
        started, release = asyncio.Event(), asyncio.Event()
        async def generate(config, prompt, path, size=None):
            started.set()
            await release.wait()
            return asset(path)
        monkeypatch.setattr(image_generator, 'generate_image', generate)
        task = asyncio.create_task(image_generator.generate_case_images(case, CONFIG, tmp_path / 'images'))
        await started.wait()
        async with archive.lease(case['id']): archive.path(case['id']).unlink()
        release.set()
        await task
        assert archive.read(case['id']) is None
    asyncio.run(asyncio.wait_for(run(), timeout=2))


def test_initial_replace_failure_keeps_old_json_and_does_not_call_provider(tmp_path, monkeypatch):
    archive, case = setup_archive(tmp_path)
    before = archive.path(case['id']).read_bytes()
    async def forbidden(*args): raise AssertionError('No provider call before durable job initialization')
    monkeypatch.setattr(image_generator, 'generate_image', forbidden)
    def fail(*args): raise OSError('replace denied')
    monkeypatch.setattr(Path, 'replace', fail)
    with pytest.raises(OSError):
        asyncio.run(image_generator.generate_case_images(case, CONFIG, tmp_path / 'images'))
    assert archive.path(case['id']).read_bytes() == before


def test_retry_only_requests_failed_target_and_preserves_prior_usage(tmp_path, monkeypatch):
    archive, case = setup_archive(tmp_path, people=2)
    calls = []
    async def first(config, prompt, path, size=None):
        return None if path.stem.endswith('Li Lan') else asset(path)
    monkeypatch.setattr(image_generator, 'generate_image', first)
    assert asyncio.run(image_generator.generate_case_images(case, CONFIG, tmp_path / 'images')) == 1
    case_before_retry_revision = archive.read(case['id'])['image_generation']['revision']
    async def retry(config, prompt, path, size=None):
        calls.append(path.stem)
        return asset(path)
    monkeypatch.setattr(image_generator, 'generate_image', retry)
    assert asyncio.run(image_generator.generate_case_images(case, CONFIG, tmp_path / 'images')) == 1
    assert calls == ['character_Li Lan']
    job = archive.read(case['id'])['image_generation']
    assert job['completed'] == 2 and job['failed'] == 0
    assert job['usage']['total_tokens'] == 20
    assert job['usage']['unknown_attempts'] == 1
    assert [task['attempts'] for task in job['tasks']] == [1, 2]
    assert job['revision'] > case_before_retry_revision


def test_changed_source_record_rejects_late_picture_and_keeps_latest_text(tmp_path, monkeypatch):
    async def run():
        archive, case = setup_archive(tmp_path)
        case['characters'] = []
        block = case['sites'][0]['content_blocks'][0]
        block['metadata'] = {'image_description': 'Original source frame'}
        archive.write(case['id'], case)
        started, release = asyncio.Event(), asyncio.Event()
        async def generate(config, prompt, path, size=None):
            started.set()
            await release.wait()
            return asset(path)
        monkeypatch.setattr(image_generator, 'generate_image', generate)
        task = asyncio.create_task(image_generator.generate_case_images(case, CONFIG, tmp_path / 'images'))
        await started.wait()
        current = archive.read(case['id'])
        current['sites'][0]['content_blocks'][0]['raw_content'] = 'Revised original record'
        archive.write(case['id'], current)
        release.set()
        await task
        saved = archive.read(case['id'])
        block = saved['sites'][0]['content_blocks'][0]
        assert block['raw_content'] == 'Revised original record'
        assert 'image_url' not in block['metadata']
        assert saved['image_generation']['tasks'][0]['error'] == 'image_source_changed'
    asyncio.run(asyncio.wait_for(run(), timeout=2))


def test_superseded_force_job_cannot_overwrite_newer_job_or_existing_image_bytes(tmp_path, monkeypatch):
    async def run():
        archive, case = setup_archive(tmp_path)
        existing_path = tmp_path / 'images' / case['id'] / 'character_Lin Mei.png'
        existing_path.parent.mkdir(parents=True)
        existing_path.write_bytes(b'original-image')
        case['characters'][0]['portrait_url'] = '/media/case-1/character_Lin Mei.png'
        archive.write(case['id'], case)
        started, release = asyncio.Event(), asyncio.Event()
        async def generate(config, prompt, path, size=None):
            started.set()
            await release.wait()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b'late-image')
            return image_generator.ImageResult(url=image_generator._media_url(path))
        monkeypatch.setattr(image_generator, 'generate_image', generate)
        task = asyncio.create_task(image_generator.generate_case_images(case, CONFIG, tmp_path / 'images', force_generate=True))
        await started.wait()
        newer = archive.read(case['id'])
        newer['image_generation'] = {'job_id': 'newer-owner', 'status': 'completed', 'tasks': []}
        archive.write(case['id'], newer)
        release.set()
        await task
        assert archive.read(case['id'])['image_generation']['job_id'] == 'newer-owner'
        assert existing_path.read_bytes() == b'original-image'
    asyncio.run(asyncio.wait_for(run(), timeout=2))


def test_persisted_media_url_points_to_the_scoped_file_written_by_the_actual_adapter(tmp_path, monkeypatch):
    from tests.test_image_generator import FakeAsyncClient
    monkeypatch.setattr(image_generator.httpx, 'AsyncClient', lambda **kwargs: FakeAsyncClient())
    archive, case = setup_archive(tmp_path)
    assert asyncio.run(image_generator.generate_case_images(case, CONFIG, tmp_path / 'images')) == 1
    url = archive.read(case['id'])['characters'][0]['portrait_url']
    assert '/image-job-' in url
    path = tmp_path / 'images' / url.removeprefix('/media/')
    assert path.read_bytes() == b'image-bytes'


def test_stock_success_does_not_erase_known_or_unknown_model_cost_from_an_earlier_attempt():
    usage = image_generator.summarize_image_usage([{'status': 'completed', 'source': {'provider': 'pexels'},
        'usage': {'input_tokens': 10, 'total_tokens': 10, 'requests': 1, 'usage_source': 'provider'},
        'unknown_attempts': 1, 'has_model_usage': True}], 'test')
    assert usage['total_tokens'] == 10 and usage['requests'] == 1
    assert usage['unknown_attempts'] == 1
    assert usage['successful_requests'] == 0


def test_untrusted_target_filename_is_rejected_before_any_image_request(tmp_path, monkeypatch):
    case = {'id': 'case-1', 'characters': [{'name': '../../../outside'}], 'sites': []}
    calls = []
    async def generate(*args): calls.append('called')
    monkeypatch.setattr(image_generator, 'generate_image', generate)
    with pytest.raises(ValueError):
        asyncio.run(image_generator.generate_case_images(case, CONFIG, tmp_path / 'images'))
    assert calls == []
