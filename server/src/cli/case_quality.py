"""Offline author evaluation: python -m src.cli.case_quality --help."""
import argparse
import json
from pathlib import Path
import sys

from src.services.case_quality import EVALUATOR_VERSION, evaluate_case_bytes


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description='Read-only case evaluation. No model calls; semantic review remains required.')
    parser.add_argument('inputs', nargs='+', type=Path, help='Case JSON files or directories (non-recursive)')
    parser.add_argument('--profile', choices=['legacy', 'generated'], required=True)
    parser.add_argument('--require-local-verdict', action='store_true',
                        help='Fail cases that still need model-based theory evaluation')
    parser.add_argument('--output', type=Path, help='New private JSON report; existing files are never overwritten')
    args = parser.parse_args(argv)
    try:
        paths = sorted({path.resolve() for item in args.inputs for path in
                        (item.glob('*.json') if item.is_dir() else [item])})
        if not paths:
            raise ValueError('No inputs')
        if args.output and (args.output.exists() or any(
                args.output.resolve().is_relative_to(path.parent) for path in paths)):
            raise ValueError('Output must be new and outside input directories')
        results = [dict(input_name=path.name, **evaluate_case_bytes(path.read_bytes(), profile=args.profile,
                       require_local_verdict=args.require_local_verdict)) for path in paths]
        report = {'schema_version': 1, 'evaluator_version': EVALUATOR_VERSION, 'profile': args.profile,
                  'require_local_verdict': args.require_local_verdict,
                  'model_calls': 0, 'summary': {'cases': len(results),
                      'deterministic_passed': sum(item['deterministic_passed'] for item in results),
                      'semantic_review_required': len(results)}, 'cases': results}
        output = json.dumps(report, ensure_ascii=False, indent=2) + '\n'
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            with args.output.open('x', encoding='utf-8') as handle:
                handle.write(output)
        else:
            # Keep piped reports valid UTF-8 on Windows as well as Unix.
            sys.stdout.buffer.write(output.encode('utf-8'))
        return 0 if all(item['deterministic_passed'] for item in results) else 1
    except (OSError, ValueError):
        print('Evaluation unavailable: check inputs and use a new report path outside source directories.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
