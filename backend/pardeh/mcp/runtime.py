"""Composition root of the MCP layer: builds every part once per engine and owns its lifecycle.

`McpRuntime(engine, cfg)` is created by `api.app.create_app`. It registers the "mcp-sampling" and "agent" providers in the
engine, exposes the ASGI app mounted at /mcp, and offers what the Settings card needs (clients, tokens, activity).
"""
from __future__ import annotations

import contextlib
import json
import logging
import os
import time
from pathlib import Path
from typing import Any

from ..adapters.privatefile import write_private
from ..config import AppConfig
from .agent import AgentWork
from .capabilities import load_registry
from .confirm_flow import Confirmer
from .dispatch import Dispatcher
from .http import McpHttpApp
from .registry import PRESETS, Scope
from .sampling import SamplingGateway, SamplingProvider
from .security.audit import AuditLog
from .security.confirm import ConfirmStore, IdempotencyStore
from .security.ratelimit import RateLimiter
from .security.tokens import TokenStore
from .server import build_server
from .sessions import SessionRegistry

log = logging.getLogger("pardeh.mcp")


def mcp_dir(cfg: AppConfig) -> Path:
    return cfg.data_dir / "mcp"


class McpConfig:
    """`mcp/config.json`: whether Agents (MCP) is on. Off by default; kept in memory, written atomically."""

    def __init__(self, directory: Path) -> None:
        self.file = directory / "config.json"
        try:
            self.enabled = bool(json.loads(self.file.read_text("utf-8")).get("enabled", False))
        except (OSError, ValueError):
            self.enabled = False

    def set_enabled(self, value: bool) -> None:
        self.enabled = value
        write_private(self.file, json.dumps({"enabled": value}))


class McpRuntime:
    def __init__(self, engine: Any, cfg: AppConfig, *, calls_per_minute: int = 120, costly_per_minute: int = 12) -> None:
        self.engine, self.cfg = engine, cfg
        self.dir = mcp_dir(cfg)
        self.config = McpConfig(self.dir)
        self.tokens = TokenStore(self.dir)
        self.audit = AuditLog(self.dir)
        self.sessions = SessionRegistry()
        self.registry = load_registry().available(engine)
        self.dispatcher = Dispatcher(self.registry, self.tokens, self.audit, RateLimiter(calls_per_minute, costly_per_minute),
                                     Confirmer(ConfirmStore()), IdempotencyStore(), enabled=lambda: self.enabled)
        self.sampling = SamplingGateway(self.sessions, self.tokens.is_valid, lambda: self.enabled)
        self.agent = AgentWork(engine, self.dir, self.sessions)
        engine.mcp = self  # the agent provider asks the runtime whether MCP is on and who is connected
        engine.providers.register(SamplingProvider(self.sampling))
        engine.providers.agent = self.agent
        self.server = build_server(self)
        self.http = McpHttpApp(self, cfg.port)

    @property
    def enabled(self) -> bool:
        return self.config.enabled

    # ---- lifecycle ---------------------------------------------------------------------------------------------
    @contextlib.asynccontextmanager
    async def running(self):
        """Wrap the engine's lifespan: starts the session manager, publishes the port for the stdio launcher, cleans up on exit."""
        self._publish_engine()
        try:
            async with self.http.manager.run():
                yield
        finally:
            self.tokens.flush()
            (self.dir / "engine.json").unlink(missing_ok=True)
            self._forget_launch_token()

    def _forget_launch_token(self) -> None:
        """Remove the token file the stdio launcher wrote for this engine (only when it is this engine's token)."""
        f = self.dir / "launch.token"
        try:
            if self.cfg.launch_token and f.read_text("utf-8").strip() == self.cfg.launch_token:
                f.unlink(missing_ok=True)
        except OSError:
            pass

    def _publish_engine(self) -> None:
        """`mcp/engine.json` tells the launcher where this engine listens (no secret in it)."""
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
            tmp = self.dir / f"engine.json.{os.getpid()}.tmp"
            tmp.write_text(json.dumps({"port": self.cfg.port, "pid": os.getpid(), "started": int(time.time())}), "utf-8")
            os.replace(tmp, self.dir / "engine.json")
        except OSError as e:
            log.warning("could not write engine.json: %s", e)

    # ---- management (Settings card) ------------------------------------------------------------------------------
    def status(self) -> dict[str, Any]:
        return {"enabled": self.enabled, "endpoint": f"http://127.0.0.1:{self.cfg.port}/mcp", "port": self.cfg.port,
                "clients": self.tokens.list(), "connected": self.sessions.describe(self.tokens.is_valid),
                "tools": len(self.registry.capabilities), "resources": len(self.registry.resources), "prompts": len(self.registry.prompts),
                "sampling_available": self.sampling.reason_unavailable() is None, "presets": {k: ["read", *(s.value for s in v)] for k, v in PRESETS.items()},
                "scopes": [s.value for s in Scope]}

    def catalog(self) -> list[dict[str, Any]]:
        return [{"name": c.name, "title": c.title, "scope": c.scope.value, "effect": c.effect.value, "confirm": c.can_confirm,
                 "third_party": c.third_party, "description": c.description.split("\n")[0]} for c in self.registry.capabilities.values()]
