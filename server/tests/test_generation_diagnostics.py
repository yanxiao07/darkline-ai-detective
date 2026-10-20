import asyncio
import json

from src.agent.case_generation_workflow import CaseGenerationWorkflow, GenerationStage
from src.domain.case_validator import CaseValidationError
from src.models.case import Difficulty
from src.services.generation_diagnostics import GenerationJournal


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
