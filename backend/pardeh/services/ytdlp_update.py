"""Updating yt-dlp without a new Pisheyar release.

YouTube breaks yt-dlp often, so the installed app must be able to take a newer yt-dlp by itself:

* frozen app ("wheel" mode): fetch the newest pure-Python wheel from PyPI over HTTPS, check the sha256 PyPI publishes for it,
  unpack it into `<data>/ytdlp/versions/<name>/`, prove it works in a separate process (`--selftest-ytdlp`, the engine's own
  interpreter), and only then switch the pointer file with an atomic replace. The previous release is kept for rollback;
  older ones are deleted. The engine imports the override ahead of the bundled copy (adapters/ytdlp_override.py) and falls
  back to the bundled copy when it cannot.
* source install ("pip" mode): the downloader's own pip upgrade, as before.

Protections: one update at a time (a second click gets the running job), every network call has a timeout and a bounded retry
with backoff and jitter, downloads are size-capped and verified while streaming, archives are unpacked defensively (no path
escapes, no links, size and count caps), and a crash at any step leaves the pointer on the old release.
The sha256 comes from the same HTTPS PyPI answer as the file link: it guards against a corrupt or swapped download, not
against a compromised PyPI account (the same trust `pip install` places in PyPI).
"""
from __future__ import annotations

import hashlib
import logging
import os
import random
import re
import secrets
import shutil
import stat
import subprocess
import sys
import threading
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import httpx

from .. import runtime
from ..adapters.ytdlp import Downloader
from ..adapters.ytdlp_override import POINTER, VERSIONS, Pointer, bundled_version, parse_version, read_pointer, version_dir, write_pointer
from .localmodels.fetch import tls_context

log = logging.getLogger("pardeh.ytdlp.update")

PYPI_JSON = "https://pypi.org/pypi/{name}/json"
PYPI_RELEASE_JSON = "https://pypi.org/pypi/{name}/{version}/json"
FILE_HOSTS = ("files.pythonhosted.org",)
MAX_WHEEL_BYTES = 30 * 1024 * 1024
MAX_UNPACKED_BYTES = 120 * 1024 * 1024
MAX_FILES = 8000
HTTP_TIMEOUT = httpx.Timeout(connect=10.0, read=30.0, write=30.0, pool=10.0)
ATTEMPTS = 3
SELFTEST_TIMEOUT = 120
CHECK_TTL = 5.0  # clicks inside this window share one answer


class UpdateError(Exception):
    """Carries a stable code the UI turns into text (ytd_*); `detail` is technical and shown only under "Details"."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code)
        self.code, self.detail = code, detail


@dataclass
class Job:
    id: int
    state: str = "running"  # running | done | failed
    phase: str = "checking"  # checking | downloading | verifying | validating | installing
    outcome: str = ""  # updated | current (only when done)
    error: str = ""
    detail: str = ""
    frm: str = ""
    to: str = ""
    applied: bool = False  # the new release is already in use (false: it starts when running downloads end, or at the next start)

    def public(self) -> dict[str, Any]:
        return {"id": self.id, "state": self.state, "phase": self.phase, "outcome": self.outcome, "error": self.error, "detail": self.detail,
                "from": self.frm, "to": self.to, "applied": self.applied}


SelfTest = Callable[[Path, str], tuple[bool, str]]


def run_selftest(release: Path, version: str) -> tuple[bool, str]:
    """Import the release in a separate process using the engine's own interpreter; (ok, message)."""
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    if runtime.is_frozen():
        argv = [sys.executable, "--selftest-ytdlp", str(release), version]
    else:
        argv = [sys.executable, "-m", "pardeh.ytdlp_selftest", str(release), version]
        env["PYTHONPATH"] = os.pathsep.join([str(Path(__file__).resolve().parents[2]), env.get("PYTHONPATH", "")]).rstrip(os.pathsep)
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=SELFTEST_TIMEOUT, check=False,
                              env=env, creationflags=flags)  # fixed argv, no shell
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, f"{type(e).__name__}: {e}"[:300]
    lines = [l for l in proc.stdout.strip().splitlines() if l.strip().startswith("{")]
    last = lines[-1] if lines else ""
    return proc.returncode == 0 and '"ok": true' in last, (last or proc.stderr.strip()[-300:] or f"exit code {proc.returncode}")


def _python_ok(spec: str) -> bool:
    """Only the simple bounds PyPI uses for `requires_python`; anything unrecognised is accepted (the self-test is the real check)."""
    here = sys.version_info[:2]
    for clause in (c.strip() for c in spec.split(",") if c.strip()):
        m = re.fullmatch(r"(>=|>|<=|<)\s*(\d+)\.(\d+)(?:\.\d+)?", clause)
        if not m:
            continue
        bound = (int(m.group(2)), int(m.group(3)))
        if not {">=": here >= bound, ">": here > bound, "<=": here <= bound, "<": here < bound}[m.group(1)]:
            return False
    return True


