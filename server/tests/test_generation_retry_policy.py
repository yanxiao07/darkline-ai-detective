import asyncio
from types import SimpleNamespace

import httpx
import pytest

from src.agent.case_generator import CaseGenerator


@pytest.mark.parametrize('error,expected_calls', [
    (TimeoutError('temporary'), 2),
    (httpx.ConnectError('offline'), 2),
    (ValueError('invalid JSON'), 1),
    (RuntimeError('programming error'), 1),
    (asyncio.CancelledError(), 1),
])
def test_only_retry_the_failed_transport_call(monkeypatch, error, expected_calls):
    calls = []
    async def invoke(*args, **kwargs):
        calls.append('clues')
        raise error
    async def no_wait(*args): pass
    monkeypatch.setattr(asyncio, 'sleep', no_wait)
    generator = CaseGenerator.__new__(CaseGenerator)
    generator.llm = SimpleNamespace(ainvoke=invoke)
    generator.stage_usage = []
    with pytest.raises(type(error)):
        asyncio.run(generator._agenerate('rules', 'data', stage='clues'))
    assert len(calls) == expected_calls
    assert len(generator.stage_usage) == expected_calls
    assert all(row['usage_source'] == 'unavailable' for row in generator.stage_usage)


@pytest.mark.parametrize('status,expected_calls', [(400, 1), (401, 1), (403, 1), (429, 2), (503, 2)])
def test_http_retries_are_bounded_and_classified(monkeypatch, status, expected_calls):
    request = httpx.Request('POST', 'https://model.invalid/v1')
    response = httpx.Response(status, request=request)
    error = httpx.HTTPStatusError('PRIVATE_AUTH', request=request, response=response)
    test_only_retry_the_failed_transport_call(monkeypatch, error, expected_calls)


def test_success_after_transport_retry_keeps_unknown_failed_usage(monkeypatch):
    calls = 0
    async def invoke(*args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise TimeoutError('unknown cost')
        return SimpleNamespace(content='{}', usage_metadata={'input_tokens': 10, 'output_tokens': 5, 'total_tokens': 15})
    async def no_wait(*args): pass
    monkeypatch.setattr(asyncio, 'sleep', no_wait)
    generator = CaseGenerator.__new__(CaseGenerator)
    generator.llm = SimpleNamespace(ainvoke=invoke)
    generator.stage_usage = []
    assert asyncio.run(generator._agenerate('rules', 'data', stage='clues')) == '{}'
    assert [row['status'] for row in generator.stage_usage] == ['failed', 'completed']
    assert sum(row['total_tokens'] for row in generator.stage_usage) == 15


def test_total_call_timeout_stops_a_model_that_never_returns(monkeypatch):
    calls = []
    async def invoke(*args, **kwargs):
        calls.append('started')
        await asyncio.Event().wait()
    async def no_wait(*args): pass
    monkeypatch.setattr(asyncio, 'sleep', no_wait)
    generator = CaseGenerator.__new__(CaseGenerator)
    generator.MODEL_TIMEOUT_SECONDS = 0.01
    generator.llm = SimpleNamespace(ainvoke=invoke)
    generator.stage_usage = []
    async def bounded():
        return await asyncio.wait_for(generator._agenerate('rules', 'data', stage='clues'), timeout=0.2)
    with pytest.raises(TimeoutError):
        asyncio.run(bounded())
    assert len(calls) == 2
    assert len(generator.stage_usage) == 2
