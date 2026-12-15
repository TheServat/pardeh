"""HTTP client of the Pisheyar Hub: fixed servers in order, TLS from the OS trust store, timeouts, bounded retries with backoff and
jitter, gzip bodies, size caps, schema validation by the callers.

Security: the bearer token is attached only to requests this class builds from the configured servers (no URL ever comes
from a caller or from a response), redirects are never followed, and neither the token nor request bodies are logged.
"""
from __future__ import annotations

import gzip
import json
import logging
import random
import threading
from dataclasses import dataclass
from typing import Any, Callable, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from ... import brand
from ..localmodels.fetch import tls_context
from .errors import HubAuthError, HubBadResponse, HubRejected, HubUnavailable
from .schemas import Problem

log = logging.getLogger("pardeh.hub")
T = TypeVar("T", bound=BaseModel)

TIMEOUT = httpx.Timeout(connect=8.0, read=30.0, write=30.0, pool=8.0)
MAX_BODY = 8 * 1024 * 1024  # largest response accepted (a pull page of 500 records, a 3 MB subtitle track)
RETRY_STATUS = {429, 500, 502, 503, 504}
BACKOFF = (1.0, 3.0, 8.0)  # seconds before retry 1, 2, 3 (each +-40% jitter); the scheduler backs off further between runs
MAX_RETRY_AFTER = 30.0


@dataclass(frozen=True)
class Response:
    status: int
    headers: httpx.Headers
    body: bytes

    def json(self) -> Any:
        try:
            return json.loads(self.body)
        except ValueError as e:
            raise HubBadResponse("not JSON") from e

    def text(self) -> str:
        return self.body.decode("utf-8", errors="replace")


class HubClient:
    def __init__(self, servers: Callable[[], list[str]], token: Callable[[], str | None], on_unauthorized: Callable[[], None] = lambda: None,
                 transport: httpx.BaseTransport | None = None, sleep: Callable[[float, threading.Event | None], bool] | None = None) -> None:
        self._servers, self._token, self._on_unauthorized = servers, token, on_unauthorized
        self._http = httpx.Client(timeout=TIMEOUT, follow_redirects=False, transport=transport,
                                  verify=tls_context() if transport is None else True,
                                  headers={"User-Agent": f"{brand.NAME}-desktop", "Accept": "application/json"})
        self._sleep = sleep or (lambda s, ev: (ev or threading.Event()).wait(s))  # returns True when cancelled

    def close(self) -> None:
        self._http.close()

    # ---- core ----------------------------------------------------------
    def request(self, method: str, path: str, *, body: Any = None, gzip_body: bool = False, headers: dict[str, str] | None = None,
                auth: bool = True, cancel: threading.Event | None = None, max_bytes: int = MAX_BODY, query: dict[str, Any] | None = None,
                retries: int = len(BACKOFF), token: str | None = None) -> Response:
        """One logical request: servers are tried in order for each attempt; transport errors, 429 and 5xx are retried after a
        backoff with jitter (the cancel event interrupts the wait). Returns only 2xx answers; everything else raises."""
        hdrs = dict(headers or {})
        content: bytes | None = None
        if body is not None:
            content = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            hdrs["Content-Type"] = "application/json"
            if gzip_body:
                content, hdrs["Content-Encoding"] = gzip.compress(content, 6), "gzip"
        explicit = token is not None  # a token that is not stored yet (sign-in verifies it before keeping it); its 401 clears nothing
        if auth:
            token = token or self._token()
            if not token:
                raise HubAuthError("no token")
            hdrs["Authorization"] = f"Bearer {token}"
        last: Exception | None = None
        for attempt in range(retries + 1):
            if cancel is not None and cancel.is_set():
                raise HubUnavailable("cancelled")
            wait = 0.0
            for base in self._servers():
                try:
                    res = self._once(method, base + path, hdrs, content, query, max_bytes)
                except httpx.TransportError as e:  # connect, TLS, timeout: try the next server
                    last = e
                    continue
                if res.status in RETRY_STATUS:
                    last = HubUnavailable(f"HTTP {res.status}")
                    wait = max(wait, self._retry_after(res))
                    continue
                return self._check(res, auth and not explicit)
            if attempt < retries:
                delay = max(wait, BACKOFF[min(attempt, len(BACKOFF) - 1)] * random.uniform(0.6, 1.4))
                if self._sleep(delay, cancel):
                    raise HubUnavailable("cancelled")
        raise HubUnavailable(type(last).__name__ if last else "no server")

    def _once(self, method: str, url: str, headers: dict[str, str], content: bytes | None, query: dict[str, Any] | None,
              max_bytes: int) -> Response:
        with self._http.stream(method, url, headers=headers, content=content, params=query) as r:
            declared = int(r.headers.get("content-length") or 0)
            if declared > max_bytes:
                raise HubBadResponse("response too large")
            buf = bytearray()
            for chunk in r.iter_bytes():
                buf += chunk
                if len(buf) > max_bytes:  # also covers a body that inflates beyond the cap
                    raise HubBadResponse("response too large")
            return Response(r.status_code, r.headers, bytes(buf))

    @staticmethod
    def _retry_after(res: Response) -> float:
        try:
            return min(float(res.headers.get("retry-after", "0")), MAX_RETRY_AFTER)
        except ValueError:
            return 0.0

    def _check(self, res: Response, auth: bool) -> Response:
        if 200 <= res.status < 300:
            return res
        problem = Problem()
        try:
            problem = Problem.model_validate(json.loads(res.body))
        except (ValueError, ValidationError):
            pass
        if res.status == 401 and auth:
            self._on_unauthorized()
            raise HubAuthError("token rejected")
        if 300 <= res.status < 400:
            raise HubBadResponse("unexpected redirect")  # never followed: that is how a token could leak to another host
        raise HubRejected(res.status, problem.error or "", (problem.detail or problem.title)[:200])

    # ---- typed helpers ---------------------------------------------------
    def get_model(self, model: type[T], path: str, **kw: Any) -> T:
        return self.parse(model, self.request("GET", path, **kw))

    @staticmethod
    def parse(model: type[T], res: Response) -> T:
        try:
            return model.model_validate(res.json())
        except ValidationError as e:
            raise HubBadResponse("schema mismatch: " + "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['type']}" for x in e.errors()[:3])) from e
