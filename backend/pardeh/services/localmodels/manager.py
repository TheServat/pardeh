"""Installs, lists and removes the local models. The only place that writes inside `models_dir`.

Concurrency and failure design (docs/models.md):
- Single flight: one lock guards the table of running installs, so two clicks or two browser tabs share one download.
- No partial model is ever used: files are fetched and verified in `.partial/<id>/`, a manifest is written last, and
  the whole folder is published with one atomic rename to `<id>/`. A model counts as installed only with a valid manifest.
- Cancel keeps the verified data so installing again resumes; delete removes everything of the model.
- A crash leaves only `.partial` or `.trash` folders, which are cleaned or resumed at the next start.
- One backend process owns a data folder (same assumption as the job queue), so an in-process lock is enough.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import threading
import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import httpx

from ...domain.errors import Cancelled, Conflict, InsufficientSpace, NotFound
from . import catalog
from .catalog import ModelSpec
from .fetch import HF_POLICY, TIMEOUT, FetchError, UrlPolicy, download_file, gunzip_verified, tls_context
from .hardware import Hardware, detect

log = logging.getLogger("pardeh.models")
MANIFEST = "manifest.json"
SPACE_MARGIN = 512 * 1024 * 1024
STALE_PARTIAL_DAYS = 14
SPEED_WINDOW = 4.0  # seconds averaged for the shown speed
RAM_SHARE = 0.6     # a model "fits" when it needs at most this share of installed memory (the OS and the app need the rest)
COMFORT_RAM_MB = 6000  # below this, the lightest multilingual speech model is the recommended one


@dataclass
class _Run:
    cancel: threading.Event = field(default_factory=threading.Event)
    done: int = 0
    total: int = 0
    samples: deque = field(default_factory=lambda: deque(maxlen=64))  # (monotonic time, bytes done)
    thread: threading.Thread | None = None


def advise(spec: ModelSpec, hw: Hardware, specs: tuple[ModelSpec, ...] = catalog.CATALOG) -> tuple[bool, bool]:
    """(fits, recommended) for this machine. Unknown memory counts as fitting."""
    def fits(m: ModelSpec) -> bool:
        return hw.ram_mb == 0 or m.ram_mb <= hw.ram_mb * RAM_SHARE
    ok = fits(spec)
    if not ok:
        return False, False
    if spec.role == "stt" and "*" in spec.languages:
        comfortable = hw.ram_mb == 0 or hw.ram_mb >= COMFORT_RAM_MB
        generic = [m for m in specs if m.role == "stt" and "*" in m.languages and fits(m)]
        best = max(generic, key=lambda m: m.size) if comfortable else min(generic, key=lambda m: m.size)
        return True, spec.id == best.id
    return True, not spec.optional


class ModelManager:
    def __init__(self, models_dir: Path, specs: tuple[ModelSpec, ...] = catalog.CATALOG, policy: UrlPolicy = HF_POLICY,
                 client_factory: Callable[[], httpx.Client] | None = None, hardware: Callable[[], Hardware] = detect,
                 disk_free: Callable[[Path], int] | None = None, sleep: Callable[[float], None] | None = None,
                 attempts: int = 6, clock: Callable[[], float] = time.monotonic,
                 url_for: Callable[[ModelSpec, catalog.FileSpec], str] | None = None) -> None:
        self.root = Path(models_dir)
        self.specs = {m.id: m for m in specs}
        self._spec_list = tuple(specs)
        self.policy, self._hardware, self._sleep, self._attempts, self._clock = policy, hardware, sleep, attempts, clock
        self._url_for = url_for or (lambda spec, f: spec.url(f))  # tests point this at a local server
        self._client_factory = client_factory or (lambda: httpx.Client(timeout=TIMEOUT, trust_env=True, verify=tls_context()))
        self._disk_free = disk_free or (lambda p: shutil.disk_usage(p).free)
        self._lock = threading.Lock()
        self._runs: dict[str, _Run] = {}
        self._failed: dict[str, str] = {}
        self.root.mkdir(parents=True, exist_ok=True)
        self._cleanup()

    # ---- lookup -----------------------------------------------------------
    def spec(self, model_id: str) -> ModelSpec:
        spec = self.specs.get(model_id)
        if spec is None:
            raise NotFound("model")
        return spec

    def path_of(self, model_id: str) -> Path | None:
        """Folder of an installed, intact model; None otherwise (a partial download is never returned)."""
        spec = self.specs.get(catalog.ALIASES.get(model_id, model_id))
        if spec is None:
            return None
        folder = self.root / spec.id
        try:
            manifest = json.loads((folder / MANIFEST).read_text("utf-8"))
            if manifest.get("revision") != spec.revision:
                return None
            if all((folder / f.name).is_file() and (folder / f.name).stat().st_size == f.size for f in spec.files):
                return folder
        except (OSError, ValueError):
            pass
        return None

    def installed_ids(self) -> list[str]:
        return [i for i in self.specs if self.path_of(i)]

    # ---- status -----------------------------------------------------------
    def _speed(self, run: _Run) -> float:
        now = self._clock()
        recent = [(t, b) for t, b in run.samples if now - t <= SPEED_WINDOW]
        if len(recent) < 2 or recent[-1][0] <= recent[0][0]:
            return 0.0
        return max(0.0, (recent[-1][1] - recent[0][1]) / (recent[-1][0] - recent[0][0]))

    def _status(self, spec: ModelSpec) -> dict[str, Any]:
        run = self._runs.get(spec.id)
        out: dict[str, Any] = {"state": "not_installed", "bytes_done": 0, "bytes_total": spec.size, "speed_bps": 0.0, "eta_s": None, "error": None}
        if run is not None:
            speed = self._speed(run)
            left = max(run.total - run.done, 0)
            out.update(state="downloading", bytes_done=run.done, bytes_total=run.total or spec.size, speed_bps=round(speed),
                       eta_s=round(left / speed) if speed > 0 else None, cancelling=run.cancel.is_set())
        elif self.path_of(spec.id):
            out.update(state="installed", bytes_done=spec.size)
        elif spec.id in self._failed:
            out.update(state="failed", error=self._failed[spec.id])
        return out

    def list(self) -> dict[str, Any]:
        hw = self._hardware()
        with self._lock:
            items = []
            for spec in self._spec_list:
                fits, recommended = advise(spec, hw, self._spec_list)
                items.append({"id": spec.id, "role": spec.role, "name": spec.name, "languages": list(spec.languages), "size": spec.size,
                              "ram_mb": spec.ram_mb, "licence": spec.licence, "licence_url": spec.licence_url, "source_url": spec.source_url,
                              "notice": spec.notice, "attribution": spec.attribution, "optional": spec.optional, "fits": fits, "recommended": recommended, **self._status(spec)})
        return {"models": items, "hardware": hw.as_dict(), "disk_free": self._disk_free(self.root)}

    def get(self, model_id: str) -> dict[str, Any]:
        spec = self.spec(model_id)
        with self._lock:
            return {"id": spec.id, **self._status(spec)}

    # ---- actions ----------------------------------------------------------
    def install(self, model_id: str) -> dict[str, Any]:
        """Start the download (idempotent: an installed or running model just reports its state)."""
        spec = self.spec(model_id)
        with self._lock:
            if spec.id in self._runs or self.path_of(spec.id):
                return {"id": spec.id, **self._status(spec)}
            unpacked = sum(f.size for f in spec.files if f.archive)  # a gzipped file needs room for both copies while it unpacks
            need = spec.size + unpacked - self._partial_bytes(spec) + SPACE_MARGIN
            if self._disk_free(self.root) < need:
                raise InsufficientSpace(f"model_space:{need}")
            run = _Run(total=spec.size)
            self._runs[spec.id] = run
            self._failed.pop(spec.id, None)
            run.thread = threading.Thread(target=self._install, args=(spec, run), name=f"model-{spec.id}", daemon=True)
            run.thread.start()
            return {"id": spec.id, **self._status(spec)}

    def cancel(self, model_id: str) -> dict[str, Any]:
        spec = self.spec(model_id)
        with self._lock:
            run = self._runs.get(spec.id)
            if run is not None:
                run.cancel.set()
            return {"id": spec.id, **self._status(spec)}

    def delete(self, model_id: str) -> None:
        spec = self.spec(model_id)
        with self._lock:
            if spec.id in self._runs:
                raise Conflict("model_busy")
            for folder in (self.root / spec.id, self._partial(spec)):
                self._discard(folder)
            self._failed.pop(spec.id, None)

    def close(self) -> None:
        """Shutdown: stop running downloads (their verified data stays for the next start)."""
        with self._lock:
            runs = list(self._runs.values())
        for r in runs:
            r.cancel.set()
        for r in runs:
            if r.thread is not None:
                r.thread.join(timeout=5)

    def wait(self, model_id: str, timeout: float = 30.0) -> None:
        """Test helper: block until the install of this model has finished."""
        run = self._runs.get(model_id)
        if run is not None and run.thread is not None:
            run.thread.join(timeout)

    # ---- worker -----------------------------------------------------------
    def _partial(self, spec: ModelSpec) -> Path:
        return self.root / ".partial" / spec.id

    def _partial_bytes(self, spec: ModelSpec) -> int:
        d = self._partial(spec)
        if not d.is_dir():
            return 0
        return sum(p.stat().st_size for p in d.iterdir() if p.is_file() and p.name != "revision")

    def _install(self, spec: ModelSpec, run: _Run) -> None:
        error: str | None = None
        try:
            self._download_all(spec, run)
        except Cancelled:
            log.info("install of %s cancelled", spec.id)
        except FetchError as e:
            error = e.code
            log.warning("install of %s failed: %s", spec.id, e)
        except OSError as e:
            error = "model_disk"
            log.warning("install of %s failed: %s", spec.id, type(e).__name__)
        except Exception as e:  # a bug must never leave the model stuck in "downloading"
            error = "model_download_failed"
            log.exception("install of %s crashed: %s", spec.id, type(e).__name__)
        finally:
            with self._lock:
                self._runs.pop(spec.id, None)
                if error:
                    self._failed[spec.id] = error

    def _download_all(self, spec: ModelSpec, run: _Run) -> None:
        part = self._partial(spec)
        marker = part / "revision"
        if part.is_dir() and (not marker.is_file() or marker.read_text("utf-8") != spec.revision):
            self._discard(part)  # leftovers of another revision are useless
        part.mkdir(parents=True, exist_ok=True)
        marker.write_text(spec.revision, "utf-8")
        finished = 0
        with self._client_factory() as client:
            for f in spec.files:
                target = part / f.name
                if target.is_file() and target.stat().st_size == f.size:
                    finished += f.transfer_size  # verified in an earlier run (files are only renamed after the check)
                    self._progress(run, finished)
                    continue
                self._fetch_one(client, spec, f, part, run, finished)
                finished += f.transfer_size
                self._progress(run, finished)
        if run.cancel.is_set():
            raise Cancelled()
        (part / MANIFEST).write_text(json.dumps({"id": spec.id, "revision": spec.revision, "files": {f.name: f.size for f in spec.files}}), "utf-8")
        (marker).unlink(missing_ok=True)
        self._publish(part, self.root / spec.id)

    def _fetch_one(self, client: httpx.Client, spec: ModelSpec, f: catalog.FileSpec, part: Path, run: _Run, base: int) -> None:
        """Download one file into the partial folder; a gzipped upstream file is verified, then unpacked and verified again."""
        target = part / f.name
        wire = part / (f.name + ".gz") if f.archive else target
        size, digest = (f.archive_size, f.archive_sha256) if f.archive else (f.size, f.sha256)
        if not (f.archive and wire.is_file() and wire.stat().st_size == size):  # a finished archive of a crashed run is reused
            download_file(client, self.policy, self._url_for(spec, f), part / (wire.name + ".part"), size, digest, run.cancel,
                          lambda n: self._progress(run, base + n), self._attempts, self._sleep)
            os.replace(part / (wire.name + ".part"), wire)
        if f.archive:
            gunzip_verified(wire, target, f.size, f.sha256, run.cancel)
            wire.unlink(missing_ok=True)

    def _progress(self, run: _Run, done: int) -> None:
        run.done = done
        run.samples.append((self._clock(), done))

    def _publish(self, src: Path, dst: Path) -> None:
        """Atomic switch: the model folder appears complete or not at all (an older copy is moved aside first)."""
        if dst.exists():
            self._discard(dst)
        os.replace(src, dst)

    def _discard(self, folder: Path) -> None:
        if not folder.exists():
            return
        trash = self.root / f".trash-{uuid.uuid4().hex}"
        try:
            os.replace(folder, trash)  # instant and atomic: readers never see a half-deleted model
        except OSError:
            trash = folder
        shutil.rmtree(trash, ignore_errors=True)

    def _cleanup(self) -> None:
        """At start: remove trash left by a crash and partial folders that are stale or of an unknown or installed model."""
        for p in self.root.glob(".trash-*"):
            shutil.rmtree(p, ignore_errors=True)
        base = self.root / ".partial"
        if not base.is_dir():
            return
        for p in base.iterdir():
            spec = self.specs.get(p.name)
            old = time.time() - p.stat().st_mtime > STALE_PARTIAL_DAYS * 86400
            if spec is None or old or self.path_of(spec.id):
                shutil.rmtree(p, ignore_errors=True)
