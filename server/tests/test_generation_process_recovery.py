import json
import os
from pathlib import Path
import subprocess
import sys


SERVER = Path(__file__).resolve().parents[1]


def test_completed_stages_resume_after_the_original_interpreter_has_exited(tmp_path):
    script = '''
import asyncio, json, sys
from pathlib import Path
from src.models.case import Difficulty
from tests.test_generation_runs import workflow
directory, mode = Path(sys.argv[1]), sys.argv[2]
runner, _, calls = workflow(directory, fail_stage='validate' if mode == 'first' else None)
kwargs = {}
if mode == 'resume':
    record = json.loads(next(directory.glob('*.json')).read_text(encoding='utf-8'))
    kwargs = {'resume': True, 'run_id': record['run_id']}
state = asyncio.run(runner.run(difficulty=Difficulty.EASY, **kwargs))
print(json.dumps({'status': str(state['stage']), 'calls': calls,
    'tokens': state['usage']['totals']['total_tokens']}))
'''
    reports = []
    for mode in ['first', 'resume']:
        result = subprocess.run([sys.executable, '-c', script, str(tmp_path), mode], cwd=SERVER,
            capture_output=True, text=True, check=True, timeout=30)
        reports.append(json.loads(result.stdout))
    assert reports[0]['status'] == 'failed'
    assert reports[1] == {'status': 'completed', 'calls': ['validate', 'title'], 'tokens': 90}


def test_recipe_fingerprint_survives_hash_seed_and_unrelated_import_changes(tmp_path):
    script = '''
import sys
if sys.argv[1] == 'extra':
    import src.routes.conversations, src.routes.investigations, src.routes.sites
from src.services.generation_runs import generation_recipe_fingerprint
print(generation_recipe_fingerprint())
'''
    fingerprints = []
    for mode, seed in [('normal', '1'), ('extra', '2')]:
        result = subprocess.run([sys.executable, '-c', script, mode], cwd=SERVER,
            env={**os.environ, 'PYTHONHASHSEED': seed, 'DARKLINE_DATA_DIR': str(tmp_path)},
            capture_output=True, text=True, check=True, timeout=30)
        fingerprints.append(result.stdout.strip())
    assert len(fingerprints[0]) == 64
    assert fingerprints[0] == fingerprints[1]
