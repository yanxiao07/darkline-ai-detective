import asyncio
import json

import pytest

from src.agent.case_generation_workflow import CaseGenerationWorkflow, GenerationStage
from src.models.case import Difficulty
from src.services.generation_runs import GenerationRunStore, GenerationRunConflict
from tests.test_generation_recipe_gate import offline_generator


def workflow(directory, *, fail_stage=None, publisher=None, difficulty=Difficulty.EASY):
    generator, calls, _ = offline_generator(difficulty)
    original = generator._agenerate
    async def generate(system, user, **kwargs):
        if kwargs['stage'] == fail_stage:
            raise TimeoutError('PRIVATE_PROVIDER_KEY')
        result = await original(system, user, **kwargs)
        generator.stage_usage.append({'stage': kwargs['stage'], 'total_tokens': 10,
            'input_tokens': 6, 'output_tokens': 4, 'duration_ms': 1, 'usage_source': 'provider'})
        return result
    generator._agenerate = generate
    async def publish(**kwargs): return kwargs['case']
    runner = CaseGenerationWorkflow(generator, publisher or publish,
        run_store=GenerationRunStore(directory, recipe='test-v1', provider='offline'))
    return runner, generator, calls


def test_new_instance_resumes_only_unfinished_stages_and_preserves_ids_and_cost(tmp_path):
    runner, _, _ = workflow(tmp_path, fail_stage='validate')
    first = asyncio.run(runner.run(difficulty=Difficulty.EASY))
    record = json.loads((tmp_path / f"{first['run_id']}.json").read_text(encoding='utf-8'))
    assert record['completed_stages'] == ['skeleton', 'characters', 'timeline', 'clues', 'sites']
    ids = [clue['id'] for clue in record['draft']['clues']]
    runner2, _, calls2 = workflow(tmp_path)
    result = asyncio.run(runner2.run(difficulty=Difficulty.EASY, run_id=first['run_id'], resume=True))
    assert result['stage'] == GenerationStage.COMPLETED
    assert calls2 == ['validate', 'title']
    assert [c.id for c in result['case'].clues] == ids
    assert result['case'].deductions[0].evidence_basis.model_dump() == record['draft']['deductions'][0]['evidence_basis']
    assert result['case'].questionings[0].evidence_basis.model_dump() == record['draft']['questionings'][0]['evidence_basis']
    assert [claim.model_dump() for claim in result['case'].solution.verdict_claims] == record['draft']['verdict_claims']
    assert result['case'].generation_usage['totals']['total_tokens'] == 90
    with pytest.raises(GenerationRunConflict):
        asyncio.run(runner2.run(difficulty=Difficulty.EASY, run_id=first['run_id'], resume=True))


def test_hard_proof_timeout_resumes_from_saved_readable_records(tmp_path):
    runner, _, calls = workflow(tmp_path, difficulty=Difficulty.HARD, fail_stage='clues')
    first = asyncio.run(runner.run(difficulty=Difficulty.HARD))
    assert first['stage'] == GenerationStage.FAILED and calls.count('clues:sources') == 1
    record = runner.run_store.read(first['run_id'])
    runner, _, calls = workflow(tmp_path, difficulty=Difficulty.HARD)
    result = asyncio.run(runner.run(difficulty=Difficulty.HARD, run_id=first['run_id'], resume=True))
    assert result['stage'] == GenerationStage.COMPLETED
    assert calls[0] == 'clues' and 'clues:sources' not in calls
    assert [c.description for c in result['case'].clues if c.tier < 2] == [
        row['description'] for row in record['clue_sources']]


def test_cancelled_run_is_saved_and_can_resume_without_repeating_skeleton(tmp_path):
    async def run():
        runner, generator, _ = workflow(tmp_path)
        entered = asyncio.Event()
        original = generator._agenerate
        async def generate(system, user, **kwargs):
            if kwargs['stage'] == 'characters':
                entered.set()
                await asyncio.Event().wait()
            return await original(system, user, **kwargs)
        generator._agenerate = generate
        task = asyncio.create_task(runner.run(difficulty=Difficulty.EASY))
        await entered.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError): await task
        record = json.loads(next(tmp_path.glob('*.json')).read_text(encoding='utf-8'))
        assert record['status'] == 'cancelled'
        assert record['completed_stages'] == ['skeleton']
        runner2, _, calls = workflow(tmp_path)
        result = await runner2.run(difficulty=Difficulty.EASY, run_id=record['run_id'], resume=True)
        assert result['stage'] == GenerationStage.COMPLETED
        assert 'skeleton' not in calls
    asyncio.run(run())


