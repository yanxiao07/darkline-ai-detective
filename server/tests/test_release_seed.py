import json
from pathlib import Path

import pytest

from src.release_seed import stage_tutorial_seed


def test_seed_contains_only_tutorial_and_its_referenced_images(tmp_path):
    server = tmp_path / 'server'
    cases = server / 'data/cases'
    cases.mkdir(parents=True)
    case = {'characters': [{'portrait_url': '/media/tutorial_001/角色.png'}]}
    (cases / 'tutorial_001.json').write_text(json.dumps(case), encoding='utf-8')
    (cases / 'private-case.json').write_text('{}')
    images = server / 'seed/images/tutorial_001'
    images.mkdir(parents=True)
    (images / '角色.png').write_bytes(b'portrait')
    (images / 'unused.png').write_bytes(b'unused')
    (server / '.env').write_text('not part of the release')
    output = tmp_path / 'output'
    stage_tutorial_seed(server, output)
    assert sorted(path.relative_to(output).as_posix() for path in output.rglob('*') if path.is_file()) == [
        'images/tutorial_001/角色.png', 'tutorial_001.json']
    assert (output / 'images/tutorial_001/角色.png').read_bytes() == b'portrait'


def test_seed_build_fails_when_an_image_is_missing(tmp_path):
    cases = tmp_path / 'data/cases'
    cases.mkdir(parents=True)
    (cases / 'tutorial_001.json').write_text(json.dumps({
        'scene_images': [{'url': '/media/tutorial_001/missing.png'}]}))
    with pytest.raises(FileNotFoundError):
        stage_tutorial_seed(tmp_path, tmp_path / 'output')


@pytest.mark.parametrize('url', ['/media/../private.png', '/media/tutorial_001/../../private.png',
                                 '/media/tutorial_001/..%5cprivate.png'])
def test_seed_rejects_media_paths_outside_the_tutorial(tmp_path, url):
    cases = tmp_path / 'data/cases'
    cases.mkdir(parents=True)
    (cases / 'tutorial_001.json').write_text(json.dumps({'portrait_url': url}))
    with pytest.raises(ValueError):
        stage_tutorial_seed(tmp_path, tmp_path / 'output')


def test_repository_tutorial_has_all_publishable_images(tmp_path):
    server = Path(__file__).resolve().parents[1]
    stage_tutorial_seed(server, tmp_path)
    images = list((tmp_path / 'images/tutorial_001').glob('*.png'))
    assert len(images) == 10
    assert all(path.read_bytes().startswith((b'\x89PNG\r\n\x1a\n', b'\xff\xd8\xff')) for path in images)
