"""What a capability handler receives besides its arguments."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

from .security.tokens import Client

ProgressFn = Callable[[float, float | None, str | None], Awaitable[None]]


async def _no_progress(progress: float, total: float | None = None, message: str | None = None) -> None:
    return None


@dataclass
class CallContext:
    """One tool call. `engine` is the application's service container (api.app.Services); handlers use it exactly as the
    REST routes do. `session` is the live MCP session (None in unit tests); `progress` sends a progress notification when
    the client asked for them."""
    engine: Any
    client: Client
    runtime: Any = None
    session: Any = None
    request_id: Any = None
    progress: ProgressFn = field(default=_no_progress)
    client_name: str = ""     # the connected agent's own name (clientInfo.name), for provenance of what it writes
    can_elicit: bool = False

    @property
    def svc(self) -> Any:
        return self.engine

    @property
    def provenance(self) -> str:
        """`agent:<client>`: stored with every track an agent wrote, so the UI and the user can tell it apart."""
        return "agent:" + (self.client_name or self.client.name)[:40]
