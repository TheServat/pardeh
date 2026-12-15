"""Write the Tauri updater manifest (latest.json) from collected, signed artifacts.

    python scripts/make_latest_json.py --assets release-assets --repo OWNER/REPO --tag v1.2.3 > latest.json

Strict by default: every platform needs its updater artifact and a .sig next to it, otherwise nothing is printed and
the exit code is 3 (an incomplete manifest would silently leave some users without updates). `--allow-partial` lists
only the signed platforms. Every URL points at this repository's GitHub release over HTTPS.
"""
from __future__ import annotations

import argparse
import datetime
import json
import sys
from pathlib import Path

# platform key in latest.json -> (target in the file name, suffix of the artifact the updater installs)
PLATFORMS = {
    "windows-x86_64": ("windows-x64", "-setup.exe"),
    "darwin-aarch64": ("macos-arm64", ".app.tar.gz"),
    # No darwin-x86_64: Intel macOS is not built (onnxruntime ships no macOS x86_64 wheels).
    "linux-x86_64": ("linux-x64", ".AppImage"),
}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--assets", type=Path, required=True)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--notes", default="")
    ap.add_argument("--notes-file", type=Path, help="release notes text (a file, so the shell never has to quote it)")
    ap.add_argument("--allow-partial", action="store_true")
    args = ap.parse_args()

    version = args.tag.removeprefix("v")
    notes = args.notes_file.read_text("utf-8").strip() if args.notes_file and args.notes_file.is_file() else args.notes
    platforms = {}
    missing = []
    for key, (target, suffix) in PLATFORMS.items():
        name = f"Pisheyar_{version}_{target}{suffix}"
        sig = args.assets / f"{name}.sig"
        if sig.is_file():
            url = f"https://github.com/{args.repo}/releases/download/{args.tag}/{name}"
            platforms[key] = {"signature": sig.read_text("utf-8").strip(), "url": url}
        else:
            missing.append(key)
    if not platforms or (missing and not args.allow_partial):
        if missing:
            print(f"missing signed updater artifact for: {', '.join(missing)}", file=sys.stderr)
        return 3
    manifest = {
        "version": version,
        "notes": notes,
        "pub_date": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "platforms": platforms,
    }
    json.dump(manifest, sys.stdout, indent=2)
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
