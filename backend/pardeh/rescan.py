"""CLI: `python -m pardeh.rescan` rebuilds the library from the storage root (offline)."""
from .adapters.db import Database
from .config import load_config
from .services.library import Library
from .services.rescan import rescan
from .services.settings import SettingsStore

if __name__ == "__main__":
    cfg = load_config()
    store = SettingsStore(cfg)
    print(rescan(Library(Database(cfg.db_path), store)))
