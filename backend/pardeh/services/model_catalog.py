"""Model lists per provider for the settings dropdowns, with prices, recommendations and cost estimates.

OpenRouter's public catalogue is cached 6 h in memory and on disk; when it cannot be fetched the stale copy is
served, and without any copy a built-in fallback list. Every network call has a short timeout and is single-flight.
"""
from __future__ import annotations

import json
import logging
import threading
import time
from pathlib import Path
from typing import Any, Callable

import httpx

from ..config import AppConfig
from .settings import SettingsStore

log = logging.getLogger("pardeh.models")
TTL = 6 * 3600.0
OPENROUTER_URL = "https://openrouter.ai/api/v1/models"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models"

# Recommended models per task, best first: (id, role, reason shown in the UI). Revise here, nowhere else.
# Prices (USD per 1M tokens in/out) were taken from the live OpenRouter catalogue.
RECOMMENDED: dict[str, list[tuple[str, str, str]]] = {
    "translate": [
        ("anthropic/claude-haiku-5.5", "recommended", "بهترین ارزش: حالت «مدل زبانی» با واژه‌نامه و بافت؛ ترجمهٔ روان و دقیق، کش پرامپت و حدود ۰٫۰۰۸ دلار برای ۳۰ دقیقه (۰٫۱۰ / ۰٫۵۰ دلار)"),
        ("google/gemini-3.5-flash-lite", "alternative", "جایگزین ارزان و سریع از گوگل (۰٫۳۰ / ۲٫۵۰ دلار)"),
        ("google/gemma-4-31b-it:free", "free", "رایگان؛ کیفیت مناسب ولی با محدودیت نرخ"),
    ],
    "summary": [
        ("google/gemini-3.8-flash", "recommended", "زمینهٔ بلند و خلاصه‌نویسی خوب برای ویدیوهای طولانی (۰٫۸۲۵ / ۴٫۱۲۵ دلار)"),
        ("anthropic/claude-sonnet-5.5", "premium", "بهترین کیفیت نوشتار، گران‌تر (۲ / ۱۰ دلار)"),
        ("anthropic/claude-haiku-5.5", "budget", "ارزان و کافی برای خلاصهٔ کوتاه"),
    ],
    "chapters": [
        ("anthropic/claude-haiku-5.5", "recommended", "خروجی ساختاریافتهٔ مطمئن (JSON) با هزینهٔ کم"),
        ("deepseek/deepseek-v4.1-flash", "budget", "بسیار ارزان (۰٫۱۴ / ۰٫۴۲ دلار)"),
    ],
    "lookup": [
        ("anthropic/claude-haiku-5.5", "recommended", "پاسخ سریع و دقیق برای معنی واژه"),
        ("z-ai/glm-5.3-flash", "budget", "ارزان‌ترین گزینه (۰٫۰۷۴ / ۰٫۲۴ دلار)"),
    ],
}
# The "google+llm-fix" mode: Google drafts, the LLM rewrites only flagged sentences, so even the best model costs a fraction of a cent.
RECOMMENDED["polish"] = [
    ("anthropic/claude-haiku-5.5", "recommended", "ارزان‌ترین ارتقا: فقط جمله‌های مشکوکِ پیش‌نویس گوگل اصلاح می‌شوند (حدود ۰٫۰۰۱ دلار برای ۳۰ دقیقه)"),
    ("google/gemini-3.5-flash-lite", "alternative", "جایگزین ارزان و سریع (۰٫۳۰ / ۲٫۵۰ دلار)"),
    ("google/gemma-4-31b-it:free", "free", "رایگان؛ کیفیت مناسب ولی با محدودیت نرخ"),
]

# Tokens for a 30-minute video (a transcript is about 7k tokens). Output differs per task. lookup is per word: no estimate.
# translate = "llm" mode: glossary pass (7k in, 1k out) + sentence batches (7k text + ~1k context + the cached prefix re-read; ~12k out
# with the JSON ids). polish = "google+llm-fix": about 15% of the sentences are flagged and rewritten.
TOKENS_30MIN: dict[str, tuple[int, int] | None] = {
    "translate": (15000, 13000), "polish": (2500, 2000), "summary": (7000, 3000), "chapters": (7000, 1000), "lookup": None,
}

