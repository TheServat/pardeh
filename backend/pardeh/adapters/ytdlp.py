"""yt-dlp wrapper (Python API, never a shell). All network calls have timeouts."""
from __future__ import annotations

import importlib
import os
import re
import shutil
import subprocess
import sys
import logging
import threading
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .. import runtime
from ..domain.errors import Cancelled, Invalid, NeedsCookies

ProgressCb = Callable[[float, str], None]
SOCKET_TIMEOUT = 30
PROBE_TIMEOUT = 90
log = logging.getLogger("pardeh.ytdlp")


def ensure_tools_on_path() -> None:
    """Make the venv's Scripts/bin dir (holding `deno`) and any bundled tools visible to yt-dlp."""
    runtime.prepend_tool_dirs()
    if runtime.is_frozen():
        return  # the frozen app has no venv; deno is bundled under tools/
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
    chapters: list[tuple[float, str]] = field(default_factory=list)  # (start seconds, title) when YouTube has them
    channel: str = ""  # channel (else uploader) name from the yt-dlp info, used for the statistics page


@dataclass
class Feed:
    """The newest entries of a channel or playlist, newest first (used by subscriptions)."""
    title: str
    kind: str  # channel | playlist
    entries: list[Entry]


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
    def list_feed(self, url: str, limit: int) -> Feed: ...
    def update(self) -> dict[str, str]: ...
    def version(self) -> str: ...
    def set_cookies(self, browser: str, file: str) -> None: ...


def _fmt(max_height: int) -> str:
    return f"bv*[height<={max_height}]+ba/b[height<={max_height}]/b"


class YtDlpDownloader(Downloader):
    def __init__(self) -> None:
        ensure_tools_on_path()
        self._cookies: dict[str, Any] = {}

    def set_cookies(self, browser: str, file: str) -> None:
        self._cookies = {}
        if file and Path(file).is_file():
            self._cookies["cookiefile"] = file
        elif browser:
            self._cookies["cookiesfrombrowser"] = (browser,)

    @staticmethod
    def _yt():
        return importlib.import_module("yt_dlp")

    def _base(self) -> dict[str, Any]:
        return {"quiet": True, "no_warnings": True, "noprogress": True, "socket_timeout": SOCKET_TIMEOUT,
                "retries": 3, "fragment_retries": 3, "extractor_retries": 2, "noplaylist": True,
                "js_runtimes": {"deno": {}} if shutil.which("deno") else {}, **self._cookies}

    def version(self) -> str:
        return importlib.import_module("yt_dlp.version").__version__

    def probe(self, url: str, max_height: int) -> Probe:
        """Initial extraction with a hard overall timeout (extractors can stall on JS/PO-token work)."""
        pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="probe")
        try:
            return pool.submit(self._probe, url, max_height).result(timeout=PROBE_TIMEOUT)
        except FutureTimeout as e:
            raise RuntimeError("timeout: YouTube did not answer in time") from e
        finally:
            pool.shutdown(wait=False)

    def _probe(self, url: str, max_height: int) -> Probe:
        yt = self._yt()
        is_playlist = "/playlist" in url and "list=" in url
        opts = {**self._base(), "noplaylist": not is_playlist, "extract_flat": "in_playlist" if is_playlist else False,
                "format": _fmt(max_height), "skip_download": True}
        try:
            with yt.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)
        except yt.utils.DownloadError as e:
            raise _classify(e) or Invalid(f"Could not read this URL: {_clean_err(e)}") from e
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
                     est_bytes=int(sum(sizes)) or int(dur * 400_000),
                     channel=str(info.get("channel") or info.get("uploader") or "").strip()[:120],
                     chapters=[(float(c["start_time"]), str(c.get("title") or "").strip()) for c in info.get("chapters") or []
                               if c.get("start_time") is not None and str(c.get("title") or "").strip()])

    def list_feed(self, url: str, limit: int) -> Feed:
        """Newest `limit` entries without resolving each video (flat extraction), under a hard timeout."""
        pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="feed")
        try:
            return pool.submit(self._feed, url, limit).result(timeout=PROBE_TIMEOUT)
        except FutureTimeout as e:
            raise RuntimeError("timeout: YouTube did not answer in time") from e
        finally:
            pool.shutdown(wait=False)

    def _feed(self, url: str, limit: int) -> Feed:
        yt = self._yt()
        is_playlist = "list=" in url
        target = url if is_playlist or url.rstrip("/").endswith(("/videos", "/streams")) else url.rstrip("/") + "/videos"
        opts = {**self._base(), "noplaylist": False, "extract_flat": "in_playlist", "skip_download": True, "playlistend": limit,
                "lazy_playlist": True}
        try:
            with yt.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(target, download=False)
        except yt.utils.DownloadError as e:
            raise _classify(e) or Invalid(f"Could not read this URL: {_clean_err(e)}") from e
        if not info or info.get("entries") is None:
            raise Invalid("Nothing found at this URL")
        entries = [Entry(e["id"], e.get("title") or e["id"], e.get("url") or f"https://www.youtube.com/watch?v={e['id']}",
                         float(e.get("duration") or 0)) for e in info["entries"] if e and e.get("id") and len(str(e["id"])) == 11]
        title = re.sub(r" - Videos$", "", info.get("title") or "")
        return Feed(title or url, "playlist" if is_playlist else "channel", entries[:limit])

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
            raise _classify(e) or RuntimeError(_clean_err(e)) from e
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
        found: dict[str, tuple[str, Path]] = {}
        for lang in wanted:  # one request per language: a 429 on one must not lose the other
            opts = {**self._base(), "skip_download": True, "writesubtitles": True, "writeautomaticsub": True,
                    "subtitleslangs": [lang], "subtitlesformat": "vtt", "outtmpl": str(dest / "%(id)s.%(ext)s")}
            last: Exception | None = None
            for attempt in range(2):  # bounded retries with backoff for rate limits
                try:
                    with yt.YoutubeDL(opts) as ydl:
                        ydl.extract_info(url, download=True)
                    last = None
                    break
                except yt.utils.DownloadError as e:
                    last = e
                    time.sleep(2 * 2 ** attempt)
            f = dest / f"{probe.id}.{lang}.vtt"
            if f.exists():
                found[lang] = ("manual" if lang in probe.manual_subs else "auto", f)
            elif last is not None:
                log.warning("subtitle %s not downloaded: %s", lang, _clean_err(last))
        return found

    def update(self) -> dict[str, str]:
        if runtime.is_frozen():
            raise RuntimeError("The downloader is bundled with this app version; install the newest Oly release to update it")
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


def _classify(e: Exception) -> Exception | None:
    text = str(e).lower()
    if "confirm you" in text and "not a bot" in text or "sign in to confirm" in text or "cookies-from-browser" in text:
        return NeedsCookies("needs_cookies")
    return None


def _clean_err(e: Exception) -> str:
    return str(e).replace("ERROR: ", "").strip()[:400]
