"""Set or check the version everywhere. The VERSION file at the repo root is the single source of truth.

    python scripts/bump_version.py 0.2.0     # write VERSION and every file that mirrors it
    python scripts/bump_version.py --check   # exit 1 when a file disagrees with VERSION (used by CI and the release)
    python scripts/bump_version.py           # print the current version
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION_FILE = ROOT / "VERSION"
SEMVER = re.compile(r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.]+)?$")

# (file, pattern with one group around the version, human description). The first match is the one that counts.
TARGETS: list[tuple[str, str]] = [
    ("backend/pyproject.toml", r'(?m)^version = "([^"]+)"'),
    ("backend/uv.lock", r'(?m)^name = "pardeh"\nversion = "([^"]+)"'),
    ("frontend/package.json", r'(?m)^  "version": "([^"]+)"'),
    ("frontend/package-lock.json", r'(?m)^  "version": "([^"]+)"'),
    ("frontend/package-lock.json", r'(?s)"packages": \{\s*"": \{[^}]*?"version": "([^"]+)"'),
    ("desktop/package.json", r'(?m)^  "version": "([^"]+)"'),
    ("desktop/src-tauri/tauri.conf.json", r'(?m)^  "version": "([^"]+)"'),
    ("desktop/src-tauri/Cargo.toml", r'(?m)^version = "([^"]+)"'),
    ("desktop/src-tauri/Cargo.lock", r'(?m)^name = "oly-desktop"\nversion = "([^"]+)"'),
]


def current() -> str:
    return VERSION_FILE.read_text("utf-8").strip()


def read(path: str, pattern: str) -> str | None:
    file = ROOT / path
    if not file.is_file():
        return None
    match = re.search(pattern, file.read_text("utf-8"))
    return match.group(1) if match else None


def write(path: str, pattern: str, version: str) -> bool:
    file = ROOT / path
    if not file.is_file():
        return False
    text = file.read_text("utf-8")
    new, count = re.subn(pattern, lambda m: m.group(0).replace(m.group(1), version, 1), text, count=1)
    if count:
        file.write_text(new, "utf-8", newline="")
    return bool(count)


def check() -> int:
    want, bad = current(), []
    for path, pattern in TARGETS:
        have = read(path, pattern)
        if have is not None and have != want:
            bad.append(f"{path}: {have} (expected {want})")
    for line in bad:
        print("version mismatch:", line, file=sys.stderr)
    return 1 if bad else 0


def main(argv: list[str]) -> int:
    if not argv:
        print(current())
        return 0
    if argv == ["--check"]:
        return check()
    version = argv[0].removeprefix("v")
    if len(argv) != 1 or not SEMVER.match(version):
        print("usage: bump_version.py [X.Y.Z | --check]", file=sys.stderr)
        return 2
    VERSION_FILE.write_text(version + "\n", "utf-8")
    for path, pattern in TARGETS:
        if write(path, pattern, version):
            print("updated", path)
    return check()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
