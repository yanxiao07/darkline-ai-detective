import json
import subprocess
import sys
from pathlib import Path

import pytest

from src.release_seed import stage_tutorial_seed


def test_release_builders_seed_cli_stages_the_repository_fixed_case(tmp_path):
    server = Path(__file__).resolve().parents[1]
    result = subprocess.run([sys.executable, str(server / 'src/release_seed.py'),
                             '--server-dir', str(server), '--output-dir', str(tmp_path)],
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert (tmp_path / 'cases/short_001.json').read_bytes() == (server / 'seed/cases/short_001.json').read_bytes()
    assert (tmp_path / 'tutorial_001.json').is_file()
    assert len(list((tmp_path / 'images/tutorial_001').glob('*.png'))) == 10


def test_full_seed_stages_only_explicit_authored_cases_and_referenced_media(tmp_path):
    from src.release_seed import stage_release_seed
    server = tmp_path / 'server'
    (server / 'data/cases').mkdir(parents=True)
    (server / 'data/cases/tutorial_001.json').write_text('{}')
    (server / 'seed/cases').mkdir(parents=True)
    (server / 'seed/cases/short_001.json').write_text(json.dumps({
        'id': 'short_001', 'scene_images': [{'url': '/media/short_001/receipt.png'}]}))
    (server / 'seed/cases/unlisted.json').write_text('{}')
    (server / 'data/cases/player-private.json').write_text('{}')
    media = server / 'seed/images/short_001'
    media.mkdir(parents=True)
    (media / 'receipt.png').write_bytes(b'authored-media')
    (media / 'unused.png').write_bytes(b'not-part-of-release')
    output = tmp_path / 'output'
    stage_release_seed(server, output)
    assert sorted(path.relative_to(output).as_posix() for path in output.rglob('*') if path.is_file()) == [
        'cases/short_001.json', 'images/short_001/receipt.png', 'tutorial_001.json']


@pytest.mark.parametrize('missing', ['case', 'image'])
def test_full_seed_validates_all_fixed_resources_before_writing_output(tmp_path, missing):
    from src.release_seed import stage_release_seed
    (tmp_path / 'data/cases').mkdir(parents=True)
    (tmp_path / 'data/cases/tutorial_001.json').write_text('{}')
    if missing == 'image':
        (tmp_path / 'seed/cases').mkdir(parents=True)
        (tmp_path / 'seed/cases/short_001.json').write_text(json.dumps({
            'id': 'short_001', 'portrait_url': '/media/short_001/missing.png'}))
    output = tmp_path / 'output'
    with pytest.raises(FileNotFoundError): stage_release_seed(tmp_path, output)
    assert not output.exists()


@pytest.mark.parametrize('url', ['/media/../private.png', '/media/tutorial_001/private.png', '/media/short_001/..%5cprivate.png'])
def test_fixed_seed_media_cannot_cross_case_namespaces(tmp_path, url):
    from src.release_seed import stage_release_seed
    (tmp_path / 'data/cases').mkdir(parents=True)
    (tmp_path / 'data/cases/tutorial_001.json').write_text('{}')
    (tmp_path / 'seed/cases').mkdir(parents=True)
    (tmp_path / 'seed/cases/short_001.json').write_text(json.dumps({'id': 'short_001', 'portrait_url': url}))
    with pytest.raises(ValueError): stage_release_seed(tmp_path, tmp_path / 'output')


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
