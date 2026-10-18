"""Desktop and headless entry point for the self-contained Darkline release."""
from __future__ import annotations

import argparse
import os
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path

from src.runtime_paths import resolve_bundled_resource_dir, resolve_runtime_data_dir


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run Darkline locally or on a server.")
    parser.add_argument("--host", default="127.0.0.1", help="Listen address (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=0, help="Listen port; 0 selects a free port")
    parser.add_argument("--no-browser", action="store_true", help="Do not open a browser")
    parser.add_argument("--data-dir", type=Path, help="Directory for settings and saved games")
    options = parser.parse_args(argv)
    if not 0 <= options.port <= 65535:
        parser.error("--port must be between 0 and 65535")
    return options


def _bundle_dir() -> Path:
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))


def _find_available_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def _configure_runtime(bundle_dir: Path, data_dir: Path | None = None) -> None:
    server_dir = Path(__file__).resolve().parent
    data_path = data_dir if data_dir is not None else resolve_runtime_data_dir(
        is_frozen=True, server_data_dir=server_dir / "data",
    )
    os.environ["DARKLINE_DATA_DIR"] = str(data_path.expanduser().resolve())
    web_dir = resolve_bundled_resource_dir(
        is_frozen=bool(getattr(sys, "frozen", False)),
        server_dir=server_dir, bundle_dir=bundle_dir,
    )
    os.environ.setdefault("DARKLINE_WEB_DIR", str(web_dir))


def main(argv: list[str] | None = None) -> None:
    options = parse_args(argv)
    bundle_dir = _bundle_dir()
    _configure_runtime(bundle_dir, options.data_dir)

    import uvicorn
    from src.main import app

    port = options.port or _find_available_port()
    browser_host = "127.0.0.1" if options.host in {"0.0.0.0", "::"} else options.host
    if ":" in browser_host:
        browser_host = f"[{browser_host}]"
    url = f"http://{browser_host}:{port}"

    def open_game() -> None:
        time.sleep(0.8)
        webbrowser.open(url)

    if not options.no_browser:
        threading.Thread(target=open_game, daemon=True).start()
    print(f"Darkline listening on {options.host}:{port}; data: {os.environ['DARKLINE_DATA_DIR']}", flush=True)
    uvicorn.run(app, host=options.host, port=port, log_level="warning")


if __name__ == "__main__":
    main()