# (id, name, ctx, price_in, price_out): used only when the live catalogue was never reachable.
FALLBACK = [
    ("anthropic/claude-haiku-5.5", "Claude Haiku 5.5", 200000, 0.10, 0.50),
    ("google/gemini-3.5-flash-lite", "Gemini 3.5 Flash Lite", 1000000, 0.30, 2.50),
    ("google/gemini-3.8-flash", "Gemini 3.8 Flash", 1000000, 0.825, 4.125),
    ("anthropic/claude-sonnet-5.5", "Claude Sonnet 5.5", 200000, 2.0, 10.0),
    ("deepseek/deepseek-v4.1-flash", "DeepSeek V4.1 Flash", 128000, 0.14, 0.42),
    ("z-ai/glm-5.3-flash", "GLM 5.3 Flash", 128000, 0.074, 0.24),
    ("google/gemma-4-31b-it:free", "Gemma 4 31B (free)", 131072, 0.0, 0.0),
]
GEMINI_STATIC = [("gemini-2.5-flash", "Gemini 2.5 Flash", 1048576), ("gemini-2.5-flash-lite", "Gemini 2.5 Flash Lite", 1048576),
                 ("gemini-2.5-pro", "Gemini 2.5 Pro", 1048576)]


def static_price(model_id: str) -> tuple[float, float] | None:
    """Built-in (input, output) USD per 1M tokens, for the cost shown after a job when the provider did not report one."""
    return next(((pi, po) for i, _, _, pi, po in FALLBACK if i == model_id), None)


def estimate_cost(task: str, price_in: float | None, price_out: float | None) -> float | None:
    """USD for one 30-minute video, from prices per 1M tokens. None when unknown or not per-video."""
    tokens = TOKENS_30MIN.get(task)
    if tokens is None or price_in is None or price_out is None:
        return None
    return round(tokens[0] / 1e6 * price_in + tokens[1] / 1e6 * price_out, 6)


def model_item(id_: str, name: str, ctx: int | None, price_in: float | None, price_out: float | None, free: bool | None = None) -> dict[str, Any]:
    return {"id": id_, "name": name, "ctx": ctx, "price_in": price_in, "price_out": price_out,
            "free": bool(free) if free is not None else (price_in == 0 and price_out == 0)}


