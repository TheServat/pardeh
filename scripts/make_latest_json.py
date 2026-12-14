"""Write the Tauri updater manifest (latest.json) from collected, signed artifacts.

    python scripts/make_latest_json.py --assets release-assets --repo OWNER/REPO --tag v1.2.3 > latest.json

Only platforms that have a .sig next to their updater artifact are listed. Prints nothing and exits 3 when no artifact
was signed (the release then simply has no auto-update manifest).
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
    "darwin-x86_64": ("macos-x64", ".app.tar.gz"),
    "linux-x86_64": ("linux-x64", ".AppImage"),
}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--assets", type=Path, required=True)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--notes", default="")
    args = ap.parse_args()

    version = args.tag.removeprefix("v")
    platforms = {}
    for key, (target, suffix) in PLATFORMS.items():
        name = f"Oly_{version}_{target}{suffix}"
        sig = args.assets / f"{name}.sig"
        if sig.is_file():
            url = f"https://github.com/{args.repo}/releases/download/{args.tag}/{name}"
            platforms[key] = {"signature": sig.read_text("utf-8").strip(), "url": url}
    if not platforms:
        return 3
    manifest = {
        "version": version,
        "notes": args.notes,
        "pub_date": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "platforms": platforms,
    }
    json.dump(manifest, sys.stdout, indent=2)
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
