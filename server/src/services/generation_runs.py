"""Private, bounded authoring checkpoints. Only JSON data crosses this boundary."""
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import uuid


class GenerationRunConflict(ValueError):
    """Another execution owns the writer, or a checkpoint cannot safely resume."""


def build_generation_run_store() -> 'GenerationRunStore':
    from src.config import settings, get_llm_config
    config = get_llm_config()
    # Freeze behavior, not credentials. Key rotation alone may resume a run.
    fingerprint = hashlib.sha256(json.dumps({key: value for key, value in config.items()
        if key != 'api_key'}, sort_keys=True).encode()).hexdigest()
    return GenerationRunStore(settings.data_dir / 'generation_checkpoints',
        recipe=generation_recipe_fingerprint(), provider=fingerprint, model=config['model'])


def generation_recipe_fingerprint() -> str:
    root = Path(__file__).resolve().parents[1]
    digest = hashlib.sha256()
    for directory in ('agent', 'domain', 'models'):
        for path in sorted((root / directory).rglob('*.py')):
            digest.update(path.relative_to(root).as_posix().encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()


class GenerationRunStore:
    def __init__(self, directory: Path, *, recipe: str, provider: str, model: str = '', retain: int = 20):
        self.directory = directory
        self.recipe = recipe
        self.provider = provider
        self.model = model
        self.retain = max(1, retain)

    def path(self, run_id: str) -> Path:
        if re.fullmatch(r'[0-9a-f]{32}', run_id) is None:
            raise GenerationRunConflict('Invalid generation run id')
        return self.directory / f'{run_id}.json'

    @contextmanager
    def lease(self):
        """One paid authoring execution per local data directory, across processes.

        OS locks release on process death; no stale PID/timeout guessing is needed.
        https://docs.python.org/3.11/library/msvcrt.html#msvcrt.locking
        """
        self.directory.mkdir(parents=True, exist_ok=True)
        with (self.directory / '.writer.lock').open('a+b') as handle:
            handle.seek(0)
            try:
                if os.name == 'nt':
                    import msvcrt
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as error:
                raise GenerationRunConflict('A case generation is already running') from error
            try:
                yield
            finally:
                handle.seek(0)
                if os.name == 'nt':
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

    def read(self, run_id: str) -> dict:
        return json.loads(self.path(run_id).read_text(encoding='utf-8'))

    def summary(self, run_id: str) -> dict:
        """Explicit public projection; never return source drafts or review text."""
        from src.models.schemas import GenerationRunSummary
        record = self.read(run_id)
        compatible = record['recipe'] == self.recipe and record['provider'] == self.provider
        rows = record['usage']
        case = (record.get('draft') or {}).get('case') or {}
        return GenerationRunSummary(
            run_id=run_id, status=record['status'], step=record.get('step'),
            completed_stages=record['completed_stages'], difficulty=record['request']['difficulty'],
            crime_type=record['request']['crime_type'], model=record['model'], execution=record['execution'],
            resumable=compatible and record.get('resumable', False), compatible=compatible,
            error_type=record.get('error_type'), created_at=record['created_at'], updated_at=record['updated_at'],
            case_id=case.get('id') if record['status'] == 'completed' else None,
            usage={'known_total_tokens': sum(row.get('total_tokens', 0) for row in rows),
                'unknown_usage_calls': sum(row.get('usage_source') != 'provider' for row in rows),
                'model_calls': len(rows), 'duration_ms': sum(row.get('duration_ms', 0) for row in rows)},
        ).model_dump(mode='json')

    def open(self, run_id: str, *, difficulty, crime_type, resume: bool):
        request = {'difficulty': str(difficulty), 'crime_type': str(crime_type) if crime_type else None}
        if resume:
            record = self.read(run_id)
            if (record.get('schema_version') != 1 or record.get('recipe') != self.recipe
                    or record.get('provider') != self.provider or record.get('request') != request):
                raise GenerationRunConflict('Generation checkpoint inputs or recipe have changed')
            if record['status'] == 'completed' or not record.get('resumable', True):
                raise GenerationRunConflict('This generation run cannot be resumed')
            record['execution'] += 1
        else:
            if self.path(run_id).exists():
                raise GenerationRunConflict('Generation run already exists')
            record = {'schema_version': 1, 'run_id': run_id, 'recipe': self.recipe,
                'provider': self.provider, 'model': self.model, 'request': request,
                'execution': 1, 'created_at': datetime.now(timezone.utc).isoformat(),
                'completed_stages': [], 'draft': None, 'sites': {}, 'usage': []}
        record.update(status='running', resumable=True, error_type=None)
        run = GenerationRun(self, record)
        run.save()
        paths = sorted((p for p in self.directory.glob('*.json')
                        if re.fullmatch(r'[0-9a-f]{32}', p.stem) and p.stem != run_id),
                       key=lambda p: p.stat().st_mtime_ns, reverse=True)
        for path in paths[self.retain - 1:]:
            path.unlink()
        return run


class GenerationRun:
    def __init__(self, store: GenerationRunStore, record: dict):
        self.store = store
        self.record = record

    def save(self):
        """Replace on the same volume; readers see a complete previous or new record."""
        self.record['updated_at'] = datetime.now(timezone.utc).isoformat()
        target = self.store.path(self.record['run_id'])
        temporary = target.with_suffix(f'.{uuid.uuid4().hex}.tmp')
        try:
            with temporary.open('x', encoding='utf-8') as handle:
                json.dump(self.record, handle, ensure_ascii=False)
                handle.flush()
                os.fsync(handle.fileno())
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)

    def enter(self, step: str):
        self.record.update(step=step, status='running')
        self.save()
        logging.getLogger(__name__).info(json.dumps({'event': 'generation.step_started',
            'run_id': self.record['run_id'], 'step': step, 'execution': self.record['execution']}))

    def checkpoint(self, stage: str, draft, usage: list[dict]):
        self.record['draft'] = draft.model_dump(mode='json')
        self.record['completed_stages'].append(stage)
        self.record['usage'] = list(usage)
        self.save()
        logging.getLogger(__name__).info(json.dumps({'event': 'generation.step_completed',
            'run_id': self.record['run_id'], 'step': stage, 'execution': self.record['execution']}))

    def usage(self, rows: list[dict]):
        self.record['usage'] = list(rows)
        self.save()

    def site(self, site):
        self.record['sites'][site.site_type.value] = site.model_dump(mode='json')
        self.save()

    def finish(self, state: dict, *, resumable: bool):
        self.record.update(status=str(state['stage']), resumable=resumable,
            error_type=state.get('error_type'), failed_step=state.get('failed_step'),
            failed_stage=state.get('failed_stage'), validation_issues=state.get('validation_issues', []))
        # No arbitrary provider exception text: it may include credentials.
        self.save()
