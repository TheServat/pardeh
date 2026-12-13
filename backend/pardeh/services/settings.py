"""User settings (JSON file) and secrets (separate git-ignored file, never logged)."""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from ..config import AppConfig

SECRET_KEYS = ("openrouter_api_key", "gemini_api_key")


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
    polish_provider: Literal["ollama", "openrouter", "gemini"] = "gemini"
    openrouter_model: str = "google/gemma-3-27b-it:free"
    gemini_model: str = "gemini-2.5-flash"
    translate_batch_size: int = Field(10, ge=1, le=80)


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
