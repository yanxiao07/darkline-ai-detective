import asyncio
import json

from tests.test_generation_runs import workflow
from src.models.case import Difficulty


def test_cli_inspection_never_builds_or_calls_a_model(tmp_path, monkeypatch, capsys):
    from src.cli import generation_runs as cli
    runner, _, _ = workflow(tmp_path, fail_stage='validate')
    first = asyncio.run(runner.run(difficulty=Difficulty.EASY))
    monkeypatch.setattr(cli, 'build_generation_run_store', lambda: runner.run_store)
    def forbidden(): raise AssertionError('Read-only command must not build a model client')
    monkeypatch.setattr(cli, 'build_case_generation_workflow', forbidden)
    assert cli.main(['show', first['run_id']]) == 0
    shown = json.loads(capsys.readouterr().out)
    assert shown['run_id'] == first['run_id']
    assert 'draft' not in shown
    assert cli.main(['list']) == 0
    assert len(json.loads(capsys.readouterr().out)) == 1


def test_cli_invalid_run_does_not_print_exception_details(tmp_path, monkeypatch, capsys):
    from src.cli import generation_runs as cli
    runner, _, _ = workflow(tmp_path)
    monkeypatch.setattr(cli, 'build_generation_run_store', lambda: runner.run_store)
    assert cli.main(['show', '../SECRET']) == 2
    output = capsys.readouterr()
    assert 'SECRET' not in output.err


def test_explicit_cli_resume_publishes_the_saved_case_with_a_fresh_session(tmp_path, monkeypatch):
    from src.cli import generation_runs as cli
    from src.db import engine as engine_module
    from tests.test_case_publication import database
    async def run():
        engine, sessions, store = await database(tmp_path)
        async def fail(**kwargs): raise OSError('database unavailable')
        runner, _, _ = workflow(tmp_path / 'runs', publisher=fail)
        first = await runner.run(difficulty=Difficulty.EASY, db=object())
        runner2, _, calls = workflow(tmp_path / 'runs', publisher=store.save_case)
        monkeypatch.setattr(cli, 'build_case_generation_workflow', lambda: runner2)
        monkeypatch.setattr(engine_module, 'async_session', sessions)
        monkeypatch.setattr(engine_module, 'engine', engine)
        result = await cli.resume(first['run_id'])
        assert result['stage'] == 'completed'
        assert result['case'].id == first['case'].id
        assert calls == []
        assert (store.cases_dir / f"{result['case'].id}.json").exists()
    asyncio.run(run())
