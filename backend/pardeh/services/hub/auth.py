"""Account: sign in with the Hub's device flow (the browser does the login, so Google sign-in works too), token storage, sign out.

The app never sees a password. `POST /device/code` gives a short code the user approves on the Hub's website; this class
polls `POST /device/token` (no faster than the Hub's interval, single flight, cancellable) until the token arrives. The token
goes into the private secrets file (never returned by any API, never logged) and is dropped on sign-out or when the Hub
answers 401 (the Hub slides a token's 90-day window forward on every use, so only an unused or revoked token fails).
"""
from __future__ import annotations

import json
import logging
import socket
import sys
import threading
import time
from dataclasses import dataclass, field
from typing import Callable
from urllib.parse import quote, urlsplit

from ...domain.errors import Conflict
from ..settings import SettingsStore
from .client import HubClient
from .errors import HubError, HubRejected, HubUnavailable
from .schemas import DeviceCode, DeviceToken, Me
from .servers import LOOPBACK, hosts_of
from .store import HubStore

log = logging.getLogger("pardeh.hub.auth")
TOKEN_KEY = "hub_token"


@dataclass
class _Flow:
    device_code: str
    user_code: str
    uri: str
    expires_at: float
    interval: float
    phase: str = "pending"  # pending | denied | expired | error
    cancel: threading.Event = field(default_factory=threading.Event)


def _platform() -> str:
    return {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")


class HubAuth:
    def __init__(self, store: HubStore, settings: SettingsStore, servers: Callable[[], list[str]], clock: Callable[[], float] = time.time) -> None:
        self.store, self.settings, self._servers, self._clock = store, settings, servers, clock
        self.client: HubClient | None = None  # set by HubService (the client needs this object's token())
        self.on_signed_in: Callable[[Me], None] = lambda me: None
        self.bind_account: Callable[[int], None] = lambda account_id: None  # set by HubService: runs BEFORE the token is stored
        self._flow: _Flow | None = None
        self._lock = threading.Lock()

    # ---- token -----------------------------------------------------------
    def token(self) -> str | None:
        return self.settings.secret(TOKEN_KEY) or None

    def signed_in(self) -> bool:
        return self.token() is not None

    def account(self) -> dict | None:
        raw = self.store.get("account")
        return json.loads(raw) if raw and self.signed_in() else None

    def auth_error(self) -> str | None:
        return self.store.get("auth_error") or None

    def on_unauthorized(self) -> None:
        """The Hub rejected our token: forget it and tell the user to sign in again (no retry can fix a bad token)."""
        if self.token():
            self.settings.set_secret(TOKEN_KEY, "")
            self.store.put("auth_error", "expired")

    # ---- sign-in flow ------------------------------------------------------
    def start(self) -> dict:
        """Begin a sign-in (idempotent: a flow that is already waiting is returned as it is)."""
        assert self.client is not None
        with self._lock:
            if self.signed_in():  # a second account must not be mixed into this one: sign out first
                raise Conflict("hub_already_signed_in")
            if self._flow and self._flow.phase == "pending" and self._clock() < self._flow.expires_at:
                return self.view()
            name = (socket.gethostname() or "Pisheyar desktop")[:60]
            res = self.client.request("POST", "/api/v1/device/code", body={"name": name, "platform": _platform()}, auth=False, retries=1)
            code = HubClient.parse(DeviceCode, res)
            flow = _Flow(code.device_code, code.user_code, self._page(code.verification_uri, code.user_code), self._clock() + code.expires_in, float(code.interval))
            self._flow = flow
            threading.Thread(target=self._poll, args=(flow,), name="hub-signin", daemon=True).start()
            return self.view()

    def _page(self, uri: str, user_code: str) -> str:
        """The page the user opens. It must be on one of our servers over https (plain http only for a loopback development
        server): the Hub's answer is not trusted to point somewhere else, and a sign-in page is never opened unencrypted."""
        servers = self._servers()
        parts = urlsplit(uri)
        base = servers[0]
        host = (parts.hostname or "").lower()
        scheme_ok = parts.scheme == "https" or (parts.scheme == "http" and host in LOOPBACK)
        if host in hosts_of(servers) and scheme_ok and not parts.query and not parts.username:
            base = f"{parts.scheme}://{parts.netloc}"
        return f"{base}/device?code={quote(user_code)}"

    def cancel(self) -> None:
        with self._lock:
            if self._flow:
                self._flow.cancel.set()
                self._flow = None

    def view(self) -> dict:
        f = self._flow
        if f is None:
            return {"phase": "idle", "user_code": None, "verification_uri": None, "expires_at": None}
        return {"phase": f.phase, "user_code": f.user_code if f.phase == "pending" else None,
                "verification_uri": f.uri if f.phase == "pending" else None, "expires_at": f.expires_at}

    def page_url(self) -> str | None:
        f = self._flow
        return f.uri if f and f.phase == "pending" else None

    def _poll(self, flow: _Flow) -> None:
        assert self.client is not None
        while self._clock() < flow.expires_at:
            if flow.cancel.wait(flow.interval):
                return
            try:
                res = self.client.request("POST", "/api/v1/device/token", body={"device_code": flow.device_code}, auth=False, retries=0)
            except HubRejected as e:  # 400: access_denied or expired_token
                flow.phase = "denied" if e.error == "access_denied" else "expired" if e.error == "expired_token" else "error"
                return
            except HubUnavailable:
                flow.interval = min(flow.interval + 1, 15)  # offline for a moment or "slow_down": keep trying until the code expires
                continue
            except HubError:
                flow.phase = "error"
                return
            if flow.cancel.is_set():
                return  # cancelled or signed out while the request was in flight: the token is discarded unused
            if res.status != 200:
                continue  # 202: the user has not decided yet
            try:
                token = HubClient.parse(DeviceToken, res).access_token
            except HubError:
                flow.phase = "error"
                return
            if self._complete(flow, token):
                return
        flow.phase = "expired"

    def _complete(self, flow: _Flow, token: str) -> bool:
        """Verify the new token, bind the local sync state to its account, and only then store it. The order matters: once the
        token is stored a sync may run at any moment, and it must never push the previous account's data with this token."""
        assert self.client is not None
        try:
            me = self.client.get_model(Me, "/api/v1/me", token=token)
        except HubError:
            flow.phase = "error"
            return True
        with self._lock:
            if flow.cancel.is_set() or self._flow is not flow:
                return True  # cancelled meanwhile: nothing was stored
            self.bind_account(me.id)  # resets the outbox and cursors when the account differs from the last one
            self.settings.set_secret(TOKEN_KEY, token)
            self.store.put("account", json.dumps(me.model_dump()))
            self.store.delete_state("auth_error")
            self._flow = None
        self.on_signed_in(me)
        return True

    # ---- sign out ------------------------------------------------------------
    def sign_out(self) -> None:
        """Revoke the token on the Hub (best effort: offline sign-out still works locally) and forget it. Local data stays."""
        assert self.client is not None
        self.cancel()
        if self.signed_in():
            try:
                self.client.request("POST", "/api/v1/me/logout", retries=0)
            except HubError:
                pass
        self.settings.set_secret(TOKEN_KEY, "")
        self.store.delete_state("account", "auth_error")
