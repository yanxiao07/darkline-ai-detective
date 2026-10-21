"""Materialize reviewed private drafts; never publish or alter player data."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

from pydantic import ValidationError

from src.services.author_revisions import apply_revision, serialize_draft


PROJECT_ROOT = Path(__file__).resolve().parents[3]
AUTHOR_ROOT = PROJECT_ROOT / '.local' / 'authoring'


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description='Apply hash-guarded field edits to new private author drafts. No model calls.')
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--source-dir', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, required=True, help='New subdirectory of .local/authoring/')
    args = parser.parse_args(argv)
    try:
        output = args.output_dir.resolve()
        root = AUTHOR_ROOT.resolve()
        if output == root or not output.is_relative_to(root) or output.exists() or output.is_relative_to(args.source_dir.resolve()):
            raise ValueError('Output must be a new private revision directory')
        manifest = json.loads(args.manifest.read_bytes())
        if manifest['schema_version'] != 1 or not isinstance(manifest['revisions'], list) or not manifest['revisions']:
            raise ValueError('Invalid revision manifest')
        drafts, reports, sources = {}, [], []
        for plan in manifest['revisions']:
            if not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', plan['source_case_id']):
                raise ValueError('Invalid source identity')
            source = args.source_dir / f"{plan['source_case_id']}.json"
            payload = source.read_bytes()
            draft, report = apply_revision(payload, plan)
            if draft['id'] in drafts:
                raise ValueError('Duplicate revision identity')
            drafts[draft['id']] = draft
            reports.append(report)
            sources.append((source, hashlib.sha256(payload).hexdigest()))
        # Validate the entire batch before creating any output. No partial
        # precondition failures can be confused with a completed revision set.
        if any(hashlib.sha256(path.read_bytes()).hexdigest() != digest for path, digest in sources):
            raise ValueError('Source changed during review')
        output.mkdir(parents=True, exist_ok=False)
        (output / 'cases').mkdir()
        for revision_id, draft in drafts.items():
            with (output / 'cases' / f'{revision_id}.json').open('xb') as handle:
                handle.write(serialize_draft(draft))
        report = {'schema_version': 1, 'model_calls': 0, 'quality_approved': False, 'revisions': reports}
        with (output / 'revision-report.json').open('x', encoding='utf-8') as handle:
            json.dump(report, handle, ensure_ascii=False, indent=2)
        print(f'Created {len(drafts)} private drafts. Semantic review remains required.')
        return 0 if all(item['evaluation']['deterministic_passed'] for item in reports) else 1
    except (OSError, ValueError, KeyError, TypeError, ValidationError):
        print('Revision unavailable: check the private output directory, source hashes and reviewed field preconditions.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
