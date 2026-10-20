import asyncio
import json
import logging
from types import SimpleNamespace

import pytest

from src.agent.case_generator import CaseGenerator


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
