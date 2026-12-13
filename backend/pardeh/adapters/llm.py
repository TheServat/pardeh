"""Free-text chat completion for the summary and chapter features (Ollama, OpenRouter, Gemini).

Every call has a timeout, bounded retries with jittered backoff for transient failures, cooperative cancellation,
and failures that carry a stable machine code (the UI maps `llm_*` codes to Persian messages). API keys are sent in
headers only and never logged.
"""
from __future__ import annotations

import json
import random
import threading
import time
from dataclasses import dataclass
from typing import Callable, Protocol

import httpx

from ..domain.errors import Cancelled, PardehError

MAX_ATTEMPTS = 3
CONNECT_TIMEOUT = 10.0


class LlmError(PardehError):
    """A provider failure. `code` is one of the llm_* codes; str() is "<code>: <detail>"."""
    status = 502

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code


class LlmClient(Protocol):
    provider: str
    model: str

    def complete(self, system: str, user: str, *, json_mode: bool = False, max_tokens: int = 2048,
                 cancel: threading.Event | None = None) -> str: ...


def _wait(seconds: float, cancel: threading.Event | None, sleep: Callable[[float], None]) -> None:
    if cancel is not None:
        if cancel.wait(seconds):
            raise Cancelled()
    else:
        sleep(seconds)


def _http_error(provider: str, r: httpx.Response) -> LlmError:
    if r.status_code in (401, 403):
        return LlmError("llm_missing_key", f"{provider} rejected the API key (HTTP {r.status_code})")
    if r.status_code == 404:
        return LlmError("llm_model_missing", f"{provider} does not know this model")
    if r.status_code == 429:
        return LlmError("llm_rate_limited", f"{provider} is rate limiting (HTTP 429)")
    return LlmError("llm_error", f"{provider} answered HTTP {r.status_code}")


def _retrying(provider: str, call: Callable[[], str], cancel: threading.Event | None, sleep: Callable[[float], None]) -> str:
    """Run `call`, retrying transient failures (timeouts, 429, 5xx, dropped connections) a bounded number of times."""
    last: LlmError | None = None
    for attempt in range(MAX_ATTEMPTS):
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        try:
            return call()
        except httpx.TimeoutException:
            last = LlmError("llm_timeout", f"{provider} did not answer in time")
        except httpx.ConnectError:
            last = LlmError("llm_unreachable", f"{provider} is not reachable")
        except httpx.TransportError as e:
            last = LlmError("llm_unreachable", f"{provider} connection failed: {type(e).__name__}")
        except _Transient as e:
            last = e.error
        if last.code in ("llm_unreachable",) and attempt >= 1:
            break  # a refused connection will not fix itself within seconds
        if attempt + 1 < MAX_ATTEMPTS:
            _wait(min(2 ** attempt, 8) * random.uniform(0.7, 1.4), cancel, sleep)
    assert last is not None
    raise last


class _Transient(Exception):
    def __init__(self, error: LlmError) -> None:
        self.error = error


def _check(provider: str, r: httpx.Response) -> None:
    if r.status_code == 429 or r.status_code >= 500:
        raise _Transient(_http_error(provider, r))
    if r.status_code >= 400:
        raise _http_error(provider, r)


