from pathlib import Path

from src.runtime_paths import copy_seed_file, resolve_bundled_resource_dir, resolve_runtime_data_dir


def test_release_uses_explicit_data_override(tmp_path):
    override = tmp_path / "portable-data"

    assert resolve_runtime_data_dir(
        {"DARKLINE_DATA_DIR": str(override)},
        is_frozen=True,
        server_data_dir=Path("C:/app/data"),
    ) == override


def test_release_uses_local_app_data_when_not_overridden(tmp_path):
    assert resolve_runtime_data_dir(
        {"LOCALAPPDATA": str(tmp_path)},
        is_frozen=True,
        server_data_dir=Path("C:/app/data"),
        platform_name="win32",
    ) == tmp_path / "Darkline" / "data"


def test_linux_release_uses_xdg_data_home(tmp_path):
    assert resolve_runtime_data_dir(
        {"XDG_DATA_HOME": str(tmp_path), "LOCALAPPDATA": "ignored"},
        is_frozen=True, server_data_dir=Path("/app/server/data"), platform_name="linux",
    ) == tmp_path / "darkline"


def test_linux_release_ignores_relative_xdg_data_home():
    assert resolve_runtime_data_dir(
        {"XDG_DATA_HOME": "relative/data"},
        is_frozen=True, server_data_dir=Path("/app/server/data"), platform_name="linux",
    ) == Path.home() / ".local" / "share" / "darkline"


def test_source_checkout_keeps_its_local_data_directory():
    source_data = Path("C:/source/server/data")

    assert resolve_runtime_data_dir(
        {},
        is_frozen=False,
        server_data_dir=source_data,
    ) == source_data


def test_seed_file_is_copied_once_without_overwriting_player_data(tmp_path):
    bundled = tmp_path / "bundle" / "tutorial_001.json"
    bundled.parent.mkdir(parents=True)
    bundled.write_text('{"title": "教程"}', encoding="utf-8")
    destination = tmp_path / "player" / "cases" / "tutorial_001.json"

    assert copy_seed_file(bundled, destination) is True
    assert destination.read_text(encoding="utf-8") == '{"title": "教程"}'

    destination.write_text('{"title": "玩家版本"}', encoding="utf-8")
    assert copy_seed_file(bundled, destination) is False
    assert destination.read_text(encoding="utf-8") == '{"title": "玩家版本"}'


def test_frozen_build_reads_resources_from_the_packaged_bundle(tmp_path):
    assert resolve_bundled_resource_dir(
        {"DARKLINE_WEB_DIR": str(tmp_path / "custom-web")},
        is_frozen=True,
        server_dir=Path("C:/source/server"),
        bundle_dir=tmp_path / "bundle",
    ) == tmp_path / "custom-web"

    assert resolve_bundled_resource_dir(
        {},
        is_frozen=True,
        server_dir=Path("C:/source/server"),
        bundle_dir=tmp_path / "bundle",
    ) == tmp_path / "bundle" / "web"