@pytest.mark.parametrize('change', ['recipe', 'provider', 'difficulty'])
def test_resume_refuses_incompatible_inputs_before_any_model_call(tmp_path, change):
    runner, _, _ = workflow(tmp_path, fail_stage='characters')
    first = asyncio.run(runner.run(difficulty=Difficulty.EASY))
    runner2, _, calls = workflow(tmp_path)
    difficulty = Difficulty.MEDIUM if change == 'difficulty' else Difficulty.EASY
    if change != 'difficulty': setattr(runner2.run_store, change, 'changed')
    with pytest.raises(GenerationRunConflict):
        asyncio.run(runner2.run(difficulty=difficulty, run_id=first['run_id'], resume=True))
    assert calls == []


@pytest.mark.parametrize('change', ['missing', 'id', 'title', 'category'])
def test_resume_refuses_uncompiled_verdict_metadata_before_model_calls(tmp_path, change):
    runner, _, _ = workflow(tmp_path, fail_stage='validate')
    first = asyncio.run(runner.run(difficulty=Difficulty.EASY))
    path = tmp_path / f"{first['run_id']}.json"
    record = json.loads(path.read_text(encoding='utf-8'))
    if change == 'missing':
        record['draft']['verdict_claims'] = []
    elif change == 'category':
        record['draft']['verdict_claims'][0] = record['draft']['verdict_claims'][1]
    else:
        record['draft']['verdict_claims'][0][change] = 'uncompiled metadata'
    path.write_text(json.dumps(record), encoding='utf-8')
    runner2, _, calls = workflow(tmp_path)
    result = asyncio.run(runner2.run(difficulty=Difficulty.EASY, run_id=first['run_id'], resume=True))
    assert result['stage'] == GenerationStage.FAILED
    assert 'neutral metadata' in result['error']
    assert calls == []


def test_private_artifacts_do_not_leak_provider_errors_and_retention_is_bounded(tmp_path):
    for _ in range(3):
        runner, _, _ = workflow(tmp_path, fail_stage='characters')
        runner.run_store.retain = 2
        asyncio.run(runner.run(difficulty=Difficulty.EASY))
    files = list(tmp_path.glob('*.json'))
    assert len(files) == 2
    assert all('PRIVATE_PROVIDER_KEY' not in p.read_text(encoding='utf-8') for p in files)


def test_lock_blocks_duplicate_paid_execution_and_releases_after_error(tmp_path):
    store = GenerationRunStore(tmp_path, recipe='test', provider='test')
    with store.lease():
        with pytest.raises(GenerationRunConflict):
            with GenerationRunStore(tmp_path, recipe='test', provider='test').lease(): pass
    with store.lease(): pass


def test_completed_parallel_sites_survive_failure_of_a_sibling(tmp_path):
    async def run():
        runner, generator, _ = workflow(tmp_path)
        original = generator._agenerate
        async def generate(system, user, **kwargs):
            if kwargs['stage'] == 'site:police_db':
                # Let the two siblings finish and persist before this failure.
                while len(generator.run_context.record['sites']) < 2:
                    await asyncio.sleep(0)
                raise TimeoutError('site unavailable')
            return await original(system, user, **kwargs)
        generator._agenerate = generate
        first = await runner.run(difficulty=Difficulty.EASY)
        assert first['stage'] == GenerationStage.FAILED
        runner2, _, calls = workflow(tmp_path)
        result = await runner2.run(difficulty=Difficulty.EASY, run_id=first['run_id'], resume=True)
        assert result['stage'] == GenerationStage.COMPLETED
        assert calls == ['site:police_db', 'validate', 'title']
    asyncio.run(run())


