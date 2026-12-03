import asyncio
import json
import hashlib

from src.agent.case_generation_workflow import CaseGenerationWorkflow, GenerationStage
from src.domain.case_validator import CaseValidationError
from src.models.case import Difficulty
from src.services.generation_diagnostics import GenerationJournal, public_failure_code
from src.services.generation_runs import GenerationRunStore
from tests.test_generation_recipe_gate import offline_generator


def test_failed_source_validation_can_be_reproduced_from_private_local_record(tmp_path):
    class Generator:
        current_step = 'timeline_sources'
        stage_usage = []
        provenance_draft = {'timeline': [{'timestamp': '2026-10-20 10:00'}], 'timeline_sources': []}
        async def generate_case(self, **kwargs):
            raise CaseValidationError(['timeline[14] timestamp must appear verbatim in the source excerpt'])
    async def publish(**kwargs): raise AssertionError('Invalid case must not publish')
    state = asyncio.run(CaseGenerationWorkflow(Generator(), publish, journal=GenerationJournal(tmp_path)).run(difficulty=Difficulty.EASY))
    assert state['stage'] == GenerationStage.FAILED
    record = json.loads((tmp_path / f"{state['run_id']}.json").read_text(encoding='utf-8'))
    assert record['failed_step'] == 'timeline_sources'
    assert record['source_draft']['timeline'][0]['timestamp'] == '2026-10-20 10:00'
    assert 'timeline[14]' in record['validation_issues'][0]


def test_journal_excludes_provider_error_text_and_limits_retained_runs(tmp_path):
    journal = GenerationJournal(tmp_path, retain=2)
    for i in range(3):
        journal.write(f'{i:032x}', {'stage': 'failed', 'error': 'Authorization: private-api-key',
            'error_type': 'ProviderError', 'usage': None}, None)
    files = list(tmp_path.glob('*.json'))
    assert len(files) == 2
    assert all('private-api-key' not in path.read_text() for path in files)


def test_journal_io_failure_does_not_replace_the_actual_generation_error(tmp_path):
    class BrokenJournal:
        def write(self, *args): raise OSError('unwritable')
    class Generator:
        async def generate_case(self, **kwargs): raise CaseValidationError(['no source'])
    async def publish(**kwargs): raise AssertionError('Invalid case must not publish')
    state = asyncio.run(CaseGenerationWorkflow(Generator(), publish, journal=BrokenJournal()).run(difficulty=Difficulty.EASY))
    assert state['error'] == 'Case validation failed: no source'


def test_rejected_clue_outputs_are_private_bounded_and_replayable(tmp_path):
    generator, _, _ = offline_generator()
    original = generator._agenerate
    rejected = '{"clues": [], "PRIVATE_AUTHOR_OUTPUT": "unclosed'
    async def generate(system, user, **kwargs):
        response = await original(system, user, **kwargs)
        return rejected if kwargs.get('stage', '').startswith('clues') else response
    generator._agenerate = generate
    store = GenerationRunStore(tmp_path / 'checkpoints', recipe='offline', provider='offline')
    async def publish(**kwargs):
        raise AssertionError('Malformed outputs must not publish')
    state = asyncio.run(CaseGenerationWorkflow(generator, publish, run_store=store,
        journal=GenerationJournal(tmp_path / 'journal')).run(difficulty=Difficulty.EASY))
    record = store.read(state['run_id'])
    failures = record['rejected_outputs']
    assert len(failures) == 2
    assert failures[-1]['text'] == rejected
    assert failures[-1]['sha256'] == hashlib.sha256(rejected.encode()).hexdigest()
    assert [failure['stage'] for failure in failures] == ['clues:sources', 'clues:sources:retry']
    assert 'PRIVATE_AUTHOR_OUTPUT' not in json.dumps(state)
    assert 'PRIVATE_AUTHOR_OUTPUT' not in json.dumps(store.summary(state['run_id']))
    journal = json.loads((tmp_path / 'journal' / f"{state['run_id']}.json").read_bytes())
    assert journal['rejected_outputs'] == failures


def test_rejected_response_recorder_distinguishes_capture_limits_from_provider_limits():
    from src.services.generation_diagnostics import rejected_output
    record = rejected_output('clues', '开' * 70000 + '末尾', finish_reason='length')
    assert len(record['text']) == 64000
    assert len(record['tail']) <= 2048 and record['tail'].endswith('末尾')
    assert record['capture_truncated'] and record['finish_reason'] == 'length'
    assert record['response_chars'] == 70002
    assert rejected_output('clues', '[]', finish_reason='SECRET_PROVIDER_TOKEN')['finish_reason'] == 'unknown'


def test_model_finish_metadata_records_only_safe_fields():
    from langchain_core.messages import AIMessage
    from src.agent.case_generator import CaseGenerator
    class Model:
        def bind(self, **kwargs): return self
        async def ainvoke(self, *args, **kwargs):
            return AIMessage(content='[', response_metadata={'finish_reason': 'length', 'secret': 'PRIVATE_KEY'})
    generator = CaseGenerator.__new__(CaseGenerator)
    generator.llm = Model()
    generator.stage_usage = []
    asyncio.run(generator._agenerate_once('system', 'user', max_tokens=17, stage='clues'))
    row = generator.stage_usage[-1]
    assert row['finish_reason'] == 'length'
    assert row['requested_max_tokens'] == 17 and row['response_chars'] == 1
    assert 'PRIVATE_KEY' not in json.dumps(row)


def test_public_generation_failure_distinguishes_skeleton_truncation_and_provider_timeout():
    state = {'failed_step': 'skeleton', 'error_type': 'ModelJSONError', 'error': 'PRIVATE_AUTHOR',
        'usage': {'stages': [{'stage': 'skeleton', 'finish_reason': 'length'}]}}
    assert public_failure_code(state) == 'skeleton_output_incomplete'
    assert public_failure_code({**state, 'failed_step': 'timeline'}) is None
    assert public_failure_code({'failed_step': 'clues', 'error_type': 'TimeoutError',
                                'error': 'PRIVATE_PROVIDER'}) == 'model_request_timeout'
