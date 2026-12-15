"""Copy the installers `tauri build` produced into one folder with unique, descriptive names.

    python scripts/collect_artifacts.py --target macos-arm64 --out release-assets

Pisheyar_<version>_<target>.<ext>, plus the matching .sig when the build was signed for the updater. The generic names
Tauri uses (for example Pisheyar.app.tar.gz) would collide between the two macOS builds.
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / "desktop" / "src-tauri" / "target" / "release" / "bundle"
# (bundle sub-folder, glob, suffix of the published name)
KINDS = [
    ("nsis", "*-setup.exe", "-setup.exe"),
    ("msi", "*.msi", ".msi"),
    ("dmg", "*.dmg", ".dmg"),
    ("macos", "*.app.tar.gz", ".app.tar.gz"),
    ("appimage", "*.AppImage", ".AppImage"),
    ("deb", "*.deb", ".deb"),
]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--target", required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--bundle-dir", type=Path, default=BUNDLE)
    args = ap.parse_args()

    version = (ROOT / "VERSION").read_text("utf-8").strip()
    args.out.mkdir(parents=True, exist_ok=True)
    copied = 0
    for folder, pattern, suffix in KINDS:
        for src in sorted((args.bundle_dir / folder).glob(pattern)):
            name = f"Pisheyar_{version}_{args.target}{suffix}"
            shutil.copy2(src, args.out / name)
            sig = src.with_name(src.name + ".sig")
            if sig.is_file():
                shutil.copy2(sig, args.out / f"{name}.sig")
            print("collected", name)
            copied += 1
    if not copied:
        print(f"no installers found under {args.bundle_dir}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
