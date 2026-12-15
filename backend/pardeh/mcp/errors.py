"""Errors of the MCP layer. Each carries a stable machine code so an agent can react (retry, ask the user, give up)."""
from __future__ import annotations

from typing import Any

from ..domain.errors import Cancelled, Conflict, InsufficientSpace, Invalid, ModelMissing, NeedsCookies, NotFound, PardehError, Unavailable


class ToolError(Exception):
    def __init__(self, code: str, message: str, data: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.code, self.message, self.data = code, message, data or {}

    def payload(self) -> dict[str, Any]:
        return {"status": "error", "code": self.code, "message": self.message, **self.data}


class Denied(ToolError):
    """The token lacks the scope (or MCP is off). Nothing was done."""


class ConfirmationRequired(ToolError):
    """Not an error of the call: the action is waiting for the user's yes. Nothing was done."""

    def __init__(self, summary: str, token: str, expires_in: int) -> None:
        super().__init__("confirmation_required", summary, {
            "confirm_token": token, "expires_in_seconds": expires_in,
            "how_to_confirm": "Ask the user whether to go ahead. If they agree, call this same tool again with identical "
                              "arguments plus confirm_token. Do not confirm on your own."})


def translate(exc: Exception) -> ToolError:
    """Domain and library errors as tool errors (never a stack trace; messages are the services' own)."""
    if isinstance(exc, ToolError):
        return exc
    if isinstance(exc, NotFound):
        return ToolError("not_found", str(exc))
    if isinstance(exc, Invalid):
        return ToolError("invalid", str(exc))
    if isinstance(exc, Conflict):
        return ToolError("conflict", str(exc))
    if isinstance(exc, ModelMissing):
        return ToolError("model_missing", str(exc), {"model_id": exc.model_id})
    if isinstance(exc, NeedsCookies):
        return ToolError("needs_cookies", "YouTube asks for a signed-in session; the user must set up cookies in Pisheyar Settings")
    if isinstance(exc, InsufficientSpace):
        return ToolError("insufficient_space", str(exc))
    if isinstance(exc, Unavailable):
        return ToolError("unavailable", str(exc))
    if isinstance(exc, Cancelled):
        return ToolError("cancelled", "The operation was cancelled")
    if isinstance(exc, PardehError):
        return ToolError("failed", str(exc))
    return ToolError("internal", "Unexpected error; see the Pisheyar log")
