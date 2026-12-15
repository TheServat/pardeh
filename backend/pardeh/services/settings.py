"""User settings (JSON file) and secrets (separate git-ignored file, never logged)."""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any, Callable, Literal

from pydantic import BaseModel, Field, field_validator

from ..adapters.atomic import read_text_retry
from ..adapters.privatefile import write_private
from ..config import AppConfig
from ..domain.errors import Unavailable

SECRET_KEYS = ("openrouter_api_key", "gemini_api_key")  # entered by the user; shown masked
INTERNAL_SECRET_KEYS = ("hub_token",)  # written by the app itself; never accepted from or returned to the API
TASKS = ("translate", "polish", "summary", "chapters", "lookup")  # tasks that can use their own provider + model
LLM_PROVIDERS = ("ollama", "openrouter", "gemini", "mcp-sampling")  # mcp-sampling: the model of a connected MCP client (services/extra_providers.py)


class TaskModel(BaseModel):
    provider: Literal["google", "builtin", "ollama", "openrouter", "gemini", "mcp-sampling", "agent"]  # agent: translation only
    model: str = Field("", max_length=200)  # empty = the provider's default model from the legacy fields


class Settings(BaseModel):
    ui_language: Literal["fa", "en"] = "fa"
    storage_root: str = ""  # the DOWNLOAD folder: new downloads and generated files go here. Empty = <data>/media
    # Extra library folders that are scanned (never written to). Together with storage_root they form the library folder list
    # (services/folders.py owns validation). Existing installs need no migration: their single folder is simply the download folder.
    library_folders: list[str] = Field([], max_length=16)
    library_rev: int = 0  # bumped by every folder-list save; a save made from an older list is refused (see LibraryFolders.save)
    default_sub_langs: list[Literal["fa", "en"]] = ["fa", "en"]
    download_max_height: int = Field(720, ge=144, le=4320)
    cookies_from_browser: Literal["", "firefox", "chrome", "edge", "brave"] = ""  # for YouTube bot checks
    cookies_file: str = ""  # Netscape cookies.txt exported by the user
    max_concurrent_downloads: int = Field(2, ge=1, le=6)
    stt_engine: Literal["faster-whisper", "parakeet"] = "faster-whisper"
    stt_model: str = "auto"  # "auto" or a catalogue id (services/localmodels/catalog.py); models are installed from Settings > Models
    stt_device: Literal["auto", "cuda", "cpu"] = "auto"
    stt_compute_type: str = "int8"
    translation_provider: Literal["google", "builtin", "ollama", "openrouter", "gemini", "mcp-sampling", "agent"] = "google"  # fast; Ollama is slow on 4 GB GPUs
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
    polish_provider: Literal["ollama", "openrouter", "gemini", "mcp-sampling"] = "gemini"
    openrouter_model: str = "google/gemma-3-27b-it:free"
    gemini_model: str = "gemini-2.5-flash"
    translate_batch_size: int = Field(10, ge=1, le=80)
    summary_provider: Literal["ollama", "openrouter", "gemini", "mcp-sampling"] = "gemini"
    summary_lang: Literal["fa", "en"] = "fa"
    summary_length: Literal["short", "detailed"] = "short"
    summary_ollama_model: str = ""  # empty = ollama_model (a translation-only model summarises poorly)
    subscription_check_hours: float = Field(6.0, ge=0.25, le=168)
    lan_access: bool = False  # open the LAN listener on the next start; every remote request then needs the access token
    lan_port: int = Field(47865, ge=1024, le=65535)  # stable port of the LAN listener (a free one is used when it is taken)
    # Pisheyar Hub (services/hub). Consent switches; the account itself is the sign-in state, not a setting.
    hub_sync: bool = True  # sync my data between my devices (needs an account)
    share_subtitles: bool = True  # share what I generate with the community, except videos marked private
    hub_community: bool = True  # look up community subtitles for YouTube videos
    # Desktop updates: a found update is downloaded in the background; installing is always the user's choice.
    auto_update: bool = True
    # Pronunciation through the system voices (voice ids are per computer; an unknown id falls back to the default voice).
    tts_voice: str = Field("", max_length=300)  # empty = the system default English voice
    tts_rate: float = Field(1.0, ge=0.5, le=2.0)
    tts_accent: Literal["", "us", "gb"] = ""  # preferred English variant when no explicit voice is chosen
    tts_pause_video: bool = False  # pause the video while a word or line is spoken
    # Per-task provider + model. Tasks without an entry derive theirs from the legacy fields above (see model_for).
    task_models: dict[str, TaskModel] = {}

    @field_validator("stt_model")
    @classmethod
    def _stt_model(cls, v: str) -> str:
        # The old default was a name, not a choice: it now means "automatic" (Persian-aware). Pin a model by its catalogue id.
        return "auto" if v in ("", "large-v3-turbo") else v

    @field_validator("task_models")
    @classmethod
    def _known_tasks(cls, v: dict[str, TaskModel]) -> dict[str, TaskModel]:
        for task, tm in v.items():
            if task not in TASKS:
                raise ValueError(f"Unknown task: {task}")
            if task != "translate" and tm.provider not in LLM_PROVIDERS:
                raise ValueError(f"{task} needs an LLM provider")
            if tm.provider == "agent" and task != "translate":
                raise ValueError("The agent provider only translates")
        return v

    def effective_mode(self) -> str:
        """The translation mode, resolving "auto" from the provider so existing settings behave as before."""
        provider = self.model_for("translate").provider
        if provider == "builtin" and self.translation_mode != "google":
            return "local"  # the offline model translates plain lines (no JSON, glossary or fix passes)
        if self.translation_mode != "auto":
            return self.translation_mode
        return {"google": "google", "ollama": "local"}.get(provider, "llm")

    def with_translate_provider(self, provider: str) -> "Settings":
        """A copy that translates with `provider` (a per-request choice; nothing is saved)."""
        tasks = {**self.task_models, "translate": TaskModel(provider=provider, model=self.task_models["translate"].model
                                                            if "translate" in self.task_models and self.task_models["translate"].provider == provider else "")}
        return self.model_copy(update={"translation_provider": provider, "task_models": tasks})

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
        self.listeners: list[Callable[[set[str]], None]] = []  # called with the names of settings that changed

    def get(self) -> Settings:
        try:
            return Settings(**json.loads(read_text_retry(self._cfg.settings_path)))
        except (OSError, ValueError):
            return Settings()

    def _get_for_write(self) -> Settings:
        """The current settings for a read-modify-write. A missing or corrupt file means defaults, but an unreadable one
        (a lock that outlasted the retries) must fail the write: saving defaults over it would erase the user's settings."""
        try:
            return Settings(**json.loads(read_text_retry(self._cfg.settings_path)))
        except (FileNotFoundError, ValueError):
            return Settings()
        except OSError as e:
            raise Unavailable("settings_unreadable") from e

    def update(self, patch: dict[str, Any], notify: bool = True, check: Callable[[Settings], None] | None = None) -> Settings:
        """Atomic read-modify-write. `check` runs inside the lock on the current settings and may raise to refuse the write
        (compare-and-set for callers that edit a list from a stale copy)."""
        with self._lock:
            current = self._get_for_write()
            if check is not None:
                check(current)
            old = current.model_dump()
            new = Settings(**{**old, **patch})  # validates
            self._write(self._cfg.settings_path, new.model_dump())
        changed = {k for k, v in new.model_dump().items() if old.get(k) != v}
        if notify and changed:
            for fn in self.listeners:
                fn(changed)
        return new

    def model_for(self, task: str) -> TaskModel:
        """Single entry point for "which provider and model does this task use" (other modules call this)."""
        return self.get().model_for(task)

    def download_path(self) -> Path:
        """The download folder as configured, without touching the disk (safe for status screens)."""
        s = self.get().storage_root.strip()
        return Path(s) if s else self._cfg.default_media_root

    def storage_root(self) -> Path:
        """The download folder, created when missing. A folder that cannot be created (unplugged drive) is a clear 503, not a crash."""
        root = self.download_path()
        try:
            root.mkdir(parents=True, exist_ok=True)
            return root.resolve()
        except OSError as e:
            raise Unavailable(f"storage_unavailable:{root}") from e

    def library_roots(self) -> list[Path]:
        """Download folder first, then the scan folders, de-duplicated; no disk access (a folder may be unavailable)."""
        s = self.get()
        seen: dict[str, Path] = {}
        for raw in [str(self.download_path()), *s.library_folders]:
            p = Path(raw)
            seen.setdefault(os.path.normcase(os.path.normpath(p)), p)
        return list(seen.values())

    # ---- secrets -------------------------------------------------------
    def _secrets(self) -> dict[str, str]:
        try:
            return json.loads(read_text_retry(self._cfg.secrets_path))
        except (OSError, ValueError):
            return {}

    def secret(self, key: str) -> str:
        return self._secrets().get(key, "")

    def set_secret(self, key: str, value: str) -> None:
        if key not in SECRET_KEYS + INTERNAL_SECRET_KEYS:
            raise KeyError(key)
        with self._lock:
            try:
                data = json.loads(read_text_retry(self._cfg.secrets_path))
            except (FileNotFoundError, ValueError):
                data = {}
            except OSError as e:  # unreadable, not absent: rewriting from {} would drop the other secrets
                raise Unavailable("secrets_unreadable") from e
            if value:
                data[key] = value
            else:
                data.pop(key, None)
            write_private(self._cfg.secrets_path, json.dumps(data, indent=2, ensure_ascii=False))  # 0600, atomic

    def masked_secrets(self) -> dict[str, str]:
        """Only reveals whether a key is set plus its last 4 characters."""
        s = self._secrets()
        return {k: ("•••• " + s[k][-4:] if len(s.get(k, "")) > 8 else ("set" if s.get(k) else "")) for k in SECRET_KEYS}

    @staticmethod
    def _write(path: Path, data: dict) -> None:
        write_private(path, json.dumps(data, indent=2, ensure_ascii=False))  # 0600 from creation, atomic, Windows ACL
