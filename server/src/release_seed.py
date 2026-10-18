"""Stage the authored tutorial and its images, excluding player-owned data."""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit


def _media_urls(value):
    if isinstance(value, dict):
        for child in value.values():
            yield from _media_urls(child)
    elif isinstance(value, list):
        for child in value:
            yield from _media_urls(child)
    elif isinstance(value, str) and value.startswith('/media/'):
        yield value


def stage_tutorial_seed(server_dir: Path, output: Path) -> None:
    tutorial = server_dir / 'data/cases/tutorial_001.json'
    data = json.loads(tutorial.read_text(encoding='utf-8'))
    image_root = (server_dir / 'seed/images').resolve()
    images = []
    for url in sorted(set(_media_urls(data))):
        raw_path = unquote(urlsplit(url).path.removeprefix('/media/'))
        relative = PurePosixPath(raw_path)
        if (len(relative.parts) != 2 or relative.parts[0] != 'tutorial_001'
                or relative.suffix.lower() not in {'.png', '.jpg', '.jpeg', '.webp'}
                or any(char in raw_path for char in ('\\', ':', '\x00'))):
            raise ValueError(f'Invalid tutorial media path: {url}')
        source = image_root / relative
        if not source.resolve().is_relative_to(image_root) or not source.is_file():
            raise FileNotFoundError(f'Missing authored tutorial image: {source}')
        images.append((source, relative))
    # Check every reference before producing any staging output.
    output.mkdir(parents=True, exist_ok=True)
    shutil.copy2(tutorial, output / 'tutorial_001.json')
    for source, relative in images:
        destination = output / 'images' / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--server-dir', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args()
    stage_tutorial_seed(args.server_dir, args.output_dir)