@dataclass
class OllamaLlm:
    url: str
    model: str
    num_ctx: int = 4096
    timeout_s: float = 240.0  # per stream chunk; generation itself is streamed so it can be cancelled
    deadline_s: float = 900.0  # hard cap per request
    keep_alive: str = "10m"
    provider: str = "ollama"
    sleep: Callable[[float], None] = time.sleep

    def complete(self, system, user, *, json_mode=False, max_tokens=2048, cancel=None):
        def call() -> str:
            parts: list[str] = []
            t0 = time.monotonic()
            body = {"model": self.model, "stream": True, "keep_alive": self.keep_alive,
                    "options": {"temperature": 0.3, "num_ctx": self.num_ctx, "num_predict": max_tokens},
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
            if json_mode:
                body["format"] = "json"
            with httpx.stream("POST", f"{self.url.rstrip('/')}/api/chat", json=body,
                              timeout=httpx.Timeout(self.timeout_s, connect=CONNECT_TIMEOUT)) as r:
                if r.status_code >= 400:
                    r.read()
                    raise _check_ollama(r)
                for line in r.iter_lines():
                    if cancel is not None and cancel.is_set():
                        raise Cancelled()
                    if time.monotonic() - t0 > self.deadline_s:
                        raise httpx.ReadTimeout("deadline")
                    if line:
                        parts.append(json.loads(line).get("message", {}).get("content", ""))
            return "".join(parts)

        try:
            return _retrying("Ollama", call, cancel, self.sleep)
        except ValueError as e:  # malformed stream line
            raise LlmError("llm_bad_response", "Ollama sent an unreadable stream") from e


def _check_ollama(r: httpx.Response) -> LlmError | _Transient:
    if r.status_code == 404:
        return LlmError("llm_model_missing", "The Ollama model is not installed")
    if r.status_code >= 500:
        return _Transient(LlmError("llm_error", f"Ollama answered HTTP {r.status_code}"))
    return LlmError("llm_error", f"Ollama answered HTTP {r.status_code}")


@dataclass
class OpenRouterLlm:
    api_key: str
    model: str
    timeout_s: float = 180.0
    provider: str = "openrouter"
    sleep: Callable[[float], None] = time.sleep

    def complete(self, system, user, *, json_mode=False, max_tokens=2048, cancel=None):
        if not self.api_key:
            raise LlmError("llm_missing_key", "The OpenRouter API key is not set")

        def call() -> str:
            r = httpx.post("https://openrouter.ai/api/v1/chat/completions",
                           timeout=httpx.Timeout(self.timeout_s, connect=CONNECT_TIMEOUT),
                           headers={"Authorization": f"Bearer {self.api_key}"},
                           json={"model": self.model, "temperature": 0.3, "max_tokens": max_tokens,
                                 "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
            _check(self.provider, r)
            try:
                return r.json()["choices"][0]["message"]["content"] or ""
            except (ValueError, KeyError, IndexError, TypeError) as e:
                raise LlmError("llm_bad_response", "OpenRouter sent an unexpected reply") from e

        return _retrying("OpenRouter", call, cancel, self.sleep)


@dataclass
class GeminiLlm:
    api_key: str
    model: str
    timeout_s: float = 180.0
    provider: str = "gemini"
    sleep: Callable[[float], None] = time.sleep

    def complete(self, system, user, *, json_mode=False, max_tokens=2048, cancel=None):
        if not self.api_key:
            raise LlmError("llm_missing_key", "The Gemini API key is not set")

        def call() -> str:
            gen: dict = {"temperature": 0.3, "maxOutputTokens": max_tokens}
            if json_mode:
                gen["responseMimeType"] = "application/json"
            r = httpx.post(f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent",
                           timeout=httpx.Timeout(self.timeout_s, connect=CONNECT_TIMEOUT),
                           headers={"x-goog-api-key": self.api_key},  # header, not URL, so it never reaches a log
                           json={"systemInstruction": {"parts": [{"text": system}]},
                                 "contents": [{"role": "user", "parts": [{"text": user}]}], "generationConfig": gen})
            _check(self.provider, r)
            try:
                return "".join(p.get("text", "") for p in r.json()["candidates"][0]["content"]["parts"])
            except (ValueError, KeyError, IndexError, TypeError) as e:
                raise LlmError("llm_bad_response", "Gemini sent an unexpected reply (blocked or empty)") from e

        return _retrying("Gemini", call, cancel, self.sleep)


def create_llm(provider: str, model: str, *, ollama_url: str, num_ctx: int, api_key: str = "") -> LlmClient:
    if provider == "ollama":
        return OllamaLlm(ollama_url, model, num_ctx)
    if provider == "openrouter":
        return OpenRouterLlm(api_key, model)
    if provider == "gemini":
        return GeminiLlm(api_key, model)
    raise LlmError("llm_error", f"Unknown provider {provider}")
