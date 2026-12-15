"""yt-dlp wrapper (Python API, never a shell). All network calls have timeouts."""
from __future__ import annotations

import functools
import importlib
import os
import re
import shutil
import subprocess
import sys
import logging
import threading
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .. import runtime
from ..domain.errors import Cancelled, Invalid, NeedsCookies
from ..domain.urls import SAFE_ID, validate_import_url, validate_yt_id
from .ytdlp_override import Active, Override, bundled_version, forget_modules

ProgressCb = Callable[[float, str], None]
SOCKET_TIMEOUT = 30
ALLOWED_EXTRACTORS = ["(?i)youtube.*"]  # regexes on extractor names: youtube, youtube:tab, youtube:playlist ...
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

    # Which yt-dlp is in use (see YtDlpDownloader); the defaults describe a downloader that cannot be updated in place.
    def bundled_version(self) -> str:
        return self.version()

    def source(self) -> str:
        return "bundled"  # bundled | updated | dev

    def reload_when_idle(self) -> bool:
        return True  # True when the newest installed release is in use now, False when it waits for running work to end
    def set_cookies(self, browser: str, file: str) -> None: ...


def _guarded(fn):
    """Run a downloader method as one in-flight yt-dlp call (see YtDlpDownloader._running)."""
    @functools.wraps(fn)
    def wrapper(self, *args, **kwargs):
        with self._running():
            return fn(self, *args, **kwargs)
    return wrapper


def _fmt(max_height: int) -> str:
    return f"bv*[height<={max_height}]+ba/b[height<={max_height}]/b"


class YtDlpDownloader(Downloader):
    def __init__(self, ytdlp_dir: Path | None = None, use_override: bool | None = None) -> None:
        """`ytdlp_dir`: where updated releases live (<data>/ytdlp). The override is used by the frozen app only (a source
        install updates through pip); `use_override` lets tests force it either way."""
        ensure_tools_on_path()
        self._cookies: dict[str, Any] = {}
        self.override = Override(ytdlp_dir if (runtime.is_frozen() if use_override is None else use_override) else None)
        # Module swaps happen only while no yt-dlp call is running: `_busy` counts the calls in flight, `_stale` says a newer release waits.
        self._gate = threading.Condition()
        self._busy = 0
        self._stale = True  # nothing loaded yet: the first use activates the override (or finds none)
        self._active: Active | None = None

    def set_cookies(self, browser: str, file: str) -> None:
        self._cookies = {}
        if file and Path(file).is_file():
            self._cookies["cookiefile"] = file
        elif browser:
            self._cookies["cookiesfrombrowser"] = (browser,)

    @staticmethod
    def _yt():
        return importlib.import_module("yt_dlp")

    def _enter(self) -> None:
        """Called at the start of every yt-dlp use. A swap to a newer release happens here, and only when nothing else is running."""
        with self._gate:
            if self._stale and self._busy == 0:
                self._stale = False
                if self.override.root:
                    self._active = self.override.activate()
                else:  # source install: a pip upgrade replaced the files, so drop the loaded modules once and import again
                    if self._active is not None:
                        forget_modules()
                    self._active = Active("dev" if not runtime.is_frozen() else "bundled", "")

    @contextmanager
    def _running(self):
        """Marks one yt-dlp call as in flight so a pending release is not swapped in underneath it."""
        with self._gate:  # swap check and registration are one step: no swap can slip in between them
            self._enter()
            self._busy += 1
        try:
            yield
        finally:
            with self._gate:
                self._busy -= 1

    def bundled_version(self) -> str:
        return bundled_version("yt-dlp") or self.version()

    def source(self) -> str:
        if not self.override.root:
            return "dev" if not runtime.is_frozen() else "bundled"
        self._enter()
        return self._active.source if self._active else "bundled"

    def reload_when_idle(self) -> bool:
        """A newer release was installed: switch to it now when idle, otherwise at the start of the next call after the running ones end."""
        with self._gate:
            self._stale = True
            if self._busy == 0:
                self._enter()
                return True
            return False

    def pending(self) -> bool:
        return self._stale and self._busy > 0

    def _base(self) -> dict[str, Any]:
        # allowed_extractors: only the YouTube extractors; the generic extractor (any URL, local files) stays disabled.
        return {"allowed_extractors": ALLOWED_EXTRACTORS, "enable_file_urls": False, "quiet": True, "no_warnings": True, "noprogress": True, "socket_timeout": SOCKET_TIMEOUT,
                "retries": 3, "fragment_retries": 3, "extractor_retries": 2, "noplaylist": True,
                "js_runtimes": {"deno": {}} if shutil.which("deno") else {}, **self._cookies}

    def version(self) -> str:
        self._enter()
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

    @_guarded
    def _probe(self, url: str, max_height: int) -> Probe:
        yt = self._yt()
        validate_import_url(url)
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
                             float(e.get("duration") or 0)) for e in info["entries"] if e and e.get("id") and SAFE_ID.fullmatch(str(e["id"]))]
            return Probe("playlist", info.get("id") or "", info.get("title") or "Playlist", url, entries=entries)
        sizes = [f.get("filesize") or f.get("filesize_approx") or 0 for f in info.get("requested_formats") or [info]]
        dur = float(info.get("duration") or 0)
        return Probe("video", validate_yt_id(info["id"]), info.get("title") or info["id"], info.get("webpage_url") or url, dur,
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

    @_guarded
    def _feed(self, url: str, limit: int) -> Feed:
        yt = self._yt()
        validate_import_url(url)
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

    @_guarded
    def download(self, url: str, dest: Path, max_height: int, progress: ProgressCb, cancel: threading.Event) -> DownloadResult:
        yt = self._yt()
        validate_import_url(url)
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
        vid = validate_yt_id(info["id"])  # becomes part of a file name
        file = next((p for p in sorted(dest.glob(f"{vid}.*")) if p.suffix in (".mp4", ".mkv", ".webm")), None)
        if file is None:
            raise RuntimeError("Download finished but no video file was produced")
        thumb = dest / f"{vid}.jpg"
        return DownloadResult(file, thumb if thumb.exists() else None, info.get("title") or vid, float(info.get("duration") or 0))

    @_guarded
    def fetch_subtitles(self, url: str, dest: Path, langs: list[str], probe: Probe) -> dict[str, tuple[str, Path]]:
        yt = self._yt()
        validate_import_url(url)
        validate_yt_id(probe.id)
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
        """Source/dev installs only: pip upgrade of the packages. The frozen app updates through services/ytdlp_update.py."""
        if runtime.is_frozen():
            raise RuntimeError("ytd_use_updater")
        before = self.version()
        pkgs = ["yt-dlp[default]", "bgutil-ytdlp-pot-provider"]
        uv = shutil.which("uv")
        cmd = [uv, "pip", "install", "--python", sys.executable, "-U", *pkgs] if uv else [sys.executable, "-m", "pip", "install", "-U", *pkgs]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300, check=False)  # fixed argv, no shell
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr.strip()[-500:] or "update failed")
        importlib.invalidate_caches()
        after = bundled_version("yt-dlp") or before
        self.reload_when_idle()  # the new files are imported at the next safe point, never under a running download
        return {"before": before, "after": after}


def _classify(e: Exception) -> Exception | None:
    text = str(e).lower()
    if "confirm you" in text and "not a bot" in text or "sign in to confirm" in text or "cookies-from-browser" in text:
        return NeedsCookies("needs_cookies")
    return None


def _clean_err(e: Exception) -> str:
    return str(e).replace("ERROR: ", "").strip()[:400]