class YtdlpUpdater:
    def __init__(self, dl: Downloader, root: Path, wheel_mode: bool, transport: httpx.BaseTransport | None = None,
                 selftest: SelfTest = run_selftest, sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.time) -> None:
        self._dl, self._root, self._wheel = dl, root, wheel_mode
        self._transport, self._selftest, self._sleep, self._clock = transport, selftest, sleep, clock
        self._lock = threading.Lock()  # guards _job and _seq (the single flight)
        self._job: Job | None = None
        self._seq = 0
        self._check_lock = threading.Lock()  # one network check at a time
        self._latest = ""
        self._checked_at: float | None = None
        self._check_error = ""

    # ---- status ---------------------------------------------------------------------------------------------------
    def status(self) -> dict[str, Any]:
        installed = self._dl.version()
        ptr = read_pointer(self._root) if self._wheel else None
        pending = ptr.version if ptr and not ptr.bad and parse_version(ptr.version) > parse_version(installed) else ""
        with self._lock:
            job = self._job.public() if self._job else None
        newest = pending or installed
        return {"mode": "wheel" if self._wheel else "pip", "installed": installed, "bundled": self._dl.bundled_version(), "source": self._dl.source(),
                "pending": pending, "latest": self._latest, "checked_at": self._checked_at, "check_error": self._check_error,
                "update_available": bool(self._latest) and parse_version(self._latest) > parse_version(newest),
                "bad": {"version": ptr.version, "reason": ptr.reason} if ptr and ptr.bad else None, "can_revert": bool(ptr and not ptr.bad),
                "job": job}

    # ---- check ------------------------------------------------------------------------------------------------------
    def check(self) -> dict[str, Any]:
        """Ask PyPI for the newest release. Concurrent callers share one request; the answer is cached for a few seconds."""
        with self._check_lock:
            if self._checked_at is not None and self._clock() - self._checked_at < CHECK_TTL:
                return self.status()
            try:
                with self._client() as client:
                    self._latest = str(self._json(client, PYPI_JSON.format(name="yt-dlp"))["info"]["version"])
                self._check_error = ""
            except UpdateError as e:
                self._check_error = e.code
            except (KeyError, TypeError):
                self._check_error = "ytd_pypi_unreachable"
            self._checked_at = self._clock()
        return self.status()

    # ---- update (single flight) -------------------------------------------------------------------------------------
    def start(self, target: str = "") -> dict[str, Any]:
        """Begin an update in the background; while one runs, a second call returns that same job."""
        frm = self._dl.version()
        with self._lock:
            running = self._job is not None and self._job.state == "running"
            if not running:
                self._seq += 1
                self._job = job = Job(self._seq, frm=frm)
        if not running:
            threading.Thread(target=self._run, args=(job, target), name="ytdlp-update", daemon=True).start()
        return self.status()

    def wait(self, timeout: float = 30.0) -> None:
        """Test helper: block until the current job is no longer running."""
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            with self._lock:
                if not self._job or self._job.state != "running":
                    return
            time.sleep(0.02)

    def _run(self, job: Job, target: str) -> None:
        try:
            if self._wheel:
                self._update_wheel(job, target)
            else:
                self._update_pip(job)
            job.state = "done"  # state is set last: a poller that sees it final sees the whole result
        except UpdateError as e:
            job.error, job.detail, job.state = e.code, e.detail[:400], "failed"
            log.warning("downloader update failed: %s %s", e.code, e.detail)
        except Exception as e:  # noqa: BLE001 - the job must always end in a final state
            job.error, job.detail, job.state = "ytd_failed", f"{type(e).__name__}: {e}"[:400], "failed"
            log.exception("downloader update crashed")

    def _update_pip(self, job: Job) -> None:
        job.phase = "installing"
        try:
            r = self._dl.update()
        except RuntimeError as e:
            raise UpdateError("ytd_failed", str(e)) from e
        job.frm, job.to = r.get("before", job.frm), r.get("after", "")
        job.outcome = "updated" if job.to and job.to != job.frm else "current"
        job.applied = self._dl.reload_when_idle()

    def _update_wheel(self, job: Job, target: str) -> None:
        loaded = self._dl.version()
        ptr = read_pointer(self._root)
        newest = max([loaded, ptr.version if ptr and not ptr.bad else ""], key=parse_version)
        self._gc(ptr)
        with self._client() as client:
            meta = self._json(client, PYPI_RELEASE_JSON.format(name="yt-dlp", version=target) if target else PYPI_JSON.format(name="yt-dlp"))
            version = str(meta["info"]["version"])
            job.to = version
            if not target:  # a pinned version says nothing about what is newest
                self._latest, self._checked_at, self._check_error = version, self._clock(), ""
            if parse_version(version) <= parse_version(newest) and not target:
                job.outcome = "current"
                return
            if not _python_ok(str(meta["info"].get("requires_python") or "")):
                raise UpdateError("ytd_python_incompatible", str(meta["info"].get("requires_python")))
            staging = self._root / f"staging-{secrets.token_hex(4)}"
            try:
                staging.mkdir(parents=True)
                job.phase = "downloading"
                wheel = self._fetch_wheel(client, meta, staging / "yt_dlp.whl")
                packages = {"yt_dlp": wheel}
                ejs = self._required_ejs(wheel)
                if ejs and ejs != bundled_version("yt-dlp-ejs"):  # the pinned challenge solver differs from the bundled one
                    ejs_meta = self._json(client, PYPI_RELEASE_JSON.format(name="yt-dlp-ejs", version=ejs))
                    packages["yt_dlp_ejs"] = self._fetch_wheel(client, ejs_meta, staging / "yt_dlp_ejs.whl")
                job.phase = "installing"
                release = staging / "release"
                for pkg, path in packages.items():
                    _unpack(path, release, pkg)
                self._promote(job, staging, release, version, ptr)
            finally:
                shutil.rmtree(staging, ignore_errors=True)

    def _promote(self, job: Job, staging: Path, release: Path, version: str, old: Pointer | None) -> None:
        name = f"{version}-{secrets.token_hex(3)}"
        final = version_dir(self._root, name)
        final.parent.mkdir(parents=True, exist_ok=True)
        os.replace(release, final)  # same volume: one atomic rename; nothing refers to it yet
        job.phase = "validating"
        ok, msg = self._selftest(final, version)
        if not ok:
            shutil.rmtree(final, ignore_errors=True)  # rollback: the pointer was never touched
            raise UpdateError("ytd_validation_failed", msg)
        prev = old if old and not old.bad else None
        write_pointer(self._root, Pointer(version=version, dir=name, previous_dir=prev.dir if prev else "", previous_version=prev.version if prev else ""))
        job.outcome = "updated"
        self._gc(read_pointer(self._root))
        job.applied = self._dl.reload_when_idle()  # False: the release starts after the running downloads end

    def revert(self) -> dict[str, Any]:
        """Go back to the bundled yt-dlp (the installed releases stay until the next update cleans up)."""
        with self._lock:
            running = self._job is not None and self._job.state == "running"
            if not running:
                try:
                    (self._root / POINTER).unlink(missing_ok=True)
                except OSError as e:
                    log.warning("could not remove the downloader pointer: %s", e)
        if not running:
            self._dl.reload_when_idle()
        return self.status()

    # ---- helpers ----------------------------------------------------------------------------------------------------
    def _gc(self, ptr: Pointer | None) -> None:
        """Delete releases that are neither current, previous nor loaded, and leftovers of interrupted updates."""
        keep = {ptr.dir, ptr.previous_dir} if ptr and not ptr.bad else set()
        active = getattr(getattr(self._dl, "override", None), "active", None)
        if active and active.release:
            keep.add(active.release)
        for d in (self._root / VERSIONS).glob("*") if (self._root / VERSIONS).is_dir() else []:
            if d.name not in keep:
                shutil.rmtree(d, ignore_errors=True)
        for d in self._root.glob("staging-*") if self._root.is_dir() else []:
            shutil.rmtree(d, ignore_errors=True)

    def _client(self) -> httpx.Client:
        # trust_env stays on: HTTP(S)_PROXY from the environment is honoured, like every other download in the app.
        return httpx.Client(timeout=HTTP_TIMEOUT, transport=self._transport, verify=tls_context() if self._transport is None else True,
                            follow_redirects=False, headers={"User-Agent": f"{runtime.APP_NAME}-desktop"})

    def _get(self, client: httpx.Client, url: str, consume: Callable[[httpx.Response], Any]) -> Any:
        """GET with bounded retries (network errors and 5xx) with exponential backoff and jitter."""
        last: UpdateError | None = None
        for attempt in range(ATTEMPTS):
            if attempt:
                self._sleep(min(8.0, 2.0 ** attempt) * (0.5 + random.random()))
            try:
                with client.stream("GET", url) as r:
                    if r.status_code >= 500:
                        last = UpdateError("ytd_pypi_unreachable", f"HTTP {r.status_code}")
                        continue
                    if r.status_code != 200:
                        raise UpdateError("ytd_pypi_unreachable", f"HTTP {r.status_code}")
                    return consume(r)
            except httpx.ConnectError as e:
                last = UpdateError("ytd_offline", str(e)[:200])
            except httpx.TransportError as e:  # timeouts, resets, TLS problems
                last = UpdateError("ytd_pypi_unreachable", f"{type(e).__name__}: {e}"[:200])
        assert last is not None
        raise last

    def _json(self, client: httpx.Client, url: str) -> dict[str, Any]:
        def read(r: httpx.Response) -> dict[str, Any]:
            raw = b""
            for chunk in r.iter_bytes():
                raw += chunk
                if len(raw) > 5 * 1024 * 1024:
                    raise UpdateError("ytd_pypi_unreachable", "answer too large")
            import json
            try:
                data = json.loads(raw)
            except ValueError as e:
                raise UpdateError("ytd_pypi_unreachable", "not JSON") from e
            if not isinstance(data, dict) or not isinstance(data.get("info"), dict):
                raise UpdateError("ytd_pypi_unreachable", "unexpected answer")
            return data
        return self._get(client, url, read)

    def _fetch_wheel(self, client: httpx.Client, meta: dict[str, Any], dest: Path) -> Path:
        files = [u for u in meta.get("urls") or [] if u.get("packagetype") == "bdist_wheel" and str(u.get("filename", "")).endswith("-py3-none-any.whl")
                 and not u.get("yanked")]
        if not files:
            raise UpdateError("ytd_no_wheel", "no py3-none-any wheel")
        f = files[0]
        url, digest = str(f.get("url", "")), str(f.get("digests", {}).get("sha256", "")).lower()
        parsed = httpx.URL(url)
        if parsed.scheme != "https" or parsed.host not in FILE_HOSTS or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise UpdateError("ytd_pypi_unreachable", "unexpected file location")
        if int(f.get("size") or 0) > MAX_WHEEL_BYTES:
            raise UpdateError("ytd_too_large", str(f.get("size")))

        def save(r: httpx.Response) -> str:
            h, total = hashlib.sha256(), 0
            with dest.open("wb") as out:
                for chunk in r.iter_bytes(65536):
                    total += len(chunk)
                    if total > MAX_WHEEL_BYTES:
                        raise UpdateError("ytd_too_large", str(total))
                    h.update(chunk)
                    out.write(chunk)
            return h.hexdigest()
        try:
            got = self._get(client, url, save)
        except OSError as e:
            raise UpdateError("ytd_disk" if getattr(e, "errno", 0) == 28 else "ytd_failed", str(e)[:200]) from e
        if got != digest:
            dest.unlink(missing_ok=True)
            raise UpdateError("ytd_hash_mismatch", f"expected {digest[:12]}, got {got[:12]}")
        return dest

    @staticmethod
    def _required_ejs(wheel: Path) -> str:
        """The `yt-dlp-ejs==X` pin from the wheel's metadata ('' when it has none)."""
        try:
            with zipfile.ZipFile(wheel) as z:
                name = next(n for n in z.namelist() if n.endswith(".dist-info/METADATA") and n.count("/") == 1)
                text = z.read(name).decode("utf-8", "replace")
        except (zipfile.BadZipFile, StopIteration, OSError) as e:
            raise UpdateError("ytd_bad_archive", str(e)[:200]) from e
        m = re.search(r"^Requires-Dist:\s*yt-dlp-ejs\s*==\s*([0-9][0-9A-Za-z.\-+]*)\s*;.*extra\s*==\s*['\"]default['\"]", text, re.M)
        return m.group(1) if m else ""


