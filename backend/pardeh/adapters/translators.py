"""Translation providers behind one interface. Keys are never logged."""
from __future__ import annotations

import json
import random
import re
import time
from dataclasses import dataclass
from typing import Protocol

import httpx

TIMEOUT = httpx.Timeout(120.0, connect=10.0)
LANG_NAMES = {"en": "English", "fa": "Persian (Farsi)"}


class TranslationError(RuntimeError):
    pass


@dataclass
class Usage:
    """Token usage of one job (summed over its calls). `cost_usd` is what the provider reported, if it did."""
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cached_tokens: int = 0
    cost_usd: float | None = None

    def add(self, input_tokens: int = 0, output_tokens: int = 0, cached_tokens: int = 0, cost: float | None = None) -> None:
        self.calls += 1
        self.input_tokens += int(input_tokens or 0)
        self.output_tokens += int(output_tokens or 0)
        self.cached_tokens += int(cached_tokens or 0)
        if cost is not None:
            self.cost_usd = (self.cost_usd or 0.0) + float(cost)

    def merge(self, other: "Usage") -> None:
        self.calls += other.calls
        self.input_tokens += other.input_tokens
        self.output_tokens += other.output_tokens
        self.cached_tokens += other.cached_tokens
        if other.cost_usd is not None:
            self.cost_usd = (self.cost_usd or 0.0) + other.cost_usd


class Translator(Protocol):
    def translate(self, lines: list[str], before: list[str], after: list[str], src: str, dst: str) -> list[str]:
        """Translate `lines` one-to-one. `before`/`after` are untranslated context only."""


def build_prompt(lines: list[str], before: list[str], after: list[str], src: str, dst: str) -> tuple[str, str]:
    system = (
        f"You are a professional subtitle translator from {LANG_NAMES[src]} to {LANG_NAMES[dst]}. "
        "Translate naturally and concisely for on-screen reading, keeping the speaker's tone. "
        "Keep proper nouns, code and numbers intact. Never merge or split lines: the output array "
        "must have exactly the same number of items as the numbered input lines, in order. "
        'Reply ONLY with JSON: {"translations": ["...", "..."]}.'
    )
    parts = []
    if before:
        parts.append("Context before (do not translate):\n" + "\n".join(before))
    parts.append("Lines to translate:\n" + "\n".join(f"{i + 1}. {t.replace(chr(10), ' ')}" for i, t in enumerate(lines)))
    if after:
        parts.append("Context after (do not translate):\n" + "\n".join(after))
    return system, "\n\n".join(parts)


def parse_translations(raw: str) -> list[str]:
    """Extract the JSON list from a model reply (tolerates code fences / prose around it)."""
    raw = raw.strip()
    m = re.search(r"\{.*\}|\[.*\]", raw, re.S)
    if not m:
        raise TranslationError("Model reply contained no JSON")
    try:
        data = json.loads(m.group(0))
    except ValueError as e:
        raise TranslationError("Model reply was not valid JSON") from e
    if isinstance(data, dict):
        data = data.get("translations")
    if not isinstance(data, list) or not all(isinstance(x, str) for x in data):
        raise TranslationError("Model reply had the wrong shape")
    return [re.sub(r"^\s*\d+[.)]\s+", "", x).strip() for x in data]


