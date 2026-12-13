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
    """Unofficial, free Google Translate endpoint via deep-translator (rate limited)."""

    def translate(self, lines, before, after, src, dst):
        from deep_translator import GoogleTranslator as G
        try:
            out = G(source=src, target=dst).translate_batch([l.replace("\n", " ") for l in lines])
        except Exception as e:  # deep-translator raises many types
            raise TranslationError(f"Google Translate failed: {e}") from e
        return [o or "" for o in out]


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
