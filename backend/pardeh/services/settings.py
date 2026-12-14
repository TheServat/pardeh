"""User settings (JSON file) and secrets (separate git-ignored file, never logged)."""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from ..config import AppConfig

SECRET_KEYS = ("openrouter_api_key", "gemini_api_key")
TASKS = ("translate", "polish", "summary", "chapters", "lookup")  # tasks that can use their own provider + model
LLM_PROVIDERS = ("ollama", "openrouter", "gemini")


class TaskModel(BaseModel):
    provider: Literal["google", "ollama", "openrouter", "gemini"]
    model: str = Field("", max_length=200)  # empty = the provider's default model from the legacy fields


class Settings(BaseModel):
    ui_language: Literal["fa", "en"] = "fa"
    storage_root: str = ""  # empty = <data>/media
    default_sub_langs: list[Literal["fa", "en"]] = ["fa", "en"]
    download_max_height: int = Field(720, ge=144, le=4320)
    cookies_from_browser: Literal["", "firefox", "chrome", "edge", "brave"] = ""  # for YouTube bot checks
    cookies_file: str = ""  # Netscape cookies.txt exported by the user
    max_concurrent_downloads: int = Field(2, ge=1, le=6)
    stt_engine: Literal["faster-whisper", "parakeet"] = "faster-whisper"
    stt_model: str = "large-v3-turbo"
    stt_device: Literal["auto", "cuda", "cpu"] = "auto"
    stt_compute_type: str = "int8"
    translation_provider: Literal["google", "ollama", "openrouter", "gemini"] = "google"  # fast; Ollama is slow on 4 GB GPUs
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "translategemma"
    ollama_num_ctx: int = Field(4096, ge=1024, le=32768)
    polish_with_llm: bool = False  # optional second pass after the Google pass
    # How a translation job works. "auto" keeps the old behaviour per provider (google -> google, ollama -> local, others -> llm).
    translation_mode: Literal["auto", "google", "google+llm-fix", "llm", "local"] = "auto"
    translate_sentence_batch: int = Field(40, ge=5, le=100)  # sentences per LLM request in the "llm" mode
    translate_glossary: bool = True  # one cheap glossary pass over the transcript in the "llm" mode
    shorten_long_cues: bool = True  # shorten cues above max_cps with a cheap pass (LLM modes only)
    max_cps: float = Field(17.0, ge=8, le=30)
    persian_digits: Literal["keep", "persian", "latin"] = "keep"  # digit script of the translated text
    polish_provider: Literal["ollama", "openrouter", "gemini"] = "gemini"
    openrouter_model: str = "google/gemma-3-27b-it:free"
    gemini_model: str = "gemini-2.5-flash"
    translate_batch_size: int = Field(10, ge=1, le=80)
    summary_provider: Literal["ollama", "openrouter", "gemini"] = "gemini"
    summary_lang: Literal["fa", "en"] = "fa"
    summary_length: Literal["short", "detailed"] = "short"
    summary_ollama_model: str = ""  # empty = ollama_model (a translation-only model summarises poorly)
    subscription_check_hours: float = Field(6.0, ge=0.25, le=168)
    lan_access: bool = False  # bind 0.0.0.0 on the next start; every remote request then needs the access token
    # Per-task provider + model. Tasks without an entry derive theirs from the legacy fields above (see model_for).
    task_models: dict[str, TaskModel] = {}

    @field_validator("task_models")
    @classmethod
    def _known_tasks(cls, v: dict[str, TaskModel]) -> dict[str, TaskModel]:
        for task, tm in v.items():
            if task not in TASKS:
                raise ValueError(f"Unknown task: {task}")
            if task != "translate" and tm.provider not in LLM_PROVIDERS:
                raise ValueError(f"{task} needs an LLM provider")
        return v

    def effective_mode(self) -> str:
        """The translation mode, resolving "auto" from the provider so existing settings behave as before."""
        if self.translation_mode != "auto":
            return self.translation_mode
        return {"google": "google", "ollama": "local"}.get(self.model_for("translate").provider, "llm")

    def legacy_model(self, provider: str, summary: bool = False) -> str:
        """The single model name the old settings kept per provider."""
        if provider == "ollama":
            return (self.summary_ollama_model if summary else "") or self.ollama_model
        return {"openrouter": self.openrouter_model, "gemini": self.gemini_model}.get(provider, "")

    def model_for(self, task: str) -> TaskModel:
        """Provider and model for a task: its own entry, else the old single-model settings carried forward."""
        if task not in TASKS:
            raise KeyError(task)
        own = self.task_models.get(task)
        if own is not None:
            return TaskModel(provider=own.provider, model=own.model or self.legacy_model(own.provider, task in ("summary", "chapters")))
        if task == "translate":
            return TaskModel(provider=self.translation_provider, model=self.legacy_model(self.translation_provider))
        if task in ("summary", "chapters"):
            return TaskModel(provider=self.summary_provider, model=self.legacy_model(self.summary_provider, True))
        return TaskModel(provider=self.polish_provider, model=self.legacy_model(self.polish_provider))  # polish, lookup


class SettingsStore:
    def __init__(self, cfg: AppConfig) -> None:
        self._cfg = cfg
        self._lock = threading.Lock()

    def get(self) -> Settings:
        try:
            return Settings(**json.loads(self._cfg.settings_path.read_text("utf-8")))
        except (OSError, ValueError):
            return Settings()

    def update(self, patch: dict[str, Any]) -> Settings:
        with self._lock:
            merged = {**self.get().model_dump(), **patch}
            new = Settings(**merged)  # validates
            self._write(self._cfg.settings_path, new.model_dump())
            return new

    def model_for(self, task: str) -> TaskModel:
        """Single entry point for "which provider and model does this task use" (other modules call this)."""
        return self.get().model_for(task)

    def storage_root(self) -> Path:
        s = self.get().storage_root.strip()
        root = Path(s) if s else self._cfg.default_media_root
        root.mkdir(parents=True, exist_ok=True)
        return root.resolve()

    # ---- secrets -------------------------------------------------------
    def _secrets(self) -> dict[str, str]:
        try:
            return json.loads(self._cfg.secrets_path.read_text("utf-8"))
        except (OSError, ValueError):
            return {}

    def secret(self, key: str) -> str:
        return self._secrets().get(key, "")

    def set_secret(self, key: str, value: str) -> None:
        if key not in SECRET_KEYS:
            raise KeyError(key)
        with self._lock:
            data = self._secrets()
            if value:
                data[key] = value
            else:
                data.pop(key, None)
            self._write(self._cfg.secrets_path, data)

    def masked_secrets(self) -> dict[str, str]:
        """Only reveals whether a key is set plus its last 4 characters."""
        s = self._secrets()
        return {k: ("•••• " + s[k][-4:] if len(s.get(k, "")) > 8 else ("set" if s.get(k) else "")) for k in SECRET_KEYS}

    @staticmethod
    def _write(path: Path, data: dict) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), "utf-8")
        os.replace(tmp, path)  # atomic