def _unpack(wheel: Path, dest: Path, package: str) -> None:
    """Extract only `<package>/...` from a wheel: no path escapes, no links, bounded size and file count."""
    total, count = 0, 0
    root = dest.resolve()
    try:
        with zipfile.ZipFile(wheel) as z:
            for info in z.infolist():
                name = info.filename
                if info.is_dir() or not name.startswith(package + "/"):
                    continue
                parts = name.split("/")
                if ".." in parts or name.startswith("/") or "\\" in name or ":" in parts[0] or stat.S_ISLNK(info.external_attr >> 16):
                    raise UpdateError("ytd_bad_archive", f"unsafe member {name[:80]}")
                count += 1
                target = (root / name).resolve()
                if count > MAX_FILES or root not in target.parents:
                    raise UpdateError("ytd_bad_archive", "too many files or a path outside the folder")
                target.parent.mkdir(parents=True, exist_ok=True)
                with z.open(info) as src, target.open("wb") as out:
                    while chunk := src.read(65536):
                        total += len(chunk)  # counted while copying: a header that understates the size cannot slip past
                        if total > MAX_UNPACKED_BYTES:
                            raise UpdateError("ytd_too_large", "unpacked size")
                        out.write(chunk)
    except zipfile.BadZipFile as e:
        raise UpdateError("ytd_bad_archive", str(e)[:200]) from e
    except OSError as e:
        raise UpdateError("ytd_disk" if getattr(e, "errno", 0) == 28 else "ytd_failed", str(e)[:200]) from e
    if not (dest / package / "__init__.py").is_file():
        raise UpdateError("ytd_bad_archive", f"{package} is missing from the wheel")
