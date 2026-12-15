"""Provide a pinned llama.cpp `llama-server` (the offline translation engine) for the desktop bundle, verifying the SHA256.

    python scripts/fetch_llama.py [--target windows-x64] [--out .cache/llama]

Sources and checksums live in packaging/llama-manifest.json. Prints the folder holding llama-server and its libraries;
pass it to scripts/build_sidecar.py with --llama-dir. The model itself is never bundled: users download it in Settings.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

from fetch_ffmpeg import detect_target  # same target names as the ffmpeg manifest

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "packaging" / "llama-manifest.json"
EXE = ".exe" if sys.platform == "win32" else ""
LIB_SUFFIXES = (".dll", ".so", ".dylib", ".metal")
# The archive ships the whole llama.cpp tool set as multi-call launchers over shared libraries. The translator only starts
# llama-server (which loads llama-server-impl, llama-common, llama, mtmd and the ggml backends), so the libraries of the other
# tools and the RPC backend (remote offloading, never used here) stay out of the installer.
UNUSED = ("llama-cli", "llama-bench", "llama-perplexity", "llama-quantize", "llama-completion", "llama-batched-bench",
          "llama-fit-params", "ggml-rpc", "libggml-rpc")


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def download(url: str, sha256: str, dest_dir: Path) -> Path:
    dest = dest_dir / url.rsplit("/", 1)[-1]
    if not (dest.is_file() and sha256_of(dest) == sha256):
        print(f"downloading {url}", flush=True)
        request = urllib.request.Request(url, headers={"User-Agent": "oly-build"})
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


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--target", default=detect_target())
    ap.add_argument("--out", type=Path, default=ROOT / ".cache" / "llama")
    args = ap.parse_args()
    spec = json.loads(MANIFEST.read_text("utf-8"))["targets"].get(args.target)
    if spec is None:
        raise SystemExit(f"no llama.cpp entry for {args.target} in {MANIFEST.name}")
    out = args.out / args.target
    if (out / f"llama-server{EXE}").is_file():
        print(out)
        return 0
    work = args.out / f"{args.target}-work"
    work.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    extract(download(spec["url"], spec["sha256"], work), work / "unpacked")
    server = next((work / "unpacked").rglob(f"llama-server{EXE}"), None)
    if server is None:
        raise SystemExit("llama-server not found in the downloaded archive")
    for f in server.parent.iterdir():  # the server plus the libraries it loads (ggml backends, Vulkan/Metal shaders)
        if f.name.startswith(UNUSED):
            continue
        if f == server or f.suffix in LIB_SUFFIXES or ".so." in f.name or f.name.startswith("LICENSE"):
            shutil.copy2(f, out / f.name)
    (out / f"llama-server{EXE}").chmod(0o755)
    shutil.rmtree(work, ignore_errors=True)
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
