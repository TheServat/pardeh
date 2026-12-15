"""Resumable, verified download of one file (HTTPS to allowlisted hosts only).

Design notes (see docs/models.md):
- The URL comes from the catalogue, never from a client. Every hop of a redirect chain is checked again against the
  host allowlist and must be HTTPS, so a redirect cannot lead to an internal address (no SSRF).
- Data goes to `<name>.part`. A restart or retry continues with `Range: bytes=<have>-`; a server that ignores Range
  (HTTP 200) makes us start over instead of appending to the wrong offset.
- The finished file must match the pinned size and SHA256, otherwise it is deleted. Nothing is moved into place here.
- Every request has connect/read timeouts; transient failures (network errors, 429, 5xx) are retried a bounded number of
  times with exponential backoff and jitter; the cancel event is checked between chunks and during backoff.
"""
from __future__ import annotations

import gzip
import hashlib
import logging
import os
import random
import ssl
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from urllib.parse import urljoin, urlsplit

import httpx

from ...domain.errors import Cancelled

log = logging.getLogger("pardeh.models.fetch")
CHUNK = 1 << 20
MAX_REDIRECTS = 5
TIMEOUT = httpx.Timeout(connect=15.0, read=30.0, write=30.0, pool=15.0)


class FetchError(RuntimeError):
    """Download failed for a reason the user can act on; `code` is a stable key the UI translates."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code


class ChecksumError(FetchError):
    def __init__(self, name: str) -> None:
        super().__init__("model_checksum", name)


@dataclass(frozen=True)
class UrlPolicy:
    """Which URLs may be fetched. Production uses HF_POLICY; tests inject a policy for their local server."""
    host_suffixes: tuple[str, ...]
    https_only: bool = True

    def check(self, url: str) -> None:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
        if self.https_only and parts.scheme != "https":
            raise FetchError("model_url_blocked", "scheme")
        if parts.scheme not in ("https", "http") or parts.username or parts.password:
            raise FetchError("model_url_blocked", "url")
        if not any(host == s or host.endswith("." + s) for s in self.host_suffixes):
            raise FetchError("model_url_blocked", host)


# Hugging Face serves large files from its own CDN hosts (*.hf.co); both belong to the same operator. raw.githubusercontent.com
# serves the pinned-commit files of the tinyasr repository. A URL still comes only from the catalogue, never from a client.
HF_POLICY = UrlPolicy(("huggingface.co", "hf.co", "raw.githubusercontent.com"))
ProgressFn = Callable[[int], None]


def tls_context() -> ssl.SSLContext:
    """Trust the operating system's certificate store (company TLS inspection, antivirus HTTPS scanning) plus certifi's bundle.
    httpx alone trusts only certifi, which makes downloads fail behind such proxies although the browser works."""
    ctx = ssl.create_default_context()  # Windows: the system store; Linux/macOS: the OpenSSL default locations
    try:
        import certifi
        ctx.load_verify_locations(certifi.where())
    except (ImportError, OSError):
        pass
    return ctx


def sha256_file(path: Path, cancel: threading.Event | None = None) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        while block := f.read(CHUNK):
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            digest.update(block)
    return digest.hexdigest()


def _open(client: httpx.Client, policy: UrlPolicy, url: str, headers: dict[str, str]):
    """Open a streaming GET, following redirects by hand so each hop is validated. Returns the open response."""
    for _ in range(MAX_REDIRECTS + 1):
        policy.check(url)
        resp = client.send(client.build_request("GET", url, headers=headers), stream=True, follow_redirects=False)
        if resp.status_code in (301, 302, 303, 307, 308):
            location = resp.headers.get("location", "")
            resp.close()
            if not location:
                raise FetchError("model_download_failed", "redirect")
            url = urljoin(url, location)
            continue
        return resp
    raise FetchError("model_download_failed", "too many redirects")


def _attempt(client: httpx.Client, policy: UrlPolicy, url: str, part: Path, size: int, cancel: threading.Event,
             progress: ProgressFn) -> None:
    have = part.stat().st_size if part.exists() else 0
    if have > size:
        part.unlink()
        have = 0
    if have == size:
        return
    headers = {"Range": f"bytes={have}-"} if have else {}
    resp = _open(client, policy, url, headers)
    try:
        if resp.status_code == 206:
            start = _range_start(resp.headers.get("content-range", ""))
            if start != have:
                raise httpx.TransportError("range mismatch")  # retry from what is on disk
        elif resp.status_code == 200:
            have = 0  # the server ignored Range: restart
        elif resp.status_code == 416:
            part.unlink(missing_ok=True)  # our partial data does not fit the file any more
            raise httpx.TransportError("range not satisfiable")
        elif resp.status_code == 429 or resp.status_code >= 500:
            raise httpx.TransportError(f"HTTP {resp.status_code}")
        else:
            raise FetchError("model_download_failed", f"HTTP {resp.status_code}")
        progress(have)
        with part.open("r+b" if have else "wb") as out:
            out.seek(have)
            for chunk in resp.iter_bytes():
                if cancel.is_set():
                    raise Cancelled()
                out.write(chunk)
                have += len(chunk)
                progress(have)
                if have > size:
                    raise FetchError("model_checksum", "too large")
    finally:
        resp.close()


def _range_start(content_range: str) -> int | None:
    try:  # "bytes 100-199/200"
        return int(content_range.split()[1].split("-")[0])
    except (IndexError, ValueError):
        return None


def download_file(client: httpx.Client, policy: UrlPolicy, url: str, part: Path, size: int, sha256: str,
                  cancel: threading.Event, progress: ProgressFn, attempts: int = 6,
                  sleep: Callable[[float], None] | None = None) -> None:
    """Fill `part` with the file and verify it. On success `part` holds exactly the pinned content."""
    wait = sleep or (lambda s: cancel.wait(s))
    part.parent.mkdir(parents=True, exist_ok=True)
    last = ""
    for n in range(attempts):
        if cancel.is_set():
            raise Cancelled()
        try:
            _attempt(client, policy, url, part, size, cancel, progress)
            break
        except (httpx.TransportError, httpx.TimeoutException) as e:
            last = type(e).__name__
            log.warning("download of %s interrupted (%s), attempt %d/%d", part.name, last, n + 1, attempts)
            wait(min(2 ** n, 30) * random.uniform(0.7, 1.3))  # exponential backoff with jitter
    else:
        raise FetchError("model_network", last)
    if part.stat().st_size != size or sha256_file(part, cancel) != sha256:
        part.unlink(missing_ok=True)  # never keep corrupt data: the next try starts clean
        raise ChecksumError(part.name)


def gunzip_verified(src: Path, dst: Path, size: int, sha256: str, cancel: threading.Event) -> None:
    """Unpack a verified .gz into `dst`. The result must have exactly the pinned size and SHA256, and the output is capped at
    `size` bytes while it is written (a corrupt or hostile archive cannot fill the disk). `dst` appears only when complete."""
    tmp = dst.with_name(dst.name + ".unpack")
    digest = hashlib.sha256()
    written = 0
    try:
        with gzip.open(src, "rb") as zin, tmp.open("wb") as out:
            while block := zin.read(CHUNK):
                if cancel.is_set():
                    raise Cancelled()
                written += len(block)
                if written > size:
                    raise ChecksumError(dst.name)
                digest.update(block)
                out.write(block)
        if written != size or digest.hexdigest() != sha256:
            raise ChecksumError(dst.name)
        os.replace(tmp, dst)
    except (OSError, EOFError, gzip.BadGzipFile) as e:
        raise ChecksumError(dst.name) from e
    finally:
        tmp.unlink(missing_ok=True)
