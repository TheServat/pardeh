"""The "mcp-sampling" provider: Pisheyar's own translate and summary jobs ask the connected client's model (MCP sampling/createMessage).

Why it is safe to build jobs on top of a remote model:
* every request has a timeout and is cancelled with the job; retries are bounded and jittered;
* prompt size, answer size and the number of calls per job are limited (a runaway loop cannot spend the user's tokens);
* one request at a time per client (clients answer sequentially and ask the user to approve);
* when no connected client supports sampling the provider reports `mcp_sampling_unavailable` at submit time, and a job
  that loses its client falls back the way every other provider does (Google for the failing sentences).
"""
from __future__ import annotations

import asyncio
import random
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from ..adapters.llm import LlmError
from ..adapters.translators import TranslationError, Usage, _LlmTranslator
from ..domain.errors import Cancelled
from .sessions import SessionRegistry, SessionState

NAME = "mcp-sampling"
REQUEST_TIMEOUT = 180.0
MAX_ATTEMPTS = 3
MAX_PROMPT_CHARS = 120_000
MAX_ANSWER_TOKENS = 8192
MAX_CALLS_PER_PROVIDER = 1500    # per provider instance (one job)
MAX_CHARS_PER_PROVIDER = 4_000_000


@dataclass
class Budget:
    calls: int = 0
    chars: int = 0

    def spend(self, n: int) -> None:
        self.calls += 1
        self.chars += n
        if self.calls > MAX_CALLS_PER_PROVIDER or self.chars > MAX_CHARS_PER_PROVIDER:
            raise TranslationError("mcp_sampling_budget: this job used its limit of sampling requests")


class SamplingGateway:
    """Finds a client that can be sampled and runs one request on its event loop from a job thread."""

    def __init__(self, sessions: SessionRegistry, valid: Callable[[Any], bool], enabled: Callable[[], bool],
                 timeout: float = REQUEST_TIMEOUT, sleep: Callable[[float], None] = time.sleep) -> None:
        self.sessions, self._valid, self._enabled, self.timeout, self._sleep = sessions, valid, enabled, timeout, sleep

    def reason_unavailable(self) -> str | None:
        if not self._enabled():
            return "mcp_disabled: turn on Agents (MCP) in Settings"
        if not self.sessions.sampling_candidates(self._valid):
            return "mcp_sampling_unavailable: no connected agent supports sampling. Connect a client that does, or pick another provider"
        return None

    def complete(self, system: str, user: str, max_tokens: int, cancel: threading.Event | None = None, json_hint: bool = False) -> tuple[str, str]:
        """(text, model). Retries transient failures; raises TranslationError/LlmError-compatible errors."""
        if len(system) + len(user) > MAX_PROMPT_CHARS:
            raise TranslationError("mcp_sampling_too_large: the request is too large for sampling")
        last: Exception | None = None
        for attempt in range(MAX_ATTEMPTS):
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            states = self.sessions.sampling_candidates(self._valid) if self._enabled() else []
            if not states:
                raise TranslationError("mcp_sampling_unavailable: no connected agent supports sampling")
            try:
                return self._once(states[0], system, user, min(max_tokens, MAX_ANSWER_TOKENS), cancel)
            except Cancelled:
                raise
            except Exception as e:  # noqa: BLE001 - timeouts, the client refusing, a closed connection
                last = e
                wait = min(2 ** attempt, 8) * random.uniform(0.7, 1.4)
                if cancel is not None:
                    if cancel.wait(wait):
                        raise Cancelled() from None
                else:
                    self._sleep(wait)
        raise TranslationError(f"mcp_sampling_failed: {type(last).__name__}: {str(last)[:160]}")

    def _once(self, st: SessionState, system: str, user: str, max_tokens: int, cancel: threading.Event | None) -> tuple[str, str]:
        fut = asyncio.run_coroutine_threadsafe(self._ask(st, system, user, max_tokens), st.loop)
        end = time.monotonic() + self.timeout
        try:
            while True:
                if cancel is not None and cancel.is_set():
                    raise Cancelled()
                try:
                    return fut.result(timeout=0.5)
                except TimeoutError:
                    if time.monotonic() > end:
                        raise TimeoutError("the client did not answer in time") from None
                except asyncio.CancelledError:
                    raise RuntimeError("the connection closed") from None
        finally:
            if not fut.done():
                fut.cancel()

    @staticmethod
    async def _ask(st: SessionState, system: str, user: str, max_tokens: int) -> tuple[str, str]:
        from mcp import types
        async with st.sampling_lock:
            res = await st.session.create_message(
                messages=[types.SamplingMessage(role="user", content=types.TextContent(type="text", text=user))],
                system_prompt=system, max_tokens=max_tokens, temperature=0.2,
                model_preferences=types.ModelPreferences(speedPriority=0.6, intelligencePriority=0.6, costPriority=0.5))
        content = res.content
        blocks = content if isinstance(content, list) else [content]
        text = "".join(b.text for b in blocks if getattr(b, "type", "") == "text")
        if not text.strip():
            raise RuntimeError("the client returned no text")
        return text, getattr(res, "model", "") or "client-model"


class SamplingLlm:
    """`adapters.llm.LlmClient` over sampling (summaries, chapters, meanings)."""
    provider = NAME

    def __init__(self, gateway: SamplingGateway) -> None:
        self.gateway, self.model, self.budget = gateway, "client-model", Budget()

    def complete(self, system: str, user: str, *, json_mode: bool = False, max_tokens: int = 2048, cancel: threading.Event | None = None) -> str:
        try:
            self.budget.spend(len(system) + len(user))
            text, self.model = self.gateway.complete(system, user, max_tokens, cancel, json_mode)
            return text
        except TranslationError as e:
            raise LlmError("llm_mcp_sampling", str(e)) from None


@dataclass
class SamplingTranslator(_LlmTranslator):
    """`_LlmTranslator` over sampling (subtitle translation, glossary, sentence fixing); usage is counted in characters/4 tokens."""
    gateway: SamplingGateway
    model: str = "client-model"
    budget: Budget = field(default_factory=Budget)
    cancel: threading.Event | None = None

    def _complete(self, system: str, user: str, expected_tokens: int = 0) -> str:
        self.budget.spend(len(system) + len(user))
        text, model = self.gateway.complete(system, user, max(512, expected_tokens * 2), self.cancel, json_hint=True)
        self.model = model
        self.usage.add((len(system) + len(user)) // 4, len(text) // 4)  # estimate: the client does not report tokens
        return text


class SamplingProvider:
    """The plug-in registered in `services.extra_providers.ExtraProviders`."""
    name = NAME

    def __init__(self, gateway: SamplingGateway) -> None:
        self.gateway = gateway

    def unavailable_reason(self) -> str | None:
        return self.gateway.reason_unavailable()

    def llm(self, model: str) -> SamplingLlm:
        return SamplingLlm(self.gateway)

    def translator(self, model: str) -> SamplingTranslator:
        return SamplingTranslator(self.gateway)
