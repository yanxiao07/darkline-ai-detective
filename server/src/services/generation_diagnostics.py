"""Bounded, private local generation records; never mounted in the player API."""
import json
import re
from datetime import datetime, timezone
from pathlib import Path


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
        # Only structured validation issues and generated source context are kept.
        # Provider exception text may contain URLs or credentials; never persist it.
        if state.get('stage') == 'failed' and source_draft:
            record['source_draft'] = source_draft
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