class GoogleTranslator:
    """Unofficial, free Google Translate web endpoint (rate limited, may change without notice)."""

    URL = "https://translate.googleapis.com/translate_a/single"
    MAX_ATTEMPTS = 4
    MIN_INTERVAL = 0.35  # polite throttle between requests

    def __init__(self, sleep=time.sleep, client: httpx.Client | None = None) -> None:
        self._sleep, self._client, self._last = sleep, client, 0.0

    def _post(self, text: str, src: str, dst: str) -> str:
        wait = self.MIN_INTERVAL - (time.monotonic() - self._last)
        if wait > 0:
            self._sleep(wait)
        last: str = ""
        for attempt in range(self.MAX_ATTEMPTS):
            try:
                self._last = time.monotonic()
                post = (self._client or httpx).post
                r = post(self.URL, params={"client": "gtx", "sl": src, "tl": dst, "dt": "t"}, data={"q": text},
                         timeout=httpx.Timeout(30.0, connect=10.0), headers={"User-Agent": "Mozilla/5.0"})
                if r.status_code == 429 or r.status_code >= 500:
                    last = f"HTTP {r.status_code}"
                else:
                    r.raise_for_status()
                    return "".join(seg[0] for seg in r.json()[0] if seg and seg[0])
            except httpx.HTTPError as e:
                last = type(e).__name__
            except (ValueError, IndexError, TypeError) as e:
                raise TranslationError("google_bad_response") from e
            self._sleep(min(2 ** attempt, 20) * random.uniform(0.7, 1.4))  # exponential backoff with jitter
        raise TranslationError(f"google_unavailable: {last}")

    def translate(self, lines, before, after, src, dst):
        text = self._post("\n".join(" ".join(l.split()) for l in lines), src, dst)
        return [x.strip() for x in text.split("\n")]


def build_polish_prompt(en: list[str], fa: list[str]) -> tuple[str, str]:
    system = ("You are a Persian subtitle editor. For each numbered line you get the English original and a draft Persian "
              "translation. Fix mistranslated idioms and unnatural phrasing using the English meaning; keep each line short "
              "and keep the same number of lines. "
              'Reply ONLY with JSON: {"translations": ["...", "..."]}.')
    user = "\n".join(f"{i + 1}. EN: {e.replace(chr(10), ' ')}\n   FA: {f.replace(chr(10), ' ')}" for i, (e, f) in enumerate(zip(en, fa)))
    return system, user


