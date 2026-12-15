"""Streamable HTTP transport at /mcp: loopback only, bearer token, Host and Origin checks, no CORS.

What this refuses, in order (each with a short JSON body and no SDK involvement):
  MCP turned off in Settings (403) | peer address not loopback (403) | Host not a loopback name on this port (421, DNS rebinding) |
  Origin present and not this server's own loopback origin (403) | browser cross-site fetch metadata (403) |
  missing/unknown/revoked bearer token (401). Browsers cannot reach it: no CORS headers are ever sent and OPTIONS is refused.
Only then the SDK's session manager sees the request, with the authenticated client stored in the ASGI scope; sessions are
bound to the client that opened them (a session id presented with another token answers 404).
"""
from __future__ import annotations

import json
import logging
import time
from urllib.parse import urlsplit

from mcp.server.auth.middleware.bearer_auth import AuthenticatedUser
from mcp.server.auth.provider import AccessToken
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.server.transport_security import TransportSecuritySettings
from starlette.types import Receive, Scope, Send

from ..services.lan import is_loopback
from ..testmode import TEST_HOST, is_test_host, under_pytest

log = logging.getLogger("pardeh.mcp.http")
LOOPBACK_NAMES = frozenset({"localhost", "127.0.0.1", "::1"})
FAIL_LOG_INTERVAL = 10.0


def _hostname(netloc: str) -> tuple[str | None, int | None]:
    try:
        p = urlsplit("//" + netloc)
        return (p.hostname.lower() if p.hostname else None), p.port
    except ValueError:
        return None, None


class McpHttpApp:
    def __init__(self, rt, port: int) -> None:
        self.rt, self.port = rt, port
        hosts = [f"{h}:{port}" for h in ("127.0.0.1", "localhost", "[::1]")]
        self.manager = StreamableHTTPSessionManager(
            app=rt.server, stateless=False, json_response=False,
            security_settings=TransportSecuritySettings(enable_dns_rebinding_protection=True, allowed_hosts=[*hosts, *([TEST_HOST] if under_pytest() else [])],
                                                        allowed_origins=[f"http://{h}" for h in hosts]),
            session_idle_timeout=30 * 60, max_sessions=64)
        self._last_fail = 0.0

    # ---- helpers -----------------------------------------------------------------------------------------------
    @staticmethod
    async def _reply(send: Send, status: int, detail: str, headers: list[tuple[bytes, bytes]] | None = None) -> None:
        body = json.dumps({"detail": detail}).encode()
        await send({"type": "http.response.start", "status": status,
                    "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode()),
                                (b"cache-control", b"no-store"), *(headers or [])]})
        await send({"type": "http.response.body", "body": body})

    def _host_ok(self, host: str | None) -> bool:
        name, port = _hostname(host or "")
        return is_test_host(name) or (name in LOOPBACK_NAMES and port == self.port)

    def _origin_ok(self, origin: str) -> bool:
        p = urlsplit(origin.strip().rstrip("/").lower())
        try:
            return p.scheme == "http" and p.hostname in LOOPBACK_NAMES and p.port == self.port and not p.path and not p.username
        except ValueError:
            return False

    def _fail(self, why: str) -> None:
        now = time.monotonic()
        if now - self._last_fail > FAIL_LOG_INTERVAL:  # a guessing loop must not flood the audit log
            self._last_fail = now
            self.rt.audit.record("?", "mcp_http", "auth_failed", detail=why)

    # ---- ASGI --------------------------------------------------------------------------------------------------
    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        peer = (scope.get("client") or (None, 0))[0]
        if not self.rt.enabled:
            return await self._reply(send, 403, "mcp_disabled")
        if not is_loopback(peer):
            return await self._reply(send, 403, "local_only")
        if not self._host_ok(headers.get("host")):
            return await self._reply(send, 421, "bad_host")
        origin = headers.get("origin")
        if origin is not None and not self._origin_ok(origin):
            return await self._reply(send, 403, "bad_origin")
        if headers.get("sec-fetch-site") not in (None, "none", "same-origin"):
            return await self._reply(send, 403, "cross_site_request")
        if scope["method"] == "OPTIONS":
            return await self._reply(send, 405, "method_not_allowed", [(b"allow", b"GET, POST, DELETE")])  # never a CORS preflight answer
        auth = headers.get("authorization", "")
        scheme, _, token = auth.partition(" ")
        client = self.rt.tokens.authenticate(token.strip()) if scheme.lower() == "bearer" else None
        if client is None:
            self._fail("bad_token")
            return await self._reply(send, 401, "unauthorized", [(b"www-authenticate", b'Bearer realm="oly-mcp"')])
        scope["oly_client"] = client
        # The SDK binds a session to the principal that opened it; the principal is the token's id, never the secret.
        scope["user"] = AuthenticatedUser(AccessToken(token="-", client_id=client.id, scopes=[s.value for s in client.scopes]))
        await self.manager.handle_request(scope, receive, send)


__all__ = ["McpHttpApp"]
