"""Resolve "which LLM does this task use" (settings + secrets) into a ready client."""
from __future__ import annotations

from ..adapters.llm import LlmClient, LlmError, create_llm
from ..domain.errors import Invalid
from .extra_providers import ExtraProviders
from .settings import SettingsStore, TaskModel

KEY_OF = {"openrouter": "openrouter_api_key", "gemini": "gemini_api_key"}


class LlmFactory:
    def __init__(self, settings: SettingsStore, providers: ExtraProviders | None = None) -> None:
        self.settings = settings
        self.providers = providers or ExtraProviders()

    def resolve(self, task: str, provider: str | None = None) -> TaskModel:
        """Task entry from the settings; an explicit `provider` (per request) swaps in that provider's own model."""
        s = self.settings.get()
        tm = s.model_for(task)
        if provider and provider != tm.provider:
            if provider not in ("ollama", "openrouter", "gemini", "mcp-sampling"):
                raise Invalid("Unsupported provider")
            tm = TaskModel(provider=provider, model=s.legacy_model(provider, task in ("summary", "chapters")))
        if tm.provider == "google":
            raise Invalid("Google Translate cannot be used for this task")
        return tm

    def ensure_ready(self, task: str, provider: str | None = None) -> TaskModel:
        """Cheap pre-flight so a missing API key fails at submit time instead of inside a job."""
        tm = self.resolve(task, provider)
        self.providers.preflight(tm.provider)
        key = KEY_OF.get(tm.provider)
        if key and not self.settings.secret(key):
            raise LlmError("llm_missing_key", f"The {tm.provider} API key is not set")
        return tm

    def for_task(self, task: str, provider: str | None = None) -> LlmClient:
        tm = self.resolve(task, provider)
        s = self.settings.get()
        if tm.provider not in KEY_OF and tm.provider != "ollama":
            return self.providers.require(tm.provider).llm(tm.model)
        return create_llm(tm.provider, tm.model, ollama_url=s.ollama_url, num_ctx=s.ollama_num_ctx,
                          api_key=self.settings.secret(KEY_OF.get(tm.provider, "")) if tm.provider in KEY_OF else "")