class _LlmTranslator:
    sub_progress = None  # optional callable(fraction) set by the pipeline for in-batch progress
    usage: Usage  # set per instance in __post_init__; summed over every call of the job
    model: str = ""

    def __post_init__(self) -> None:
        self.usage = Usage()

    def complete_json(self, system: str, user: str, expected_tokens: int = 0) -> str:
        """One structured-output call. `system` is the stable prefix (style guide + glossary), kept first so provider
        prompt caching applies; the changing batch goes in `user`. Transport errors become TranslationError."""
        try:
            return self._complete(system, user, expected_tokens)
        except httpx.HTTPError as e:
            raise TranslationError(f"{type(self).__name__} request failed: {type(e).__name__}") from e

    def _complete(self, system: str, user: str, expected_tokens: int = 0) -> str: ...

    def polish(self, en: list[str], fa: list[str]) -> list[str]:
        system, user = build_polish_prompt(en, fa)
        try:
            return parse_translations(self._complete(system, user, sum(len(x) for x in fa) // 2 + 20))
        except httpx.HTTPError as e:
            raise TranslationError(f"{type(self).__name__} request failed: {type(e).__name__}") from e

    def translate(self, lines, before, after, src, dst):
        system, user = build_prompt(lines, before, after, src, dst)
        try:
            expected = sum(len(x) for x in lines) // 2 + 20 * len(lines)
            return parse_translations(self._complete(system, user, expected))
        except httpx.HTTPError as e:
            raise TranslationError(f"{type(self).__name__} request failed: {type(e).__name__}") from e


@dataclass
class OllamaTranslator(_LlmTranslator):
    url: str
    model: str
    num_ctx: int = 4096          # the model default (128k) makes a 4 GB GPU spill to CPU and crawl
    keep_alive: str = "10m"
    timeout_s: float = 180.0
    last_tps: float = 0.0

    def _options(self) -> dict:
        return {"temperature": 0.2, "num_ctx": self.num_ctx}

    def warm(self) -> None:
        """Load the model with the small context before the first real request."""
        r = httpx.post(f"{self.url.rstrip('/')}/api/generate", timeout=httpx.Timeout(self.timeout_s, connect=10.0),
                       json={"model": self.model, "prompt": "", "stream": False, "keep_alive": self.keep_alive, "options": self._options()})
        if r.status_code == 404:
            raise TranslationError(f"ollama_model_missing: {self.model}")
        r.raise_for_status()

    def _complete(self, system: str, user: str, expected_tokens: int = 0) -> str:
        parts: list[str] = []
        count = 0
        with httpx.stream("POST", f"{self.url.rstrip('/')}/api/chat", timeout=httpx.Timeout(self.timeout_s, connect=10.0), json={
                "model": self.model, "stream": True, "format": "json", "keep_alive": self.keep_alive, "options": self._options(),
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}) as r:
            if r.status_code == 404:
                raise TranslationError(f"ollama_model_missing: {self.model}")
            r.raise_for_status()
            for line in r.iter_lines():
                if not line:
                    continue
                d = json.loads(line)
                parts.append(d.get("message", {}).get("content", ""))
                count += 1
                if self.sub_progress and expected_tokens:
                    self.sub_progress(min(count / expected_tokens, 0.95))  # real generated tokens vs expected
                if d.get("done"):
                    self.usage.add(d.get("prompt_eval_count", 0), d.get("eval_count", 0))
                    if d.get("eval_duration"):
                        self.last_tps = d["eval_count"] / (d["eval_duration"] / 1e9)
        return "".join(parts)


@dataclass
class OpenRouterTranslator(_LlmTranslator):
    api_key: str
    model: str

    def _complete(self, system: str, user: str, expected_tokens: int = 0) -> str:
        if not self.api_key:
            raise TranslationError("OpenRouter API key is not set")
        # Anthropic models need an explicit cache breakpoint on the stable prefix; other providers cache automatically.
        system_msg = ({"role": "system", "content": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]}
                      if self.model.startswith("anthropic/") else {"role": "system", "content": system})
        body = {"model": self.model, "temperature": 0.2, "usage": {"include": True},
                "messages": [system_msg, {"role": "user", "content": user}]}
        headers = {"Authorization": f"Bearer {self.api_key}"}
        r = httpx.post("https://openrouter.ai/api/v1/chat/completions", timeout=TIMEOUT, headers=headers,
                       json={**body, "response_format": {"type": "json_object"}})
        if r.status_code == 400:  # the model does not support JSON mode: ask again in plain mode (the parser tolerates prose)
            r = httpx.post("https://openrouter.ai/api/v1/chat/completions", timeout=TIMEOUT, headers=headers, json=body)
        r.raise_for_status()
        data = r.json()
        u = data.get("usage") or {}
        self.usage.add(u.get("prompt_tokens"), u.get("completion_tokens"), (u.get("prompt_tokens_details") or {}).get("cached_tokens"),
                       u.get("cost"))
        return data["choices"][0]["message"]["content"]


@dataclass
class GeminiTranslator(_LlmTranslator):
    api_key: str
    model: str

    def _complete(self, system: str, user: str, expected_tokens: int = 0) -> str:
        if not self.api_key:
            raise TranslationError("Gemini API key is not set")
        r = httpx.post(f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent",
                       timeout=TIMEOUT, headers={"x-goog-api-key": self.api_key},  # header, not URL, so it is never logged
                       json={"systemInstruction": {"parts": [{"text": system}]},
                             "contents": [{"role": "user", "parts": [{"text": user}]}],
                             "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"}})
        r.raise_for_status()
        data = r.json()
        u = data.get("usageMetadata") or {}  # implicit caching reports the reused prefix in cachedContentTokenCount
        self.usage.add(u.get("promptTokenCount"), u.get("candidatesTokenCount"), u.get("cachedContentTokenCount"))
        return data["candidates"][0]["content"]["parts"][0]["text"]
