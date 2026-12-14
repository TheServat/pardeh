"""Start the frozen sidecar the way the desktop shell does and check it end to end.

    python scripts/smoke_sidecar.py [path/to/pardeh-backend]

Checks: --version, /api/health, the launch-token gate, the bundled UI, ffmpeg and deno found, clean shutdown.
"""
from __future__ import annotations

import http.cookiejar
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXE = ".exe" if sys.platform == "win32" else ""
DEFAULT = ROOT / "desktop" / "src-tauri" / "binaries" / "pardeh-backend" / f"pardeh-backend{EXE}"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def fail(message: str) -> None:
    raise SystemExit(f"SMOKE FAILED: {message}")


def main() -> int:
    exe = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT
    version = subprocess.run([str(exe), "--version"], capture_output=True, text=True, timeout=120, check=True).stdout.strip()
    expected = (ROOT / "VERSION").read_text("utf-8").strip()
    if version != expected:
        fail(f"--version printed {version!r}, VERSION is {expected!r}")

    port, token = free_port(), secrets.token_hex(16)
    base = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory(prefix="pardeh-smoke-") as data:
        env = {**os.environ, "PARDEH_PORT": str(port), "PARDEH_DATA": data, "PARDEH_TOKEN": token, "PARDEH_HOST": "127.0.0.1"}
        log = Path(data) / "engine.log"
        with log.open("wb") as out:
            proc = subprocess.Popen([str(exe)], env=env, stdout=out, stderr=out, cwd=exe.parent)
            try:
                run_checks(base, token, proc)
            except BaseException:
                print(log.read_text("utf-8", errors="replace")[-3000:], file=sys.stderr)
                raise
            finally:
                if proc.poll() is None:
                    proc.kill()
                proc.wait()
    print(f"smoke ok: version {version}")
    return 0


def run_checks(base: str, token: str, proc: subprocess.Popen) -> None:
    deadline = time.monotonic() + 120
    while True:
        if proc.poll() is not None:
            fail(f"engine exited early with code {proc.returncode}")
        try:
            with urllib.request.urlopen(f"{base}/api/health", timeout=3) as r:
                if json.load(r)["status"] == "ok":
                    break
        except (urllib.error.URLError, OSError, ValueError):
            pass
        if time.monotonic() > deadline:
            fail("health did not answer within 120 s")
        time.sleep(0.5)

    plain = urllib.request.build_opener()
    try:
        plain.open(f"{base}/api/videos", timeout=5)
        fail("API answered without the launch token")
    except urllib.error.HTTPError as e:
        if e.code != 401:
            fail(f"expected 401 without token, got {e.code}")

    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    with opener.open(f"{base}/__launch?t={token}", timeout=5) as r:  # follows the redirect to the UI like the window does
        page = r.read().decode("utf-8", "replace")
    if "<div id=\"app\"" not in page:
        fail("the bundled UI was not served at /")
    with opener.open(f"{base}/api/system", timeout=10) as r:
        system = json.load(r)
    if not system.get("ffmpeg"):
        fail("ffmpeg not found")
    if not system.get("deno"):
        fail("deno not found")
    print("ffmpeg:", system.get("ffmpeg_path"))

    req = urllib.request.Request(f"{base}/api/desktop/shutdown", method="POST", headers={"x-pardeh-token": token})
    urllib.request.urlopen(req, timeout=5).close()
    try:
        proc.wait(timeout=30)
    except subprocess.TimeoutExpired:
        fail("engine did not stop after the shutdown request")


if __name__ == "__main__":
    sys.exit(main())
