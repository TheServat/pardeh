"""Settings: read and write a safe allowlist. Secrets (API keys, Hub tokens, the access token) are never readable or writable here."""
from __future__ import annotations

from typing import Any

from pydantic import Field

from ...domain.errors import Invalid
from ..registry import Effect, Out, Scope, Strict, capability

# Everything not listed is out of reach: storage paths, cookies, the Ollama address (an arbitrary URL the engine would call),
# LAN access, and all secrets. Adding a key here is a security decision, not a convenience.
ALLOWED: tuple[str, ...] = (
    "ui_language", "default_sub_langs", "download_max_height", "max_concurrent_downloads",
    "stt_engine", "stt_model", "stt_device",
    "translation_provider", "translation_mode", "translate_sentence_batch", "translate_batch_size", "translate_glossary",
    "shorten_long_cues", "max_cps", "persian_digits", "polish_with_llm", "polish_provider",
    "ollama_model", "openrouter_model", "gemini_model", "summary_provider", "summary_lang", "summary_length", "summary_ollama_model",
    "subscription_check_hours",
)
SECRET_WORDS = ("key", "token", "secret", "password", "cookie")


CLOUD = ("openrouter", "gemini")  # providers that send subtitle text to a third party
PROVIDER_KEYS = {"translation_provider": ("translate",), "polish_provider": ("polish", "lookup"), "summary_provider": ("summary", "chapters")}


class SettingsOut(Out):
    settings: dict[str, Any]
    providers: dict[str, Any]
    effective: dict[str, Any] = {}  # task -> the provider and model that task really uses now (a per-task choice overrides the keys above)
    warnings: list[str] = []


def view(ctx, warnings: list[str] | None = None) -> dict[str, Any]:
    st = ctx.svc.settings.get()
    s = st.model_dump()
    effective = {t: {"provider": m.provider, "model": m.model} for t in ("translate", "polish", "summary", "chapters", "lookup")
                 for m in (st.model_for(t),)}
    return {"settings": {k: s[k] for k in ALLOWED}, "providers": providers_info(ctx), "effective": effective, "warnings": warnings or []}


def providers_info(ctx) -> dict[str, Any]:
    st = ctx.svc.settings
    sampling = ctx.svc.providers.get("mcp-sampling")
    return {"google": {"needs_key": False}, "builtin": {"needs_key": False}, "ollama": {"needs_key": False},
            "openrouter": {"needs_key": True, "key_configured": bool(st.secret("openrouter_api_key"))},
            "gemini": {"needs_key": True, "key_configured": bool(st.secret("gemini_api_key"))},
            "mcp-sampling": {"available_now": sampling is not None and sampling.unavailable_reason() is None,
                             "note": "the model of a connected agent that supports sampling"},
            "agent": {"note": "your own agent translates through the translate_* tools (translation only)"}}


@capability("settings_get", title="Read settings", scope=Scope.READ, effect=Effect.READ, output=SettingsOut)
def settings_get(ctx, a):
    """The settings an agent may see and change. API keys and tokens are never shown; only whether a provider's key is configured."""
    return view(ctx)


class SettingsUpdateArgs(Strict):
    changes: dict[str, Any] = Field(min_length=1, max_length=len(ALLOWED), description=f"Setting name to new value. Allowed: {', '.join(ALLOWED)}")


def _cloud_switch(ctx, a: SettingsUpdateArgs) -> str | None:
    """Switching a provider key to a cloud provider starts sending subtitle text to a third party: the user must agree."""
    cur = ctx.svc.settings.get()
    new = sorted({str(v) for k, v in a.changes.items() if k in PROVIDER_KEYS and v in CLOUD and getattr(cur, k) != v})
    if not new:
        return None
    return f"Send subtitle text to a cloud provider ({', '.join(new)}) for translation, polishing or summaries"


@capability("settings_update", title="Change settings", scope=Scope.SETTINGS, effect=Effect.WRITE, input=SettingsUpdateArgs, output=SettingsOut, idempotent=True,
            confirm=_cloud_switch)
def settings_update(ctx, a: SettingsUpdateArgs):
    """Change allowlisted settings (validated like the app does). Anything else, and every secret, is refused.
    Switching translation, polish or summary to a cloud provider needs the user's confirmation. The answer's `effective`
    lists the provider each task really uses; a per-task model chosen in the app overrides these keys (see `warnings`)."""
    bad = [k for k in a.changes if k not in ALLOWED]
    if bad:
        hint = " (secrets cannot be set through MCP)" if any(w in k.lower() for k in bad for w in SECRET_WORDS) else ""
        raise Invalid(f"Not allowed through MCP: {', '.join(sorted(bad))}{hint}")
    try:
        ctx.svc.settings.update(a.changes)
    except ValueError as e:
        raise Invalid(str(e)[:300]) from e
    st = ctx.svc.settings.get()
    warnings = [f"{key} is overridden for '{task}' by a per-task model ({st.task_models[task].provider}); change it in Settings > Models"
                for key, tasks in PROVIDER_KEYS.items() if key in a.changes for task in tasks
                if task in st.task_models and st.task_models[task].provider != a.changes[key]]
    return view(ctx, warnings)
