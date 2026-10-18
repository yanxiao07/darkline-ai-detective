"""Build a native Linux release. Run inside a Python virtual environment."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", default="0.2.3-rc.1")
    parser.add_argument("--skip-frontend", action="store_true",
                        help="Use client/dist already built from this checkout")
    args = parser.parse_args()
    if sys.platform != "linux":
        parser.error("Build on Linux; PyInstaller cannot cross-compile from Windows.")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]*", args.version):
        parser.error("Invalid version")
    arch = platform.machine()
    if arch not in {"x86_64", "aarch64"}:
        parser.error(f"Unsupported architecture: {arch}")
    name = f"Darkline-Linux-{arch}-v{args.version}"
    output = ROOT / "release"
    archive = output / f"{name}.tar.gz"
    if archive.exists():
        parser.error(f"Output already exists: {archive}; choose a new version or move it first")
    if not args.skip_frontend:
        subprocess.run(["npm", "ci"], cwd=ROOT / "client", check=True)
        subprocess.run(["npm", "run", "build"], cwd=ROOT / "client", check=True)
    if not (ROOT / "client/dist/index.html").is_file():
        parser.error("client/dist is missing; build the frontend first")
    subprocess.run([sys.executable, "-m", "pip", "install", "-r",
                    str(ROOT / "server/requirements-release.txt")], check=True)
    output.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="darkline-build-") as temporary:
        stage = Path(temporary)
        web = stage / "web"
        shutil.copytree(ROOT / "client/dist", web)
        custom_audio = web / "audio/custom"
        if custom_audio.exists():
            shutil.rmtree(custom_audio)
        seed = stage / "seed"
        seed.mkdir()
        shutil.copy2(ROOT / "server/data/cases/tutorial_001.json", seed)
        command = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
                   "--name", "Darkline", "--onedir", "--console",
                   "--exclude-module", "pytest", "--exclude-module", "sqlalchemy.testing",
                   "--exclude-module", "aiosqlite.tests",
                   "--paths", str(ROOT / "server"),
                   "--distpath", str(stage / "dist"),
                   "--workpath", str(stage / "work"), "--specpath", str(stage),
                   "--add-data", f"{web}:web", "--add-data", f"{seed}:seed"]
        for module in ("langchain", "langchain_openai", "langgraph", "pydantic_settings",
                       "sqlalchemy", "aiosqlite", "sse_starlette"):
            command.extend(["--collect-all", module])
        command.append(str(ROOT / "server/launcher.py"))
        subprocess.run(command, cwd=stage, check=True)
        package = stage / "dist/Darkline"
        shutil.copy2(ROOT / "LICENSE", package)
        shutil.copy2(ROOT / "docs/linux-release.md", package / "README-Linux.md")
        shutil.copy2(ROOT / "scripts/darkline.service", package)
        metadata = {"version": args.version, "architecture": arch,
                    "python": platform.python_version()}
        revision = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT,
                                  capture_output=True, text=True) if shutil.which("git") else None
        metadata["source_commit"] = os.environ.get("DARKLINE_BUILD_COMMIT") or (
            revision.stdout.strip() if revision and revision.returncode == 0 else "unknown")
        (package / "build-info.json").write_text(json.dumps(metadata, indent=2) + "\n")
        # Validate the actual frozen application before creating a distributable archive.
        subprocess.run([sys.executable, str(ROOT / "scripts/smoke-linux-release.py"),
                        str(package / "Darkline")], check=True)
        with tarfile.open(archive, "w:gz") as bundle:
            bundle.add(package, arcname=name)
    with archive.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    archive.with_suffix(archive.suffix + ".sha256").write_text(f"{digest}  {archive.name}\n")
    print(f"Release created: {archive}", flush=True)


if __name__ == "__main__":
    main()
