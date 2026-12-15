"""The call pipeline shared by every transport: the only code that runs a capability.

    token still valid -> scope -> rate limit -> validate input -> confirmation -> idempotency -> run -> validate output -> audit

It knows nothing about the MCP SDK or HTTP, so it is tested directly. Handlers are plain functions over application
services; synchronous ones run in a worker thread so the event loop (and every other client) never blocks on SQLite or I/O.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from typing import Any

import anyio
from pydantic import BaseModel, ValidationError

from .confirm_flow import Confirmer
from .context import CallContext
from .errors import ConfirmationRequired, Denied, ToolError, translate
from .registry import Capability, Effect, Registry, Scope
from .security.audit import AuditLog
from .security.confirm import IdempotencyStore
from .security.ratelimit import RateLimited, RateLimiter
from .security.tokens import Client, TokenStore
from .security.untrusted import mark

log = logging.getLogger("pardeh.mcp")
CONTROL_FIELDS = ("confirm_token", "idempotency_key")


@dataclass
class ToolResult:
    payload: dict[str, Any]
    is_error: bool = False
    third_party: bool = False


class Dispatcher:
    def __init__(self, registry: Registry, tokens: TokenStore, audit: AuditLog, limiter: RateLimiter, confirmer: Confirmer,
                 keys: IdempotencyStore, enabled=lambda: True) -> None:
        self.registry, self.tokens, self.audit, self.limiter = registry, tokens, audit, limiter
        self.confirmer, self.keys, self._enabled = confirmer, keys, enabled

    # ---- discovery -----------------------------------------------------------
    def visible(self, client: Client) -> list[Capability]:
        """The tools this client may call. Others are hidden: an agent should not plan around tools it cannot use."""
        return [c for c in self.registry.capabilities.values() if client.allows(c.scope)]

    # ---- call ----------------------------------------------------------------
    async def call(self, name: str, raw: dict[str, Any] | None, ctx: CallContext) -> ToolResult:
        raw = dict(raw or {})
        cap = self.registry.capabilities.get(name)
        client = ctx.client
        who = client.name
        try:
            if cap is None:
                raise ToolError("not_found", f"Unknown tool {name}")
            self._admit(cap, client)
            self.limiter.take(client.id, costly=cap.effect in (Effect.COSTLY, Effect.NETWORK))
            args, control = self._parse(cap, raw)
            await self.confirmer.check(cap, ctx, args, control.get("confirm_token"), raw)
            result, replayed = await self._run(cap, ctx, args, control.get("idempotency_key"))
            payload = self._shape(cap, result)
            if replayed:
                payload["replayed"] = True
            if cap.third_party:
                payload = mark(payload)
            self.audit.record(who, name, "ok", scope=cap.scope.value, effect=cap.effect.value, args=raw)
            return ToolResult(payload, third_party=cap.third_party)
        except ConfirmationRequired as e:
            self.audit.record(who, name, "confirmation_required", scope=cap.scope.value if cap else "", effect=cap.effect.value if cap else "", args=raw)
            return ToolResult(e.payload(), is_error=True)
        except RateLimited as e:
            self.audit.record(who, name, "rate_limited", args=raw)
            return ToolResult(ToolError("rate_limited", str(e), {"retry_after_seconds": round(e.retry_after, 1)}).payload(), is_error=True)
        except Denied as e:
            self.audit.record(who, name, "denied", scope=cap.scope.value if cap else "", effect=cap.effect.value if cap else "", args=raw, detail=e.code)
            return ToolResult(e.payload(), is_error=True)
        except anyio.get_cancelled_exc_class():
            self.audit.record(who, name, "cancelled", args=raw)
            raise
        except Exception as exc:  # noqa: BLE001 - every failure becomes a structured tool error
            err = translate(exc)
            if err.code == "internal":
                log.exception("mcp tool %s failed", name)
            self.audit.record(who, name, "error", scope=cap.scope.value if cap else "", effect=cap.effect.value if cap else "", args=raw, detail=f"{err.code}: {err.message}")
            return ToolResult(err.payload(), is_error=True)

    # ---- resources -----------------------------------------------------------
    def match_resource(self, uri: str):
        """(ResourceDef, params) for a concrete uri, or None. Template parameters are single path segments."""
        for r in self.registry.resources.values():
            if not r.is_template:
                if r.uri == uri:
                    return r, {}
                continue
            pattern = "^" + re.sub(r"\\\{(\w+)\\\}", r"(?P<\1>[^/]+)", re.escape(r.uri)) + "$"
            m = re.match(pattern, uri)
            if m:
                return r, m.groupdict()
        return None

    async def read_resource(self, uri: str, ctx: CallContext) -> tuple[str, str, bool]:
        """(text, mime type, third_party). Same admission as a tool call: enabled, token, scope, rate limit, audit."""
        who = ctx.client.name
        found = self.match_resource(uri)
        try:
            if found is None:
                raise ToolError("not_found", "Unknown resource")
            res, params = found
            if not self._enabled():
                raise Denied("mcp_disabled", "Agents (MCP) are turned off in Pisheyar Settings")
            if not self.tokens.is_valid(ctx.client) or not ctx.client.allows(res.scope):
                raise Denied("scope_missing", f"This client has no '{res.scope.value}' permission")
            self.limiter.take(ctx.client.id)
            value = await anyio.to_thread.run_sync(lambda: res.handler(ctx, **params))
            text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
            self.audit.record(who, f"resource:{uri}", "ok", scope=res.scope.value, effect="read")
            return text, res.mime, res.third_party
        except Exception as exc:  # noqa: BLE001
            err = translate(exc) if not isinstance(exc, RateLimited) else ToolError("rate_limited", str(exc))
            self.audit.record(who, f"resource:{uri}", "error" if not isinstance(exc, Denied) else "denied", detail=f"{err.code}: {err.message}")
            raise err from None

    # ---- steps ---------------------------------------------------------------
    def _admit(self, cap: Capability, client: Client) -> None:
        if not self._enabled():
            raise Denied("mcp_disabled", "Agents (MCP) are turned off in Pisheyar Settings")
        if not self.tokens.is_valid(client):
            raise Denied("token_revoked", "This client was revoked in Pisheyar Settings")
        if not client.allows(cap.scope):
            raise Denied("scope_missing", f"This client has no '{cap.scope.value}' permission. The user can grant it in Pisheyar Settings > Agents (MCP).",
                         {"required_scope": cap.scope.value})

    @staticmethod
    def _parse(cap: Capability, raw: dict[str, Any]) -> tuple[BaseModel, dict[str, Any]]:
        try:
            wire = cap.wire_input().model_validate(raw)
        except ValidationError as e:
            msg = "; ".join(f"{'.'.join(str(p) for p in err['loc']) or 'arguments'}: {err['msg']}" for err in e.errors()[:6])
            raise ToolError("invalid", f"Invalid arguments: {msg}") from None
        data = wire.model_dump()
        control = {k: data.pop(k, None) for k in CONTROL_FIELDS}
        return cap.input.model_validate(data) if wire.__class__ is not cap.input else wire, control

    async def _run(self, cap: Capability, ctx: CallContext, args: BaseModel, key: str | None) -> tuple[Any, bool]:
        if cap.is_async:
            return await cap.handler(ctx, args), False
        if key and cap.takes_key:
            raw = args.model_dump()
            return await anyio.to_thread.run_sync(lambda: self.keys.run(ctx.client.id, cap.name, key, raw, lambda: cap.handler(ctx, args)))
        return await anyio.to_thread.run_sync(lambda: cap.handler(ctx, args)), False

    @staticmethod
    def _shape(cap: Capability, result: Any) -> dict[str, Any]:
        """Validate what the handler returned against the declared output model; the validated form is what is sent."""
        if isinstance(result, BaseModel):
            result = result.model_dump(mode="json")
        if not isinstance(result, dict):
            raise ToolError("internal", "Capability returned a non-object")
        try:
            return cap.output.model_validate(result).model_dump(mode="json")
        except ValidationError as e:
            log.error("capability %s broke its output schema: %s", cap.name, e)
            raise ToolError("internal", "The engine produced an unexpected result") from None
