"""Providers that are not built in: plug-ins registered at start-up (the MCP layer adds "mcp-sampling" and "agent").

A plug-in can serve any task that uses an LLM (translation, summaries, chapters, word meanings) without the pipelines
knowing what is behind it. Nothing here imports the MCP package.
"""
from __future__ import annotations

from typing import Any, Protocol

from ..domain.errors import Invalid


class ProviderPlugin(Protocol):
    name: str

    def unavailable_reason(self) -> str | None:
        """None when it can serve requests right now, else a stable code (e.g. `mcp_sampling_unavailable`)."""

    def llm(self, model: str) -> Any:
        """An `adapters.llm.LlmClient` (summaries, chapters, meanings)."""

    def translator(self, model: str) -> Any:
        """An `adapters.translators._LlmTranslator` (subtitle translation)."""


class AgentTranslation(Protocol):
    """The "agent" translation provider: the job waits while the user's own agent translates through tools."""

    def run_job(self, ctx: Any, video_id: int, src: str, dst: str) -> None: ...

    def unavailable_reason(self) -> str | None: ...


class ExtraProviders:
    def __init__(self) -> None:
        self._plugins: dict[str, ProviderPlugin] = {}
        self.agent: AgentTranslation | None = None

    def register(self, plugin: ProviderPlugin) -> None:
        self._plugins[plugin.name] = plugin

    def names(self) -> list[str]:
        return list(self._plugins)

    def get(self, name: str) -> ProviderPlugin | None:
        return self._plugins.get(name)

    def require(self, name: str) -> ProviderPlugin:
        plugin = self._plugins.get(name)
        if plugin is None:
            raise Invalid(f"provider_unavailable: {name} is not available (turn on Agents (MCP) in Settings)")
        return plugin

    def preflight(self, name: str) -> None:
        """Fail at submit time, with a code the UI can explain, when an extra provider cannot serve right now."""
        if name == "agent":
            reason = self.agent.unavailable_reason() if self.agent else "agent_unavailable"
        elif name in self._plugins:
            reason = self._plugins[name].unavailable_reason()
        else:
            return
        if reason:
            raise Invalid(reason)
