"""Process-level configuration (paths, bind address). User settings live in services/settings.py."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class AppConfig:
    data_dir: Path
    host: str = "127.0.0.1"
    port: int = 8765
    frontend_dist: Path | None = None

    @property
    def db_path(self) -> Path:
        return self.data_dir / "pardeh.db"

    @property
    def settings_path(self) -> Path:
        return self.data_dir / "settings.json"

    @property
    def secrets_path(self) -> Path:
        return self.data_dir / "secrets.json"

    @property
    def models_dir(self) -> Path:
        return self.data_dir / "models"

    @property
    def default_media_root(self) -> Path:
        return self.data_dir / "media"


def load_config() -> AppConfig:
    project = Path(__file__).resolve().parents[2]
    data_dir = Path(os.environ.get("PARDEH_DATA", project / "data")).resolve()
    dist = project / "frontend" / "dist"
    return AppConfig(
        data_dir=data_dir,
        host=os.environ.get("PARDEH_HOST", "127.0.0.1"),
        port=int(os.environ.get("PARDEH_PORT", "8765")),
        frontend_dist=dist if dist.is_dir() else None,
    )