def test_story_rejection_cannot_be_bypassed_by_resume(tmp_path):
    runner, generator, _ = workflow(tmp_path)
    original = generator._agenerate
    async def generate(system, user, **kwargs):
        if kwargs['stage'] == 'validate':
            return '{"approved":false,"issues":["contradictory times"]}'
        return await original(system, user, **kwargs)
    generator._agenerate = generate
    first = asyncio.run(runner.run(difficulty=Difficulty.EASY))
    assert first['stage'] == GenerationStage.FAILED
    runner2, _, calls = workflow(tmp_path)
    with pytest.raises(GenerationRunConflict):
        asyncio.run(runner2.run(difficulty=Difficulty.EASY, run_id=first['run_id'], resume=True))
    assert calls == []


def test_failed_checkpoint_replace_preserves_the_last_complete_json(tmp_path, monkeypatch):
    from pathlib import Path
    store = GenerationRunStore(tmp_path, recipe='test', provider='test')
    run = store.open('a' * 32, difficulty=Difficulty.EASY, crime_type=None, resume=False)
    before = store.path('a' * 32).read_bytes()
    def fail(*args): raise OSError('disk unavailable')
    monkeypatch.setattr(Path, 'replace', fail)
    with pytest.raises(OSError): run.enter('characters')
    assert store.path('a' * 32).read_bytes() == before
    assert not list(tmp_path.glob('*.tmp'))


def test_run_summary_is_a_spoiler_free_allowlist(tmp_path):
    runner, _, _ = workflow(tmp_path, fail_stage='validate')
    result = asyncio.run(runner.run(difficulty=Difficulty.EASY))
    summary = runner.run_store.summary(result['run_id'])
    assert summary['run_id'] == result['run_id']
    assert summary['status'] == 'failed'
    assert summary['resumable']
    assert summary['usage']['known_total_tokens'] == 70
    assert not {'draft', 'sites', 'request', 'provider', 'validation_issues'} & summary.keys()
    assert 'Lin Mei' not in json.dumps(summary)


def test_publication_retry_reuses_complete_case_without_model_calls(tmp_path):
    async def fail(**kwargs): raise OSError('database unavailable')
    runner, _, _ = workflow(tmp_path, publisher=fail)
    first = asyncio.run(runner.run(difficulty=Difficulty.EASY, db=object()))
    runner2, _, calls = workflow(tmp_path)
    result = asyncio.run(runner2.run(difficulty=Difficulty.EASY, db=object(), run_id=first['run_id'], resume=True))
    assert result['stage'] == GenerationStage.COMPLETED
    assert result['case'].id == first['case'].id
    assert result['usage']['totals'] == first['usage']['totals']
    assert calls == []


def test_resume_checks_names_published_since_the_checkpoint_without_paying_for_more_calls(tmp_path):
    from src.services.case_memory_service import CaseMemoryService
    from tests.test_case_validator import make_case
    runner, _, _ = workflow(tmp_path / 'runs', fail_stage='validate')
    first = asyncio.run(runner.run(difficulty=Difficulty.EASY))
    history = tmp_path / 'history'
    (history / 'cases').mkdir(parents=True)
    other_case = make_case()
    (history / 'cases' / f'{other_case.id}.json').write_text(other_case.model_dump_json(), encoding='utf-8')
    runner2, generator, calls = workflow(tmp_path / 'runs')
    generator.memory_service = CaseMemoryService(history)
    result = asyncio.run(runner2.run(difficulty=Difficulty.EASY, run_id=first['run_id'], resume=True))
    assert result['stage'] == GenerationStage.FAILED
    assert 'historical character name' in result['error']
    assert calls == []


def test_progress_identifies_only_the_active_run(tmp_path, monkeypatch):
    from src.routes import cases
    from src.services.case_archive import CaseArchive
    store = GenerationRunStore(tmp_path, recipe="fixture", provider="fixture")
    monkeypatch.setattr(cases, "build_generation_run_store", lambda: store)
    old, active = "a" * 32, "b" * 32
    for key in (old, active):
        store.open(key, difficulty=Difficulty.EASY, crime_type=None, resume=False)
    async def inspect():
        with store.lease():
            async with CaseArchive(store.directory).lease(active):
                assert (await cases.get_generation_run_status(active))["writer_active"]
                assert not (await cases.get_generation_run_status(old))["writer_active"]
    asyncio.run(inspect())
