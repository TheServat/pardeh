"""Build the `oly-tinyasr` speech helper (engines/tinyasr-cli) for the desktop bundle.

    python scripts/build_tinyasr.py [--target windows-x64] [--out .cache/tinyasr]

The helper is about 1 MB, so it is built from source on every release runner (no prebuilt download to trust) and bundled with the
app; the recognition model (35 MB) is downloaded by the user in Settings. Prints the folder holding the helper and its LICENSE;
pass it to scripts/build_sidecar.py with --tinyasr-dir. The vendored tinyasr source is GPL-3.0-or-later, like the app.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

from fetch_ffmpeg import detect_target  # same target names as the ffmpeg manifest

ROOT = Path(__file__).resolve().parents[1]
CRATE = ROOT / "engines" / "tinyasr-cli"
EXE = ".exe" if sys.platform == "win32" else ""
TRIPLES = {"windows-x64": "x86_64-pc-windows-msvc", "linux-x64": "x86_64-unknown-linux-gnu",
           "macos-arm64": "aarch64-apple-darwin", "macos-x64": "x86_64-apple-darwin"}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--target", default=detect_target(), choices=sorted(TRIPLES))
    ap.add_argument("--out", type=Path, default=ROOT / ".cache" / "tinyasr")
    args = ap.parse_args()
    out = args.out / args.target
    subprocess.run(["cargo", "build", "--release", "--locked", "--target", TRIPLES[args.target]], cwd=CRATE, check=True,
                   stdout=sys.stderr)  # progress goes to stderr: stdout carries only the folder (the workflow reads it)
    exe = CRATE / "target" / TRIPLES[args.target] / "release" / f"oly-tinyasr{EXE}"
    if not exe.is_file():
        raise SystemExit(f"build did not produce {exe}")
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    shutil.copy2(exe, out / exe.name)
    (out / exe.name).chmod(0o755)
    shutil.copy2(CRATE / "vendor" / "tinyasr" / "LICENSE", out / "LICENSE-tinyasr")
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
