"""Freeze the backend into the desktop app's sidecar folder (PyInstaller onedir).

    python scripts/build_sidecar.py [--ffmpeg-dir DIR] [--out DIR] [--skip-frontend]

Result: desktop/src-tauri/binaries/pardeh-backend/ holding the executable, the built frontend (frontend_dist/),
deno (tools/) and, when --ffmpeg-dir is given (see scripts/fetch_ffmpeg.py), ffmpeg + ffprobe (ffmpeg/).
Requires `uv sync --frozen` in backend/ and Node for the frontend build.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND, FRONTEND = ROOT / "backend", ROOT / "frontend"
EXE = ".exe" if sys.platform == "win32" else ""
PYINSTALLER = "pyinstaller==6.*"


def run(cmd: list[str], cwd: Path) -> None:
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=cwd, check=True)


def find_deno() -> Path:
    """The deno binary shipped by the `deno` PyPI package in the backend environment."""
    code = "import deno; print(deno.find_deno_bin())"
    out = subprocess.run(["uv", "run", "--frozen", "python", "-c", code], cwd=BACKEND, check=True, capture_output=True, text=True)
    path = Path(out.stdout.strip().splitlines()[-1])
    if not path.is_file():
        raise SystemExit(f"deno binary not found at {path}")
    return path


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=ROOT / "desktop" / "src-tauri" / "binaries")
    ap.add_argument("--ffmpeg-dir", type=Path, help="folder with ffmpeg and ffprobe (from scripts/fetch_ffmpeg.py)")
    ap.add_argument("--skip-frontend", action="store_true", help="reuse an existing frontend/dist")
    args = ap.parse_args()

    npm = "npm.cmd" if sys.platform == "win32" else "npm"
    if not args.skip_frontend:
        if not (FRONTEND / "node_modules").exists():
            run([npm, "ci"], FRONTEND)
        run([npm, "run", "build"], FRONTEND)
    if not (FRONTEND / "dist" / "index.html").is_file():
        raise SystemExit("frontend/dist is missing: build the frontend first")

    work = ROOT / "build" / "pyinstaller"
    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / "pardeh-backend"
    if target.exists():
        shutil.rmtree(target)
    run(["uv", "run", "--frozen", "--with", PYINSTALLER, "pyinstaller", "--noconfirm", "--clean",
         "--distpath", str(args.out), "--workpath", str(work), "pardeh.spec"], BACKEND)

    shutil.copytree(FRONTEND / "dist", target / "frontend_dist")
    (target / "tools").mkdir()
    shutil.copy2(find_deno(), target / "tools" / f"deno{EXE}")
    if args.ffmpeg_dir:
        (target / "ffmpeg").mkdir()
        for tool in ("ffmpeg", "ffprobe"):
            shutil.copy2(args.ffmpeg_dir / f"{tool}{EXE}", target / "ffmpeg" / f"{tool}{EXE}")
    print(f"sidecar ready: {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
