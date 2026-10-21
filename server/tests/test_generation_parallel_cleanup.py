import asyncio

import pytest

from src.agent.case_generator import CaseGenerator
from src.agent.case_generation_workflow import CaseGenerationWorkflow
from src.models.case import Difficulty


def test_parallel_site_failure_cancels_and_awaits_sibling_before_returning():
    async def run():
        generator = CaseGenerator.__new__(CaseGenerator)
        started, cancelled = asyncio.Event(), asyncio.Event()
        async def model(system, user, **kwargs):
            if kwargs['stage'] == 'site:chat':
                started.set()
                try:
                    await asyncio.Event().wait()
                finally:
                    cancelled.set()
            await started.wait()
            raise TimeoutError('site failed')
        generator._agenerate = model
        with pytest.raises(TimeoutError):
            await generator._build_sites_parallel({}, [], [], relevant_sites=['chat', 'email'])
        # Assert before asyncio.run performs its own final pending-task cleanup.
        assert cancelled.is_set()
    asyncio.run(run())


def test_failed_site_is_reported_instead_of_last_started_parallel_site():
    class Generator:
        current_step = 'site:police_db'
        async def generate_case(self, **kwargs):
            error = TimeoutError('provider failed')
            error.add_note('generation_step=site:chat')
            raise error
    async def publish(**kwargs): raise AssertionError('Failure must not publish')
    workflow = CaseGenerationWorkflow(Generator(), publish)
    result = asyncio.run(workflow.run(difficulty=Difficulty.EASY))
    assert result['failed_step'] == 'site:chat'


def test_website_requests_have_bounded_concurrency():
    from tests.test_generation_recipe_gate import offline_generator
    generator, _, _ = offline_generator(Difficulty.HARD)
    original = generator._agenerate
    active = peak = 0
    async def generate(system, user, **kwargs):
        nonlocal active, peak
        if not kwargs['stage'].startswith('site:'):
            return await original(system, user, **kwargs)
        active += 1
        peak = max(peak, active)
        try:
            await asyncio.sleep(0)
            return await original(system, user, **kwargs)
        finally:
            active -= 1
    generator._agenerate = generate
    asyncio.run(generator.generate_case(Difficulty.HARD))
    assert 1 < peak <= 3


def test_authoring_deadline_fails_without_publishing_or_restarting():
    class Generator:
        calls = 0
        async def generate_case(self, **kwargs):
            self.calls += 1
            await asyncio.Event().wait()
    async def publish(**kwargs): raise AssertionError('Timeout must not publish')
    generator = Generator()
    runner = CaseGenerationWorkflow(generator, publish)
    runner.AUTHORING_TIMEOUT_SECONDS = 0.01
    async def bounded():
        return await asyncio.wait_for(runner.run(difficulty=Difficulty.EASY), timeout=0.2)
    result = asyncio.run(bounded())
    assert result['stage'] == 'failed'
    assert result['error_type'] == 'TimeoutError'
    assert result['retryable']
    assert generator.calls == 1
