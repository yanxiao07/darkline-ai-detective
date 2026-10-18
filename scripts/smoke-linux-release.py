"""Check a frozen release using isolated data, including a process restart."""
from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import quote
from pathlib import Path


def main() -> None:
    binary = Path(sys.argv[1]).resolve()
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    base = f"http://127.0.0.1:{port}"

    def request(path, method="GET", payload=None):
        data = json.dumps(payload).encode() if payload is not None else None
        headers = {"Content-Type": "application/json"} if data else {}
        with urllib.request.urlopen(urllib.request.Request(base + path, data=data, headers=headers,
                                                         method=method), timeout=20) as response:
            body = response.read().decode()
            return json.loads(body) if "application/json" in response.headers.get("Content-Type", "") else body

    def check_image(url, expected):
        with urllib.request.urlopen(base + quote(url, safe='/'), timeout=5) as response:
            assert response.headers['Content-Type'].startswith('image/')
            assert response.read() == expected, url

    def media_urls(value):
        if isinstance(value, dict):
            for child in value.values():
                yield from media_urls(child)
        elif isinstance(value, list):
            for child in value:
                yield from media_urls(child)
        elif isinstance(value, str) and value.startswith('/media/'):
            yield value

    seed = binary.parent / '_internal/seed'
    tutorial = json.loads((seed / 'tutorial_001.json').read_text(encoding='utf-8'))
    image_urls = sorted(set(media_urls(tutorial)))
    assert len(image_urls) == 10
    expected_images = {url: (seed / 'images' / url.removeprefix('/media/')).read_bytes() for url in image_urls}

    with tempfile.TemporaryDirectory(prefix="darkline-smoke-") as temporary:
        root = Path(temporary)
        env = {key: value for key, value in os.environ.items()
               if key in {"PATH", "HOME", "LANG", "LC_ALL", "SYSTEMROOT", "TEMP", "TMP"}}
        command = [str(binary), "--host", "127.0.0.1", "--port", str(port),
                   "--no-browser", "--data-dir", str(root / "data")]
        with (root / "server.log").open("w+") as log:
            def start():
                process = subprocess.Popen(command, cwd=root, env=env, stdout=log, stderr=log)
                try:
                    for _ in range(120):
                        if process.poll() is not None:
                            raise RuntimeError("Release exited before becoming healthy")
                        try:
                            if request("/api/health")["status"] == "ok":
                                return process
                        except (OSError, urllib.error.URLError):
                            pass
                        time.sleep(0.25)
                    raise RuntimeError("Release startup timed out")
                except BaseException:
                    stop(process)
                    log.flush()
                    print((root / "server.log").read_text(), file=sys.stderr)
                    raise

            def stop(process):
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)

            process = start()
            try:
                html = request("/")
                assert '<div id="root">' in html
                asset = re.search(r'src="(/assets/[^"]+\.js)"', html)
                assert asset and len(request(asset.group(1))) > 1000
                assert '<div id="root">' in request("/settings")
                assert request("/api/cases")["cases"]
                case = request("/api/cases/tutorial_001")
                assert "solution" not in case
                for url, expected in expected_images.items():
                    check_image(url, expected)
                investigation = request("/api/cases/tutorial_001/investigate", "POST")
                inv_id = investigation["investigation_id"]
                assert request(f"/api/investigations/{inv_id}")["case_id"] == "tutorial_001"
                # Exercise the bundled LangChain/OpenAI HTTP stack without real keys or paid requests.
                received = []

                class Gateway(BaseHTTPRequestHandler):
                    def do_POST(self):
                        received.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
                        body = json.dumps({"id": "smoke", "object": "chat.completion", "created": 1,
                                           "model": "smoke-model", "choices": [{"index": 0,
                                           "message": {"role": "assistant", "content": "OK"},
                                           "finish_reason": "stop"}], "usage": {
                                           "prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}).encode()
                        self.send_response(200)
                        self.send_header("Content-Type", "application/json")
                        self.send_header("Content-Length", str(len(body)))
                        self.end_headers()
                        self.wfile.write(body)

                    def log_message(self, *args):
                        pass

                with ThreadingHTTPServer(("127.0.0.1", 0), Gateway) as gateway:
                    worker = threading.Thread(target=gateway.serve_forever, daemon=True)
                    worker.start()
                    try:
                        result = request("/api/settings/test", "POST", {"llm": {
                            "api_key": "smoke-only-fake-key", "model": "smoke-model",
                            "base_url": f"http://127.0.0.1:{gateway.server_port}/v1",
                            "compatibility_mode": "legacy"}})
                        assert result.get("ok") and result.get("reply") == "OK", result
                        assert received[0][0] == "/v1/chat/completions"
                        assert "max_tokens" in received[0][1]
                    finally:
                        gateway.shutdown()
                        worker.join(timeout=5)
            finally:
                stop(process)
            # Simulate an older installation missing an image, with a player-owned replacement elsewhere.
            missing, preserved = image_urls[:2]
            (root / 'data/images' / missing.removeprefix('/media/')).unlink()
            (root / 'data/images' / preserved.removeprefix('/media/')).write_bytes(b'player-owned-image')
            process = start()
            try:
                assert request(f"/api/investigations/{inv_id}")["case_id"] == "tutorial_001"
                assert (root / "data/game.db").is_file()
                assert (root / "data/cases/tutorial_001.json").is_file()
                check_image(missing, expected_images[missing])
                check_image(preserved, b'player-owned-image')
            finally:
                stop(process)
    print("Frozen release passed: health, frontend, assets, 10 tutorial images, image repair, investigation, model gateway, restart persistence.")


if __name__ == "__main__":
    main()
