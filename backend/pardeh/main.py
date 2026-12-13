"""Entry point: `python -m pardeh.main`."""
import logging
import os
from dataclasses import replace

import uvicorn

from .config import load_config
from .services.settings import SettingsStore
from .api.app import create_app


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = load_config()
    if not os.environ.get("PARDEH_HOST") and SettingsStore(cfg).get().lan_access:
        cfg = replace(cfg, host="0.0.0.0")  # opt-in LAN access; every remote request then needs the access token
    uvicorn.run(create_app(cfg), host=cfg.host, port=cfg.port, log_level="info")


if __name__ == "__main__":
    main()
