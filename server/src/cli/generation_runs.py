"""Inspect runs, or explicitly resume one: python -m src.cli.generation_runs --help."""
import argparse
import asyncio
import json
import re
import sys

from src.models.case import CrimeType, Difficulty
from src.services.generation_runs import build_generation_run_store, GenerationRunConflict


def build_case_generation_workflow():
    # Inspection works even without configured model credentials.
    from src.routes.cases import build_case_generation_workflow as build
    return build()


async def resume(run_id: str):
    from src.db.engine import async_session, engine
    runner = build_case_generation_workflow()
    record = runner.run_store.read(run_id)
    request = record['request']
    try:
        async with async_session() as db:
            return await runner.run(run_id=run_id, resume=True, db=db,
                difficulty=Difficulty(request['difficulty']),
                crime_type=CrimeType(request['crime_type']) if request['crime_type'] else None)
    finally:
        await engine.dispose()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description='Private generation maintenance; list/show never call models.')
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('list', help='List at most the retained local runs (read-only)')
    sub.add_parser('show', help='Read a spoiler-free summary').add_argument('run_id')
    sub.add_parser('resume', help='Explicitly resume unfinished authoring; may incur model costs').add_argument('run_id')
    args = parser.parse_args(argv)
    store = build_generation_run_store()
    try:
        if args.command == 'list':
            paths = sorted((p for p in store.directory.glob('*.json')
                            if re.fullmatch(r'[0-9a-f]{32}', p.stem)),
                           key=lambda p: p.stat().st_mtime_ns, reverse=True)
            output = [store.summary(path.stem) for path in paths[:store.retain]]
        elif args.command == 'show':
            output = store.summary(args.run_id)
        else:
            result = asyncio.run(resume(args.run_id))
            output = store.summary(args.run_id)
            print(json.dumps(output, ensure_ascii=False, indent=2))
            return 0 if result['stage'] == 'completed' else 1
        print(json.dumps(output, ensure_ascii=False, indent=2))
        return 0
    except (GenerationRunConflict, FileNotFoundError):
        print('Run not found, incompatible, already complete, or another generation is active.', file=sys.stderr)
        return 2
    except (OSError, ValueError, KeyError):
        print('Generation record unavailable; inspect the private local record and data directory.', file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print('Generation interrupted; saved stages can be inspected before explicit resume.', file=sys.stderr)
        return 130


if __name__ == '__main__':
    raise SystemExit(main())
