"""Stage explicitly authored starter cases and referenced images, excluding player data."""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit

# Both package imports and the release builders' direct script entry are supported.
if __package__:
    from .seed_manifest import FIXED_CASE_IDS
else:
    from seed_manifest import FIXED_CASE_IDS


def _media_urls(value):
    if isinstance(value, dict):
        for child in value.values():
            yield from _media_urls(child)
    elif isinstance(value, list):
        for child in value:
            yield from _media_urls(child)
    elif isinstance(value, str) and value.startswith('/media/'):
        yield value


def _case_files(server_dir: Path, source_case: Path, case_id: str, destination: Path) -> list[tuple[Path, Path]]:
    data = json.loads(source_case.read_text(encoding='utf-8'))
    if case_id != 'tutorial_001' and data.get('id') != case_id:
        raise ValueError(f'Authored case has a mismatched ID: {case_id}')
    image_root = (server_dir / 'seed/images').resolve()
    files = [(source_case, destination)]
    for url in sorted(set(_media_urls(data))):
        raw_path = unquote(urlsplit(url).path.removeprefix('/media/'))
        relative = PurePosixPath(raw_path)
        if (len(relative.parts) != 2 or relative.parts[0] != case_id
                or relative.suffix.lower() not in {'.png', '.jpg', '.jpeg', '.webp'}
                or any(char in raw_path for char in ('\\', ':', '\x00'))):
            raise ValueError(f'Invalid authored media path: {url}')
        source = image_root / relative
        resolved = source.resolve()
        if (not resolved.is_relative_to(image_root) or not resolved.is_relative_to(image_root / case_id)
                or not source.is_file()):
            raise FileNotFoundError(f'Missing authored image: {source}')
        files.append((source, Path('images') / relative))
    return files


def _copy_files(files: list[tuple[Path, Path]], output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    for source, relative in files:
        destination = output / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)


def stage_tutorial_seed(server_dir: Path, output: Path) -> None:
    files = _case_files(server_dir, server_dir / 'data/cases/tutorial_001.json',
                        'tutorial_001', Path('tutorial_001.json'))
    _copy_files(files, output)


def stage_release_seed(server_dir: Path, output: Path) -> None:
    files = _case_files(server_dir, server_dir / 'data/cases/tutorial_001.json',
                        'tutorial_001', Path('tutorial_001.json'))
    for case_id in FIXED_CASE_IDS:
        relative = Path('cases') / f'{case_id}.json'
        files.extend(_case_files(server_dir, server_dir / 'seed' / relative, case_id, relative))
    # Validate every required case and reference before producing any staging output.
    _copy_files(files, output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--server-dir', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args()
    stage_release_seed(args.server_dir, args.output_dir)
