"""Process-level configuration (paths, bind address). User settings live in services/settings.py."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .runtime import bundle_dir, env, is_frozen, resolve_data_dir


@dataclass(frozen=True)
class AppConfig:
    data_dir: Path
    host: str = "127.0.0.1"
    port: int = 8765
    frontend_dist: Path | None = None
    preferred_port: int = 0  # desktop shell: the stable loopback port it tried first (0 = unknown); differs from `port` after a fallback
    launch_token: str = ""  # desktop shell: when set, even loopback requests must carry it (see api/app.py guard)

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
    if is_frozen():
        data_dir = Path(env("DATA") or resolve_data_dir()).resolve()
        dist = bundle_dir() / "frontend_dist"
    else:
        data_dir = Path(env("DATA") or project / "data").resolve()
        dist = project / "frontend" / "dist"
    return AppConfig(
        data_dir=data_dir,
        host=env("HOST", "127.0.0.1"),
        port=int(env("PORT", "8765")),
        preferred_port=int(env("PORT_PREFERRED", "0") or 0),
        frontend_dist=dist if dist.is_dir() else None,
        launch_token=env("TOKEN"),
    )
