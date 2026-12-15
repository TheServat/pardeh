"""Entry point: `python -m pardeh.main` (also the frozen sidecar). `--version` prints the version and exits."""
import logging
import sys
import uvicorn

from . import instance, logredact, netbind, runtime
from .api.app import create_app
from .config import load_config
from .services.lan import is_loopback_host
from .services.settings import SettingsStore
from .version import __version__
from .watchdog import watch_parent


def main() -> None:
    if "--version" in sys.argv[1:]:
        print(__version__)
        return
    if "--mcp-stdio" in sys.argv[1:]:  # the packaged `oly-mcp`: a stdio bridge to the running engine (never starts a second UI)
        from .mcp.stdio import main as mcp_stdio
        raise SystemExit(mcp_stdio([a for a in sys.argv[1:] if a != "--mcp-stdio"]))
    if "--selftest-ytdlp" in sys.argv[1:]:  # used by the downloader updater to validate a new release in a separate process
        from .ytdlp_selftest import run as selftest
        raise SystemExit(selftest([a for a in sys.argv[1:] if a != "--selftest-ytdlp"]))
    runtime.prepend_tool_dirs()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = load_config()
    try:
        instance.acquire(cfg.data_dir, cfg.port)  # one engine per data folder (see instance.py)
    except instance.AlreadyRunning as e:
        logging.getLogger("pardeh").error("Another Pisheyar engine already uses this data folder (%s). Close it first.", e.owner)
        raise SystemExit(instance.EXIT_ALREADY_RUNNING) from None
    log = logging.getLogger("pardeh")
    try:
        primary = netbind.bind_tcp(cfg.host, cfg.port)  # the port is the shell's choice: no fallback here, it picks again
    except netbind.PortUnavailable as e:
        log.error("The port %s on %s cannot be used (%s). Another program may hold it, or Windows reserved it.", cfg.port, cfg.host, e.last)
        raise SystemExit(netbind.EXIT_PORT_UNAVAILABLE) from None
    sockets = [primary.sock]
    settings = SettingsStore(cfg).get()
    lan_bound: netbind.Bound | None = None
    lan_error = ""
    if settings.lan_access and is_loopback_host(cfg.host):
        # LAN access is a second listener with its own, stable port; the loopback one stays private to this PC and its random port
        try:
            lan_bound = netbind.bind_tcp("0.0.0.0", settings.lan_port, fallback=True)
            sockets.append(lan_bound.sock)
        except OSError as e:  # never fatal: Pisheyar keeps working on this PC, the UI explains why the phone cannot connect
            lan_error = "port_unavailable" if isinstance(e, netbind.PortUnavailable) else "bind_failed"
            log.error("Local network access is unavailable: %s", e)
    app = create_app(cfg)
    app.state.svc.discover.lan.set_listener(lan_bound.port if lan_bound else None, lan_error)
    server = uvicorn.Server(uvicorn.Config(app, host=cfg.host, port=cfg.port, log_level="info"))
    logredact.install()  # after uvicorn configured its loggers: the launch token in /__launch?t=... must not reach backend.log
    app.state.request_exit = lambda: setattr(server, "should_exit", True)  # used by the desktop shell's shutdown call
    watch_parent(app.state.request_exit)
    server.run(sockets=sockets)


if __name__ == "__main__":
    main()
