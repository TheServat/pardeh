"""yt-dlp wrapper (Python API, never a shell). All network calls have timeouts."""
from __future__ import annotations

import importlib
import os
import shutil
import subprocess
import sys
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from ..domain.errors import Cancelled, Invalid

ProgressCb = Callable[[float, str], None]
SOCKET_TIMEOUT = 30


def ensure_tools_on_path() -> None:
    """Make the venv's Scripts/bin dir (holding `deno`) visible to yt-dlp."""
    scripts = str(Path(sys.executable).parent)
    if scripts not in os.environ.get("PATH", "").split(os.pathsep):
        os.environ["PATH"] = scripts + os.pathsep + os.environ.get("PATH", "")


@dataclass
class Entry:
    id: str
    title: str
    url: str
    duration: float = 0


@dataclass
class Probe:
    kind: str  # video | playlist
    id: str
    title: str
    url: str
    duration: float = 0
    entries: list[Entry] = field(default_factory=list)
    manual_subs: list[str] = field(default_factory=list)
    auto_subs: list[str] = field(default_factory=list)
    est_bytes: int = 0


@dataclass
class DownloadResult:
    file: Path
    thumb: Path | None
    title: str
    duration: float


class Downloader:
    """Interface so tests can substitute a fake."""

    def probe(self, url: str, max_height: int) -> Probe: ...
    def download(self, url: str, dest: Path, max_height: int, progress: ProgressCb, cancel: threading.Event) -> DownloadResult: ...
    def fetch_subtitles(self, url: str, dest: Path, langs: list[str], probe: Probe) -> dict[str, tuple[str, Path]]: ...
    def update(self) -> dict[str, str]: ...
    def version(self) -> str: ...


def _fmt(max_height: int) -> str:
    return f"bv*[height<={max_height}]+ba/b[height<={max_height}]/b"


class YtDlpDownloader(Downloader):
    def __init__(self) -> None:
        ensure_tools_on_path()

    @staticmethod
    def _yt():
        return importlib.import_module("yt_dlp")

    def _base(self) -> dict[str, Any]:
        return {"quiet": True, "no_warnings": True, "noprogress": True, "socket_timeout": SOCKET_TIMEOUT,
                "retries": 3, "fragment_retries": 3, "extractor_retries": 2, "noplaylist": True,
                "js_runtimes": {"deno": {}} if shutil.which("deno") else {}}

    def version(self) -> str:
        return importlib.import_module("yt_dlp.version").__version__

    def probe(self, url: str, max_height: int) -> Probe:
        yt = self._yt()
        is_playlist = "/playlist" in url and "list=" in url
        opts = {**self._base(), "noplaylist": not is_playlist, "extract_flat": "in_playlist" if is_playlist else False,
                "format": _fmt(max_height), "skip_download": True}
        try:
            with yt.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)
        except yt.utils.DownloadError as e:
            raise Invalid(f"Could not read this URL: {_clean_err(e)}") from e
        if info is None:
            raise Invalid("Nothing found at this URL")
        if info.get("_type") == "playlist" or info.get("entries") is not None:
            entries = [Entry(e["id"], e.get("title") or e["id"], e.get("url") or f"https://www.youtube.com/watch?v={e['id']}",
                             float(e.get("duration") or 0)) for e in info["entries"] if e and e.get("id")]
            return Probe("playlist", info.get("id") or "", info.get("title") or "Playlist", url, entries=entries)
        sizes = [f.get("filesize") or f.get("filesize_approx") or 0 for f in info.get("requested_formats") or [info]]
        dur = float(info.get("duration") or 0)
        return Probe("video", info["id"], info.get("title") or info["id"], info.get("webpage_url") or url, dur,
                     manual_subs=sorted((info.get("subtitles") or {}).keys()),
                     auto_subs=sorted((info.get("automatic_captions") or {}).keys()),
                     est_bytes=int(sum(sizes)) or int(dur * 400_000))

    def download(self, url: str, dest: Path, max_height: int, progress: ProgressCb, cancel: threading.Event) -> DownloadResult:
        yt = self._yt()
        dest.mkdir(parents=True, exist_ok=True)

        def hook(d: dict[str, Any]) -> None:
            if cancel.is_set():
                raise Cancelled()
            if d.get("status") == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                if total:
                    progress(min(d["downloaded_bytes"] / total, 1.0), f"{(d.get('_speed_str') or '').strip()}")

        opts = {**self._base(), "format": _fmt(max_height), "merge_output_format": "mp4",
                "outtmpl": str(dest / "%(id)s.%(ext)s"), "writethumbnail": True, "progress_hooks": [hook],
                "postprocessors": [{"key": "FFmpegThumbnailsConvertor", "format": "jpg", "when": "before_dl"}],
                "continuedl": True}
        try:
            with yt.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=True)
        except yt.utils.DownloadError as e:
            if cancel.is_set():
                raise Cancelled() from e
            raise RuntimeError(_clean_err(e)) from e
        vid = info["id"]
        file = next((p for p in sorted(dest.glob(f"{vid}.*")) if p.suffix in (".mp4", ".mkv", ".webm")), None)
        if file is None:
            raise RuntimeError("Download finished but no video file was produced")
        thumb = dest / f"{vid}.jpg"
        return DownloadResult(file, thumb if thumb.exists() else None, info.get("title") or vid, float(info.get("duration") or 0))

    def fetch_subtitles(self, url: str, dest: Path, langs: list[str], probe: Probe) -> dict[str, tuple[str, Path]]:
        yt = self._yt()
        wanted = [l for l in langs if l in probe.manual_subs or l in probe.auto_subs]
        if not wanted:
            return {}
        opts = {**self._base(), "skip_download": True, "writesubtitles": True, "writeautomaticsub": True,
                "subtitleslangs": wanted, "subtitlesformat": "vtt", "outtmpl": str(dest / "%(id)s.%(ext)s")}
        with yt.YoutubeDL(opts) as ydl:
            ydl.extract_info(url, download=True)
        found: dict[str, tuple[str, Path]] = {}
        for lang in wanted:
            f = dest / f"{probe.id}.{lang}.vtt"
            if f.exists():
                found[lang] = ("manual" if lang in probe.manual_subs else "auto", f)
        return found

    def update(self) -> dict[str, str]:
        before = self.version()
        pkgs = ["yt-dlp[default]", "bgutil-ytdlp-pot-provider"]
        uv = shutil.which("uv")
        cmd = [uv, "pip", "install", "--python", sys.executable, "-U", *pkgs] if uv else [sys.executable, "-m", "pip", "install", "-U", *pkgs]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300, check=False)  # fixed argv, no shell
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr.strip()[-500:] or "update failed")
        for name in [m for m in sys.modules if m == "yt_dlp" or m.startswith("yt_dlp.") or m.startswith("yt_dlp_plugins")]:
            del sys.modules[name]  # next call imports the new version
        return {"before": before, "after": self.version()}


def _clean_err(e: Exception) -> str:
    return str(e).replace("ERROR: ", "").strip()[:400]
