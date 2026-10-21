import asyncio

import pytest

from src.services.image_jobs import ImageJobs


def test_duplicate_submission_retains_one_owned_background_task():
    async def run():
        jobs = ImageJobs()
        release = asyncio.Event()
        calls = []
        async def worker(started):
            calls.append('called')
            started()
            await release.wait()
            return 1
        first = jobs.submit('case-1', worker)
        second = jobs.submit('case-1', worker)
        assert first is second
        await first.started.wait()
        assert first.ready and calls == ['called']
        release.set()
        assert await first.task == 1
        await asyncio.sleep(0)
        assert not jobs.active
    asyncio.run(run())


def test_shutdown_waits_for_cancelled_worker_cleanup_and_allows_next_lifespan():
    async def run():
        jobs = ImageJobs()
        cleaned = asyncio.Event()
        async def worker(started):
            started()
            try: await asyncio.Event().wait()
            finally: cleaned.set()
        job = jobs.submit('case-1', worker)
        await job.started.wait()
        await jobs.shutdown()
        assert cleaned.is_set() and not jobs.active
        with pytest.raises(RuntimeError): jobs.submit('case-2', worker)
        jobs.start()
        another = jobs.submit('case-2', worker)
        await another.started.wait()
        await jobs.cancel('case-2')
        assert another.task.cancelled()
    asyncio.run(run())


def test_start_failure_is_observed_without_leaking_provider_exception(caplog):
    async def run():
        jobs = ImageJobs()
        async def worker(started): raise OSError('PRIVATE_PROVIDER_CREDENTIAL')
        job = jobs.submit('case-1', worker)
        await job.started.wait()
        assert not job.ready
        assert job.error_type == 'OSError'
        await job.task
    asyncio.run(run())
    assert 'PRIVATE_PROVIDER_CREDENTIAL' not in caplog.text


def test_cancel_before_worker_starts_releases_initialization_waiters():
    async def run():
        jobs = ImageJobs()
        async def forbidden(started): raise AssertionError('Cancelled before execution')
        job = jobs.submit('case-1', forbidden)
        await jobs.shutdown()
        await asyncio.wait_for(job.started.wait(), timeout=0.2)
        assert not job.ready and job.task.cancelled()
    asyncio.run(run())