def parse_openrouter(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Text-output models only; prices converted from USD per token to USD per 1M tokens."""
    out = []
    for m in payload.get("data", []):
        try:
            arch = m.get("architecture") or {}
            outputs = arch.get("output_modalities") or [str(arch.get("modality", "")).split("->")[-1] or "text"]
            if set(outputs) != {"text"}:
                continue
            pr = m.get("pricing") or {}
            p_in, p_out = float(pr.get("prompt", "nan")) * 1e6, float(pr.get("completion", "nan")) * 1e6
            if p_in < 0 or p_out < 0 or p_in != p_in or p_out != p_out:  # routers use -1; missing prices are NaN
                continue
            out.append(model_item(m["id"], m.get("name") or m["id"], m.get("context_length"), round(p_in, 4), round(p_out, 4),
                                  m["id"].endswith(":free") or (p_in == 0 and p_out == 0)))
        except (KeyError, TypeError, ValueError):
            continue
    return out


class ModelCatalog:
    def __init__(self, cfg: AppConfig, settings: SettingsStore, client: Any = httpx, clock: Callable[[], float] = time.time) -> None:
        self.settings, self._http, self._clock = settings, client, clock
        self._disk: Path = cfg.data_dir / "models_openrouter.json"
        self._mem: tuple[float, list[dict[str, Any]]] | None = None
        self._lock = threading.Lock()

    # ---- providers ---------------------------------------------------------------
    def openrouter(self) -> tuple[list[dict[str, Any]], str]:
        """(models, source) where source is live | cache | stale | fallback. Single flight under the lock."""
        with self._lock:
            now = self._clock()
            cached = self._mem or self._read_disk()
            if cached and now - cached[0] < TTL:
                return cached[1], "cache"
            try:
                r = self._http.get(OPENROUTER_URL, timeout=httpx.Timeout(10.0, connect=5.0))
                r.raise_for_status()
                models = parse_openrouter(r.json())
                if not models:
                    raise ValueError("empty catalogue")
                self._mem = (now, models)
                self._write_disk(now, models)
                return models, "live"
            except (httpx.HTTPError, ValueError) as e:
                log.warning("openrouter catalogue unavailable: %s", type(e).__name__)
                if cached:
                    return cached[1], "stale"
                return [model_item(*f) for f in FALLBACK], "fallback"

    def ollama(self) -> list[dict[str, Any]]:
        try:
            r = self._http.get(f"{self.settings.get().ollama_url.rstrip('/')}/api/tags", timeout=3)
            return [model_item(m["name"], m["name"], None, 0.0, 0.0, True) for m in r.json().get("models", [])]
        except (httpx.HTTPError, ValueError, KeyError):
            return []

    def gemini(self) -> tuple[list[dict[str, Any]], str]:
        key = self.settings.secret("gemini_api_key")
        if key:
            try:
                r = self._http.get(GEMINI_URL, params={"pageSize": 200}, headers={"x-goog-api-key": key}, timeout=httpx.Timeout(10.0, connect=5.0))
                r.raise_for_status()
                out = [model_item(m["name"].removeprefix("models/"), m.get("displayName") or m["name"], m.get("inputTokenLimit"), None, None, False)
                       for m in r.json().get("models", []) if "generateContent" in m.get("supportedGenerationMethods", [])]
                if out:
                    return out, "live"
            except (httpx.HTTPError, ValueError, KeyError) as e:
                log.warning("gemini model list unavailable: %s", type(e).__name__)
        return [model_item(i, n, c, None, None, False) for i, n, c in GEMINI_STATIC], "fallback"

    # ---- public ------------------------------------------------------------------
    def list(self, provider: str, task: str | None = None) -> dict[str, Any]:
        if provider == "openrouter":
            models, source = self.openrouter()
        elif provider == "ollama":
            models, source = self.ollama(), "live"
        elif provider == "gemini":
            models, source = self.gemini()
        else:
            raise ValueError(provider)
        models = [dict(m) for m in models]
        recs = RECOMMENDED.get(task or "", []) if provider == "openrouter" else []
        have = {m["id"] for m in models}
        by_id = {rid: (role, reason) for rid, role, reason in recs}
        for m in models:
            m["cost_30min"] = estimate_cost(task, m["price_in"], m["price_out"]) if task else None
            role, reason = by_id.get(m["id"], (None, ""))
            m["role"], m["reason"] = role, reason
        return {"provider": provider, "task": task, "source": source, "models": models,
                "recommendation": self.recommend(task, have) if recs else None}

    @staticmethod
    def recommend(task: str | None, available: set[str]) -> dict[str, Any] | None:
        """The first recommended id that exists in the live list; the unavailable ones are reported with the next suggestion."""
        recs = RECOMMENDED.get(task or "", [])
        if not recs:
            return None
        missing = [rid for rid, _, _ in recs if rid not in available]
        pick = next(((rid, role, reason) for rid, role, reason in recs if rid in available), None)
        return {"id": pick[0] if pick else None, "reason": pick[2] if pick else "", "unavailable": missing,
                "top_available": recs[0][0] in available}

    # ---- disk cache --------------------------------------------------------------
    def _read_disk(self) -> tuple[float, list[dict[str, Any]]] | None:
        try:
            d = json.loads(self._disk.read_text("utf-8"))
            return float(d["fetched_at"]), list(d["models"])
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def _write_disk(self, at: float, models: list[dict[str, Any]]) -> None:
        try:
            tmp = self._disk.with_suffix(".tmp")
            tmp.write_text(json.dumps({"fetched_at": at, "models": models}), "utf-8")
            tmp.replace(self._disk)
        except OSError:
            pass
