"""Freeze the backend into the desktop app's sidecar folder (PyInstaller onedir).

    python scripts/build_sidecar.py [--ffmpeg-dir DIR] [--llama-dir DIR] [--tinyasr-dir DIR] [--out DIR] [--skip-frontend]

Result: desktop/src-tauri/binaries/pardeh-backend/ holding the executable, the built frontend (frontend_dist/),
deno (tools/) and, when --ffmpeg-dir is given (see scripts/fetch_ffmpeg.py), ffmpeg + ffprobe (ffmpeg/) and, when --llama-dir is given (see scripts/fetch_llama.py), llama-server for the
built-in offline translator (llama/) and, when --tinyasr-dir is given (see scripts/build_tinyasr.py), the oly-tinyasr speech helper (tinyasr/). AI models are never bundled: users download them in Settings.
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
    ap.add_argument("--llama-dir", type=Path, help="folder with llama-server and its libraries (from scripts/fetch_llama.py)")
    ap.add_argument("--tinyasr-dir", type=Path, help="folder with the oly-tinyasr helper (from scripts/build_tinyasr.py)")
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
    # Licence and notices travel with every installer (GPL, MIT/BSD/Apache notice terms): LICENSE plus a freshly generated
    # THIRD_PARTY_NOTICES.md with the licence texts. The generator fails on a disallowed licence, so a bad dependency stops the build.
    shutil.copy2(ROOT / "LICENSE", target / "LICENSE")
    run(["uv", "run", "--frozen", "python", str(ROOT / "scripts" / "gen_notices.py"), "--texts", "--strict", "--out", str(target)], BACKEND)
    (target / "tools").mkdir()
    shutil.copy2(find_deno(), target / "tools" / f"deno{EXE}")
    if args.ffmpeg_dir:
        (target / "ffmpeg").mkdir()
        for item in args.ffmpeg_dir.iterdir():  # ffmpeg, ffprobe and, for a shared build, the libav*.dll beside them
            if item.is_file():
                shutil.copy2(item, target / "ffmpeg" / item.name)
    if args.llama_dir:
        shutil.copytree(args.llama_dir, target / "llama")
    if args.tinyasr_dir:
        shutil.copytree(args.tinyasr_dir, target / "tinyasr")
    print(f"sidecar ready: {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
