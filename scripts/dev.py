"""Start Pardeh for development: backend (auto-reload) + Vite dev server.

    python scripts/dev.py          # backend :8765 + frontend :5173 (open the latter)
    python scripts/dev.py --prod   # build the frontend, serve everything from :8765
"""
from __future__ import annotations

import os
import signal
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND, FRONTEND = ROOT / "backend", ROOT / "frontend"
VENV_PY = BACKEND / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
NPM = "npm.cmd" if os.name == "nt" else "npm"


def main() -> int:
    if not VENV_PY.exists():
        print("Backend venv missing. Run: cd backend && uv sync", file=sys.stderr)
        return 1
    prod = "--prod" in sys.argv
    if not (FRONTEND / "node_modules").exists():
        subprocess.run([NPM, "install"], cwd=FRONTEND, check=True)
    procs: list[subprocess.Popen] = []
    try:
        if prod:
            subprocess.run([NPM, "run", "build"], cwd=FRONTEND, check=True)
            procs.append(subprocess.Popen([str(VENV_PY), "-m", "pardeh.main"], cwd=BACKEND))
            print("\nPardeh: http://127.0.0.1:8765")
        else:
            # The Vite dev server is a second origin; the engine accepts it only when told so explicitly.
            dev_env = {**os.environ, "OLY_DEV_ORIGINS": "http://127.0.0.1:5173,http://localhost:5173"}
            procs.append(subprocess.Popen([str(VENV_PY), "-m", "uvicorn", "pardeh.api.factory:app", "--reload", "--host", "127.0.0.1",
                                           "--port", "8765"], cwd=BACKEND, env=dev_env))
            procs.append(subprocess.Popen([NPM, "run", "dev"], cwd=FRONTEND))
            print("\nPardeh dev: open http://127.0.0.1:5173  (API on :8765)")
        procs[0].wait() if prod else [p.wait() for p in procs[:1]]
    except KeyboardInterrupt:
        pass
    finally:
        for p in procs:
            if p.poll() is None:
                p.send_signal(signal.SIGTERM)
        for p in procs:
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()
    return 0


if __name__ == "__main__":
    sys.exit(main())
