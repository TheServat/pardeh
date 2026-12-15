"""Errors of the Hub client. `code` is a stable key the UI translates; no message ever contains a token."""
from __future__ import annotations


class HubError(Exception):
    code = "hub_error"

    def __init__(self, detail: str = "") -> None:
        super().__init__(detail or self.code)


class HubUnavailable(HubError):
    """No server answered (offline, DNS, TLS, timeout, 5xx after the retries)."""
    code = "hub_unreachable"


class HubAuthError(HubError):
    """The token was rejected (expired, revoked, banned) or there is none."""
    code = "hub_auth"


class HubRejected(HubError):
    """The Hub understood the request and refused it (4xx other than 401/429)."""
    code = "hub_rejected"

    def __init__(self, status: int, error: str = "", detail: str = "") -> None:
        super().__init__(detail or f"HTTP {status}")
        self.status, self.error = status, error
        if error == "quota_exceeded":
            self.code = "hub_quota"


class HubBadResponse(HubError):
    """The answer did not match the documented schema (or exceeded the size cap)."""
    code = "hub_schema"
