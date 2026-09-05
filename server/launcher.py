"""Windows entry point for the self-contained Darkline release."""
from __future__ import annotations

import os
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path


def _bundle_dir() -> Path:
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))


def _find_available_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def _configure_runtime(bundle_dir: Path) -> None:
    local_app_data = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    os.environ.setdefault("DARKLINE_DATA_DIR", str(local_app_data / "Darkline" / "data"))
    os.environ.setdefault("DARKLINE_WEB_DIR", str(bundle_dir / "web"))


def main() -> None:
    bundle_dir = _bundle_dir()
    _configure_runtime(bundle_dir)

    import uvicorn
    from src.main import app

    port = _find_available_port()
    url = f"http://127.0.0.1:{port}"

    def open_game() -> None:
        time.sleep(0.8)
        webbrowser.open(url)

    threading.Thread(target=open_game, daemon=True).start()
    print(f"Darkline is running at {url}. Close this window to stop the game.")
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
