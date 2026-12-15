"""Provide a pinned LGPL ffmpeg + ffprobe for the desktop bundle, verifying every download's SHA256.

    python scripts/fetch_ffmpeg.py [--target windows-x64] [--out .cache/ffmpeg]

Sources and checksums live in packaging/ffmpeg-manifest.json. Windows uses a pinned shared build (two small executables
plus one set of libav*.dll, about 100 MB smaller installed than two static executables), Linux a pinned static build; macOS has no
trustworthy LGPL static build, so the pinned ffmpeg and LAME source tarballs are verified and compiled here
(--disable-gpl --disable-nonfree, static LAME for MP3 export). Prints the folder holding ffmpeg, ffprobe and, for a shared build, the libav*.dll they load.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import multiprocessing
import platform
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "packaging" / "ffmpeg-manifest.json"
EXE = ".exe" if sys.platform == "win32" else ""
TOOLS = ("ffmpeg", "ffprobe")


def detect_target() -> str:
    machine = platform.machine().lower()
    arch = "arm64" if machine in ("arm64", "aarch64") else "x64"
    system = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")
    return f"{system}-{arch}"


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def download(url: str, sha256: str, dest_dir: Path) -> Path:
    """Download to dest_dir (reusing a verified earlier copy). A checksum mismatch deletes the file and aborts."""
    dest = dest_dir / url.rsplit("/", 1)[-1]
    if not (dest.is_file() and sha256_of(dest) == sha256):
        print(f"downloading {url}", flush=True)
        request = urllib.request.Request(url, headers={"User-Agent": "pardeh-build"})
        with urllib.request.urlopen(request, timeout=120) as resp, dest.open("wb") as out:  # noqa: S310 (https, pinned)
            shutil.copyfileobj(resp, out)
    actual = sha256_of(dest)
    if actual != sha256:
        dest.unlink(missing_ok=True)
        raise SystemExit(f"SHA256 mismatch for {url}\n  expected {sha256}\n  actual   {actual}")
    return dest


def extract(archive: Path, dest: Path) -> None:
    if archive.suffix == ".zip":
        with zipfile.ZipFile(archive) as z:
            z.extractall(dest)
    else:
        with tarfile.open(archive) as t:
            t.extractall(dest, filter="data")


def run(cmd: list[str], cwd: Path) -> None:
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=cwd, check=True)


def from_archive(spec: dict, work: Path, out: Path) -> None:
    extract(download(spec["url"], spec["sha256"], work), work / "unpacked")
    for tool in TOOLS:
        found = next((work / "unpacked").rglob(f"bin/{tool}{EXE}"), None)
        if found is None:
            raise SystemExit(f"{tool}{EXE} not found in the downloaded archive")
        shutil.copy2(found, out / f"{tool}{EXE}")
        if spec.get("shared"):
            # Shared build: ffmpeg and ffprobe are small launchers over one set of libav*.dll, so the codecs are stored once,
            # not twice as in a static build (ffplay and the import libraries are left out).
            for lib in found.parent.glob("*.dll"):
                shutil.copy2(lib, out / lib.name)


def from_source(spec: dict, work: Path, out: Path) -> None:
    jobs = str(multiprocessing.cpu_count())
    prefix = work / "prefix"
    for name in ("lame", "ffmpeg"):
        extract(download(spec[name]["url"], spec[name]["sha256"], work), work / "src")
    lame = next((work / "src").glob("lame-*"))
    ffmpeg = next((work / "src").glob("ffmpeg-*"))
    run(["./configure", f"--prefix={prefix}", "--disable-shared", "--enable-static", "--disable-frontend", "--disable-decoder"], lame)
    run(["make", "-j", jobs, "install"], lame)
    run(["./configure", f"--prefix={prefix}", "--disable-gpl", "--disable-nonfree", "--disable-doc", "--disable-ffplay",
         "--enable-libmp3lame", f"--extra-cflags=-I{prefix}/include", f"--extra-ldflags=-L{prefix}/lib"], ffmpeg)
    run(["make", "-j", jobs], ffmpeg)
    for tool in TOOLS:
        shutil.copy2(ffmpeg / tool, out / tool)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--target", default=detect_target())
    ap.add_argument("--out", type=Path, default=ROOT / ".cache" / "ffmpeg")
    args = ap.parse_args()

    spec = json.loads(MANIFEST.read_text("utf-8"))["targets"].get(args.target)
    if spec is None:
        raise SystemExit(f"no ffmpeg entry for {args.target} in {MANIFEST.name}")
    out = args.out / args.target
    if all((out / f"{t}{EXE}").is_file() for t in TOOLS):
        print(out)  # already built in an earlier run (the CI cache restores this folder)
        return 0
    work = args.out / f"{args.target}-work"
    work.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    (from_source if spec["kind"] == "source" else from_archive)(spec, work, out)
    for tool in TOOLS:
        (out / f"{tool}{EXE}").chmod(0o755)
    shutil.rmtree(work, ignore_errors=True)
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
