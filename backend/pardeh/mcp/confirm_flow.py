"""Confirmation of destructive and costly capabilities: elicitation when the client supports it, else a two-step token."""
from __future__ import annotations

import logging
from typing import Any

import anyio
from pydantic import BaseModel

from .context import CallContext
from .errors import ConfirmationRequired, ToolError
from .registry import Capability
from .security.confirm import ConfirmStore

log = logging.getLogger("pardeh.mcp")
ELICIT_TIMEOUT = 300.0
_SCHEMA = {"type": "object", "properties": {"confirm": {"type": "boolean", "title": "Yes, do it", "default": False}}, "required": ["confirm"]}


class Confirmer:
    def __init__(self, store: ConfirmStore) -> None:
        self.store = store

    async def check(self, cap: Capability, ctx: CallContext, args: BaseModel, token: str | None, raw: dict[str, Any]) -> None:
        if not cap.can_confirm:
            return
        reason = await anyio.to_thread.run_sync(cap.confirm_reason, ctx, args)
        if reason is None:
            return
        wire_args = args.model_dump()
        if token:
            self.store.consume(token, ctx.client.id, cap.name, wire_args)  # raises Invalid when wrong, expired or reused
            return
        if ctx.can_elicit and ctx.session is not None:
            answer = await self._elicit(cap, ctx, reason)
            if answer is True:
                return
            if answer is False:
                raise ToolError("declined", "The user declined; nothing was done")
        # No elicitation (or it failed): hand out a single-use token bound to exactly these arguments.
        new, ttl = self.store.issue(ctx.client.id, cap.name, wire_args)
        raise ConfirmationRequired(f"Needs the user's confirmation: {reason}", new, ttl)

    @staticmethod
    async def _elicit(cap: Capability, ctx: CallContext, reason: str) -> bool | None:
        """True = user said yes, False = no/cancel, None = the client could not ask (fall back to the token)."""
        try:
            with anyio.fail_after(ELICIT_TIMEOUT):
                res = await ctx.session.elicit(message=f"Pisheyar: {reason}. Allow {ctx.client.name} to do this?", requestedSchema=_SCHEMA,
                                               related_request_id=ctx.request_id)
        except TimeoutError:
            return False
        except Exception as e:  # noqa: BLE001 - a client that advertises elicitation but fails it must not block the tool
            log.info("elicitation failed (%s); using a confirmation token", type(e).__name__)
            return None
        return res.action == "accept" and bool((res.content or {}).get("confirm"))
