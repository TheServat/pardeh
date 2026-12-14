"""Entry point: `python -m pardeh.main` (also the frozen sidecar). `--version` prints the version and exits."""
import logging
import sys
from dataclasses import replace

import uvicorn

from . import runtime
from .api.app import create_app
from .config import load_config
from .services.settings import SettingsStore
from .version import __version__
from .watchdog import watch_parent


def main() -> None:
    if "--version" in sys.argv[1:]:
        print(__version__)
        return
    runtime.prepend_tool_dirs()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = load_config()
    if not runtime.env("HOST") and SettingsStore(cfg).get().lan_access:
        cfg = replace(cfg, host="0.0.0.0")  # opt-in LAN access; every remote request then needs the access token
    app = create_app(cfg)
    server = uvicorn.Server(uvicorn.Config(app, host=cfg.host, port=cfg.port, log_level="info"))
    app.state.request_exit = lambda: setattr(server, "should_exit", True)  # used by the desktop shell's shutdown call
    watch_parent(app.state.request_exit)
    server.run()


if __name__ == "__main__":
    main()
