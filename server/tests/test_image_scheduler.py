import asyncio

import pytest

from src.agent import image_generator
from src.services.case_archive import CaseArchive


CONFIG = {'enabled': True, 'api_key': 'offline', 'base_url': 'https://example.invalid', 'model': 'test'}


def test_available_image_slot_starts_next_target_before_slow_sibling_finishes(tmp_path, monkeypatch):
    async def run():
        case = {
            'id': 'scheduler-case', 'briefing': '', 'sites': [],
            'characters': [{'id': f'person-{index}', 'name': f'Person {index}'} for index in range(5)],
        }
        archive = CaseArchive(tmp_path / 'cases')
        archive.write(case['id'], case)
        first_three_started, release_fast = asyncio.Event(), asyncio.Event()
        fourth_started, release_slow = asyncio.Event(), asyncio.Event()
        started = []
        active = peak_active = 0

        async def generate(config, prompt, path, size=None):
            nonlocal active, peak_active
            active += 1
            peak_active = max(peak_active, active)
            started.append(path.stem)
            if len(started) == 3:
                first_three_started.set()
            if path.stem == 'character_Person 3':
                # A slot is reusable only after its previous image is saved.
                saved = archive.read(case['id'])
                assert saved['image_generation']['completed'] >= 1
                fourth_started.set()
            try:
                if path.stem in {'character_Person 1', 'character_Person 2'}:
                    await release_fast.wait()
                else:
                    await release_slow.wait()
                return image_generator.ImageResult(url=f'/media/{case["id"]}/{path.name}')
            finally:
                active -= 1

        monkeypatch.setattr(image_generator, 'generate_image', generate)
        job = asyncio.create_task(image_generator.generate_case_images(case, CONFIG, tmp_path / 'images'))
        try:
            await asyncio.wait_for(first_three_started.wait(), timeout=2)
            release_fast.set()
            # Timeout guards deadlock; there is no elapsed-time performance assertion.
            await asyncio.wait_for(fourth_started.wait(), timeout=2)
            assert not release_slow.is_set()
            assert not job.done()
        finally:
            release_fast.set()
            release_slow.set()
            await job

        assert peak_active == 3
        assert len(started) == len(set(started)) == 5
        saved = archive.read(case['id'])
        assert saved['image_generation']['status'] == 'completed'
        assert saved['image_generation']['completed'] == 5
        assert all(task['attempts'] == 1 for task in saved['image_generation']['tasks'])

    asyncio.run(asyncio.wait_for(run(), timeout=5))


def test_cancelling_image_workers_drains_active_calls_without_starting_queued_targets(tmp_path, monkeypatch):
    async def run():
        case = {
            'id': 'cancelled-scheduler', 'briefing': '', 'sites': [],
            'characters': [{'id': f'person-{index}', 'name': f'Person {index}'} for index in range(5)],
        }
        archive = CaseArchive(tmp_path / 'cases')
        archive.write(case['id'], case)
        first_three_started = asyncio.Event()
        started, drained = [], []

        async def generate(config, prompt, path, size=None):
            started.append(path.stem)
            if len(started) == 3:
                first_three_started.set()
            try:
                await asyncio.Event().wait()
            finally:
                drained.append(path.stem)

        monkeypatch.setattr(image_generator, 'generate_image', generate)
        job = asyncio.create_task(image_generator.generate_case_images(case, CONFIG, tmp_path / 'images'))
        try:
            await asyncio.wait_for(first_three_started.wait(), timeout=2)
        finally:
            job.cancel()
            with pytest.raises(asyncio.CancelledError):
                await job

        assert len(started) == 3
        assert sorted(drained) == sorted(started)
        saved = archive.read(case['id'])
        tasks = saved['image_generation']['tasks']
        assert saved['image_generation']['status'] == 'completed_with_failures'
        assert saved['image_generation']['failed'] == 5
        assert [task['attempts'] for task in tasks] == [1, 1, 1, 0, 0]
        assert [task['unknown_attempts'] for task in tasks] == [1, 1, 1, 0, 0]
        assert all(task['error'] == 'image_generation_interrupted' for task in tasks)

    asyncio.run(asyncio.wait_for(run(), timeout=5))
