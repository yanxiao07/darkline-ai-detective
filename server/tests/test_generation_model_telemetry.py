import asyncio
import json
import logging
from types import SimpleNamespace

import pytest

from src.agent.case_generator import CaseGenerator
from src.models.case import Difficulty


def test_hard_skeleton_has_budget_to_finish_a_reply_past_3072_tokens(monkeypatch):
    timeouts = []
    request = []
    timeout = asyncio.timeout

    def record_timeout(seconds):
        timeouts.append(seconds)
        return timeout(seconds)

    async def invoke(messages, *, config):
        return SimpleNamespace(content='{"title":"完整大纲"}',
            usage_metadata={'input_tokens': 2468, 'output_tokens': 3321, 'total_tokens': 5789,
                            'output_token_details': {'reasoning': 2450}},
            response_metadata={'finish_reason': 'stop'})

    def bind(**kwargs):
        request.append(kwargs['max_tokens'])
        return SimpleNamespace(ainvoke=invoke)

    monkeypatch.setattr(asyncio, 'timeout', record_timeout)
    generator = CaseGenerator.__new__(CaseGenerator)
    generator.llm = SimpleNamespace(bind=bind)
    generator.stage_usage = []
    budget = generator._stage_budget('skeleton', Difficulty.HARD)

    assert asyncio.run(generator._agenerate('rules', 'data', stage='skeleton', max_tokens=budget))
    assert 3321 <= request[0] == 6144
    assert timeouts == [360]
    assert generator.stage_usage[0]['reasoning_tokens'] == 2450


@pytest.mark.parametrize(('stage', 'budget', 'expected'), [
    ('clues', 10240, 480),
    ('clues:retry', 8192, 480),
    ('clues:sources', 10240, 480),
    ('clues:sources:retry', 10240, 480),
    ('clues', 6144, 240),
    ('clues:provenance-repair', 3072, 240),
])
def test_clue_request_timeout_accounts_for_large_outputs(monkeypatch, stage, budget, expected):
    timeouts = []
    timeout = asyncio.timeout

    def record_timeout(seconds):
        timeouts.append(seconds)
        return timeout(seconds)

    async def invoke(*args, **kwargs):
        return SimpleNamespace(content='{}', usage_metadata={})

    monkeypatch.setattr(asyncio, 'timeout', record_timeout)
    generator = CaseGenerator.__new__(CaseGenerator)
    generator.llm = SimpleNamespace(bind=lambda **kwargs: SimpleNamespace(ainvoke=invoke))
    generator.stage_usage = []
    asyncio.run(generator._agenerate('rules', 'data', stage=stage, max_tokens=budget))

    assert timeouts == [expected]


@pytest.mark.parametrize('fails', [False, True])
def test_model_call_records_known_or_unknown_usage_without_logging_provider_secrets(caplog, fails):
    run_id = 'f' * 32
    async def invoke(messages, *, config):
        assert config['metadata']['run_id'] == run_id
        if fails:
            raise TimeoutError('PRIVATE_PROVIDER_CREDENTIAL')
        return SimpleNamespace(content='{}', usage_metadata={'input_tokens': 12, 'output_tokens': 4, 'total_tokens': 16})
    generator = CaseGenerator.__new__(CaseGenerator)
    generator.llm = SimpleNamespace(ainvoke=invoke)
    generator.stage_usage = []
    generator.run_id = run_id
    caplog.set_level(logging.INFO, logger='src.agent.case_generator')
    if fails:
        with pytest.raises(TimeoutError):
            asyncio.run(generator._agenerate('rules', 'data', stage='clues'))
    else:
        assert asyncio.run(generator._agenerate('rules', 'data', stage='clues')) == '{}'
    usage = generator.stage_usage[0]
    assert usage['usage_source'] == ('unavailable' if fails else 'provider')
    assert usage['total_tokens'] == (0 if fails else 16)
    assert usage['duration_ms'] >= 0
    assert 'PRIVATE_PROVIDER_CREDENTIAL' not in caplog.text
    event = json.loads(next(r.message for r in caplog.records if r.name == 'src.agent.case_generator'))
    assert event['run_id'] == run_id and event['step'] == 'clues'


@pytest.mark.parametrize(('stage', 'expected'), [('validate', True), ('clues:sources', True), ('timeline', False)])
def test_json_mode_is_only_bound_for_object_stages(stage, expected):
    requests = []

    async def invoke(*args, **kwargs):
        return SimpleNamespace(content='{}', usage_metadata={})

    def bind(**kwargs):
        requests.append(kwargs)
        return SimpleNamespace(ainvoke=invoke)

    generator = CaseGenerator.__new__(CaseGenerator)
    generator.llm = SimpleNamespace(bind=bind)
    generator.use_json_object = True
    generator.stage_usage = []
    asyncio.run(generator._agenerate('JSON', 'data', stage=stage, max_tokens=3072))
    assert requests[0].get('response_format') == ({'type': 'json_object'} if expected else None)
