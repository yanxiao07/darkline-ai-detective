"""Own optional image tasks until completion, cancellation, or application shutdown."""
import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
import json
import logging
from pathlib import Path


@dataclass
class ImageJob:
    started: asyncio.Event = field(default_factory=asyncio.Event)
    ready: bool = False
    error_type: str | None = None
    task: asyncio.Task | None = None

    def mark_started(self):
        self.ready = True
        self.started.set()


class ImageJobs:
    def __init__(self):
        self.active: dict[str, ImageJob] = {}
        self.closing = False

    def start(self):
        self.closing = False

    def submit(self, key: str, worker: Callable[[Callable[[], None]], Awaitable[int]]) -> ImageJob:
        if self.closing:
            raise RuntimeError('Image jobs are shutting down')
        existing = self.active.get(key)
        if existing and not existing.task.done():
            return existing
        job = ImageJob()

        async def run():
            try:
                return await worker(job.mark_started)
            except asyncio.CancelledError:
                raise
            except Exception as error:
                job.error_type = type(error).__name__
                logging.getLogger(__name__).warning(json.dumps({
                    'event': 'images.background_failed', 'case_id': Path(key).stem,
                    'error_type': job.error_type}))
                return 0
            finally:
                job.started.set()  # Release a caller waiting on failed initialization.

        # asyncio keeps weak references; this registry owns tasks until drained.
        # https://docs.python.org/3.11/library/asyncio-task.html#asyncio.create_task
        job.task = asyncio.create_task(run())
        self.active[key] = job
        def forget(task):
            if self.active.get(key) is job:
                self.active.pop(key)
            job.started.set()  # Also handle cancellation before the first instruction.
        job.task.add_done_callback(forget)
        return job

    async def cancel(self, key: str):
        if job := self.active.get(key):
            job.task.cancel()
            await asyncio.gather(job.task, return_exceptions=True)

    async def shutdown(self):
        self.closing = True
        tasks = [job.task for job in self.active.values()]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        self.active.clear()


image_jobs = ImageJobs()
