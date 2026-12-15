"""Management routes for the Settings card "Agents (MCP)": turn it on, create and revoke clients, see activity.

Loopback only (the same rule as settings and the updater). Nothing here is reachable through MCP itself: an agent cannot
create tokens, widen its own scopes or turn the audit log off. Tokens are returned once, at creation.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from ..api.guard import local_only
from ..domain.errors import Invalid
from . import snippets
from .registry import PRESETS
from .runtime import McpRuntime


class EnabledBody(BaseModel):
    enabled: bool


class ClientBody(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    preset: str | None = Field(None, description="read-only | learning | assistant | full")
    scopes: list[str] | None = Field(None, max_length=8)


class ScopesBody(BaseModel):
    scopes: list[str] = Field(max_length=8)


def build_router(rt: McpRuntime) -> APIRouter:
    r = APIRouter(prefix="/api/mcp", dependencies=[Depends(local_only)])

    @r.get("")
    def status():
        return rt.status()

    @r.put("/enabled")
    def set_enabled(body: EnabledBody):
        rt.config.set_enabled(body.enabled)
        rt.audit.record("settings", "mcp_enabled" if body.enabled else "mcp_disabled", "ok")
        return rt.status()

    @r.post("/clients", status_code=201)
    def create_client(body: ClientBody):
        if body.preset is not None and body.preset not in PRESETS:
            raise Invalid("Unknown preset")
        scopes = body.scopes if body.scopes is not None else [s.value for s in PRESETS.get(body.preset or "read-only", ())]
        client, token = rt.tokens.create(body.name, scopes)
        rt.audit.record("settings", "client_created", "ok", args={"name": client["name"], "scopes": ",".join(client["scopes"])})
        return {"client": client, "token": token, "token_file": str(rt.tokens.token_file(client["name"])),
                "snippets": snippets.build(client["name"], rt.cfg.port, token)}

    @r.get("/clients/{client_id}/snippets")
    def client_snippets(client_id: str):
        for c in rt.tokens.list():
            if c["id"] == client_id:
                return snippets.build(c["name"], rt.cfg.port, None)  # the token is shown only at creation
        raise Invalid("Unknown client")

    @r.put("/clients/{client_id}/scopes")
    def set_scopes(client_id: str, body: ScopesBody):
        rec = rt.tokens.set_scopes(client_id, body.scopes)
        rt.audit.record("settings", "client_scopes", "ok", args={"name": rec["name"], "scopes": ",".join(rec["scopes"])})
        return rec

    @r.delete("/clients/{client_id}", status_code=204)
    def revoke(client_id: str):
        rt.tokens.revoke(client_id)
        rt.dispatcher.limiter.forget(client_id)
        rt.audit.record("settings", "client_revoked", "ok", args={"id": client_id})

    @r.get("/audit")
    def audit(limit: int = 100):
        return {"items": rt.audit.recent(limit)}

    @r.get("/tools")
    def tools():
        return {"items": rt.catalog()}

    return r
