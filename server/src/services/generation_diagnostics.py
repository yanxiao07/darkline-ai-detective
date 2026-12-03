"""Bounded, private local generation records; never mounted in the player API."""
import json
import hashlib
import re
from datetime import datetime, timezone
from pathlib import Path


def public_failure_code(state: dict) -> str | None:
    """Expose a fixed category, never the generated content in validation issues."""
    step = state.get('failed_step') or ''
    error_type = state.get('error_type')
    if (error_type in {'TimeoutError', 'APITimeoutError'}
            and step.partition(':')[0] in {'skeleton', 'characters', 'timeline', 'clues', 'site', 'validate', 'title', 'model_request'}):
        return 'model_request_timeout'
    if step in {'skeleton', 'skeleton:retry'} and error_type == 'ModelJSONError':
        stages = (state.get('usage') or {}).get('stages') or []
        if stages and stages[-1].get('stage') == step and stages[-1].get('finish_reason') == 'length':
            return 'skeleton_output_incomplete'
    if step not in {'clues', 'clues:retry', 'clues:sources', 'clues:sources:retry', 'clues:proof-recovery'}:
        return None
    issues = state.get('validation_issues') or []
    if 'model_output_json:incomplete_json' in issues:
        return 'clue_output_incomplete'
    if any(issue in issues for issue in (
        'model_output_json:invalid_json', 'model_output_json:unexpected_scalar',
        'clues stage must return a JSON object containing a clues array',
    )):
        return 'clue_output_format'
    return None


def safe_finish_reason(value) -> str:
    return value if isinstance(value, str) and value in {'stop', 'length', 'content_filter', 'tool_calls', 'function_call'} else 'unknown'


def rejected_output(stage: str, text: str, *, finish_reason='unknown', requested_max_tokens=None) -> dict:
    """Private generated content, bounded separately from provider truncation."""
    return {'stage': stage, 'text': text[:64000], 'tail': text[-2048:] if len(text) > 64000 else '',
            'capture_truncated': len(text) > 64000, 'response_chars': len(text),
            'sha256': hashlib.sha256(text.encode('utf-8')).hexdigest(),
            'finish_reason': safe_finish_reason(finish_reason), 'requested_max_tokens': requested_max_tokens}


class GenerationJournal:
    def __init__(self, directory: Path, *, retain: int = 20):
        self.directory = directory
        self.retain = max(1, retain)

    def write(self, run_id: str, state: dict, source_draft: dict | None):
        if re.fullmatch(r'[0-9a-f]{32}', run_id) is None:
            raise ValueError('Invalid generation run id')
        self.directory.mkdir(parents=True, exist_ok=True)
        case = state.get('case')
        record = {key: state.get(key) for key in [
            'stage', 'stage_history', 'failed_stage', 'failed_step', 'attempts',
            'usage', 'error_type', 'validation_issues',
        ]}
        record.update(run_id=run_id, recorded_at=datetime.now(timezone.utc).isoformat(),
                      case_id=case.id if case else None)
        if state.get('json_repairs'):
            record['json_repairs'] = state['json_repairs'][-2:]
        # Only structured validation issues and generated source context are kept.
        # Provider exception text may contain URLs or credentials; never persist it.
        if state.get('stage') == 'failed' and source_draft:
            record['source_draft'] = source_draft
        if state.get('stage') == 'failed' and state.get('rejected_outputs'):
            record['rejected_outputs'] = state['rejected_outputs'][-2:]
        target = self.directory / f'{run_id}.json'
        temporary = target.with_suffix('.tmp')
        try:
            temporary.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding='utf-8')
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)
        records = sorted((p for p in self.directory.glob('*.json')
                          if re.fullmatch(r'[0-9a-f]{32}', p.stem)), key=lambda p: p.stat().st_mtime_ns, reverse=True)
        for obsolete in records[self.retain:]:
            obsolete.unlink()
