"""Resolve writable user data separately from packaged application resources."""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path
from typing import Mapping


def resolve_runtime_data_dir(
    environ: Mapping[str, str] | None = None,
    *,
    is_frozen: bool,
    server_data_dir: Path,
    platform_name: str | None = None,
) -> Path:
    """Return a writable directory without putting user secrets in a release."""
    env = os.environ if environ is None else environ
    override = env.get("DARKLINE_DATA_DIR", "").strip()
    if override:
        return Path(override).expanduser()

    if not is_frozen:
        return server_data_dir

    if (platform_name or sys.platform) != "win32":
        xdg_data_home = Path(env.get("XDG_DATA_HOME", ""))
        if xdg_data_home.is_absolute():
            return xdg_data_home / "darkline"
        return Path.home() / ".local" / "share" / "darkline"

    local_app_data = env.get("LOCALAPPDATA", "").strip()
    if local_app_data:
        return Path(local_app_data) / "Darkline" / "data"
    return Path.home() / "AppData" / "Local" / "Darkline" / "data"


def copy_seed_file(source: Path, destination: Path) -> bool:
    """Copy bundled starter content only when a player does not already have it."""
    if destination.exists() or not source.exists():
        return False
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)
    return True


def restore_tutorial_images(seed_dir: Path, data_dir: Path) -> None:
    """Repair missing starter images while preserving players' existing files."""
    images = Path("images") / "tutorial_001"
    for source in (seed_dir / images).glob("*"):
        if source.is_file():
            copy_seed_file(source, data_dir / images / source.name)


def resolve_bundled_resource_dir(
    environ: Mapping[str, str] | None = None,
    *,
    is_frozen: bool,
    server_dir: Path,
    bundle_dir: Path,
) -> Path:
    """Return the read-only resource root used by source and frozen builds."""
    env = os.environ if environ is None else environ
    override = env.get("DARKLINE_WEB_DIR", "").strip()
    if override:
        return Path(override).expanduser()
    if is_frozen:
        return bundle_dir / "web"
    return server_dir.parent / "client" / "dist"
