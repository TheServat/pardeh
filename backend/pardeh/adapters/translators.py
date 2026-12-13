"""Translation providers behind one interface. Keys are never logged."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Protocol

import httpx

TIMEOUT = httpx.Timeout(120.0, connect=10.0)
LANG_NAMES = {"en": "English", "fa": "Persian (Farsi)"}


class TranslationError(RuntimeError):
    pass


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

    def translate(self, lines, before, after, src, dst):
        flat = [" ".join(l.split()) for l in lines]
        try:  # one request per batch (not per cue) to stay under the endpoint's rate limit
            r = httpx.post(self.URL, params={"client": "gtx", "sl": src, "tl": dst, "dt": "t"},
                           data={"q": "\n".join(flat)}, timeout=httpx.Timeout(30.0, connect=10.0),
                           headers={"User-Agent": "Mozilla/5.0"})
            if r.status_code == 429:
                raise TranslationError("Google Translate rate limit reached; wait a while or use another provider")
            r.raise_for_status()
            text = "".join(seg[0] for seg in r.json()[0] if seg and seg[0])
        except httpx.HTTPError as e:
            raise TranslationError(f"Google Translate failed: {type(e).__name__}") from e
        except (ValueError, IndexError, TypeError) as e:
            raise TranslationError("Unexpected Google Translate response") from e
        return [x.strip() for x in text.split("\n")]


class _LlmTranslator:
    def _complete(self, system: str, user: str) -> str: ...

    def translate(self, lines, before, after, src, dst):
        system, user = build_prompt(lines, before, after, src, dst)
        try:
            return parse_translations(self._complete(system, user))
        except httpx.HTTPError as e:
            raise TranslationError(f"{type(self).__name__} request failed: {type(e).__name__}") from e


@dataclass
class OllamaTranslator(_LlmTranslator):
    url: str
    model: str

    def _complete(self, system: str, user: str) -> str:
        r = httpx.post(f"{self.url.rstrip('/')}/api/chat", timeout=TIMEOUT, json={
            "model": self.model, "stream": False, "format": "json", "options": {"temperature": 0.2},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
        if r.status_code == 404:
            raise TranslationError(f"Ollama model '{self.model}' is not installed (ollama pull {self.model})")
        r.raise_for_status()
        return r.json()["message"]["content"]


@dataclass
class OpenRouterTranslator(_LlmTranslator):
    api_key: str
    model: str

    def _complete(self, system: str, user: str) -> str:
        if not self.api_key:
            raise TranslationError("OpenRouter API key is not set")
        r = httpx.post("https://openrouter.ai/api/v1/chat/completions", timeout=TIMEOUT,
                       headers={"Authorization": f"Bearer {self.api_key}"},
                       json={"model": self.model, "temperature": 0.2,
                             "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]


@dataclass
class GeminiTranslator(_LlmTranslator):
    api_key: str
    model: str

    def _complete(self, system: str, user: str) -> str:
        if not self.api_key:
            raise TranslationError("Gemini API key is not set")
        r = httpx.post(f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent",
                       timeout=TIMEOUT, headers={"x-goog-api-key": self.api_key},  # header, not URL, so it is never logged
                       json={"systemInstruction": {"parts": [{"text": system}]},
                             "contents": [{"role": "user", "parts": [{"text": user}]}],
                             "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"}})
        r.raise_for_status()
        return r.json()["candidates"][0]["content"]["parts"][0]["text"]
