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
    workflow.MAX_GENERATION_ATTEMPTS = 1
    result = asyncio.run(workflow.run(difficulty=Difficulty.EASY))
    assert result['failed_step'] == 'site:chat'
