import os
from pathlib import Path

import pytest

import launcher


def test_headless_launch_uses_explicit_address_port_and_data(monkeypatch, tmp_path):
    monkeypatch.delenv('DARKLINE_WEB_DIR', raising=False)
    monkeypatch.setenv('DARKLINE_DATA_DIR', str(tmp_path / 'old-data'))
    options = launcher.parse_args(['--host', '0.0.0.0', '--port', '8000', '--no-browser',
                                  '--data-dir', str(tmp_path / 'new-data')])
    launcher._configure_runtime(tmp_path / 'bundle', options.data_dir)
    assert options.host == '0.0.0.0'
    assert options.port == 8000
    assert options.no_browser
    assert Path(os.environ['DARKLINE_DATA_DIR']) == tmp_path / 'new-data'


def test_default_launch_remains_local_with_automatic_port():
    options = launcher.parse_args([])
    assert options.host == '127.0.0.1'
    assert options.port == 0
    assert not options.no_browser


@pytest.mark.parametrize('port', ['-1', '65536', 'not-a-port'])
def test_invalid_ports_fail_before_starting_the_server(port):
    with pytest.raises(SystemExit):
        launcher.parse_args(['--port', port])
