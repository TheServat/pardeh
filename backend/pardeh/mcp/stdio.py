"""`oly-mcp`: the stdio transport. MCP clients (Claude Desktop, Claude Code, Cursor) start this process; it connects to the
running Pisheyar engine and relays MCP messages both ways, so stdio and HTTP clients are served by the same server.

* Engine discovery: `<data>/mcp/engine.json` (written by the engine) plus a health check. If the engine is not running it is
  started (detached, headless, same data folder) unless --no-start; if that fails the error is a plain sentence on stderr.
* Token: read from a 0600 file (`--client NAME` -> `<data>/mcp/clients/NAME.token`, or `--token-file`, or the environment
  variables OLY_MCP_TOKEN_FILE / OLY_MCP_TOKEN). It is never taken from, nor put into, the argument list, and never logged.
* stdout is the protocol channel: everything human-readable goes to stderr.
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import subprocess
import sys
import time
from pathlib import Path

import anyio
import httpx

from ..adapters.privatefile import write_private
from ..config import load_config
from ..instance import EXIT_ALREADY_RUNNING
from .security.tokens import slug

START_TIMEOUT = 45.0
EXIT_USAGE, EXIT_ENGINE, EXIT_AUTH = 2, 3, 4


def say(msg: str) -> None:
    print(f"oly-mcp: {msg}", file=sys.stderr, flush=True)


class LauncherError(Exception):
    def __init__(self, message: str, code: int = EXIT_ENGINE) -> None:
        super().__init__(message)
        self.code = code


# ---- token -----------------------------------------------------------------------------------------------------------
def read_token(data_dir: Path, client: str | None, token_file: str | None, environ: dict[str, str] | None = None) -> str:
    env = os.environ if environ is None else environ
    path = token_file or env.get("OLY_MCP_TOKEN_FILE")
    if not path and client:
        path = str(data_dir / "mcp" / "clients" / f"{slug(client)}.token")
    if path:
        try:
            token = Path(path).read_text("utf-8").strip()
        except OSError:
            raise LauncherError(f"cannot read the token file for this client ({Path(path).name}). Create the client again in Pisheyar Settings > Agents (MCP).", EXIT_AUTH) from None
        if token:
            return token
    if env.get("OLY_MCP_TOKEN"):
        return env["OLY_MCP_TOKEN"].strip()
    known = sorted(p.stem for p in (data_dir / "mcp" / "clients").glob("*.token"))
    hint = f" Known clients: {', '.join(known)}." if known else " Create a client in Pisheyar Settings > Agents (MCP) first."
    raise LauncherError("no token. Pass --client NAME." + hint, EXIT_USAGE)


# ---- engine ----------------------------------------------------------------------------------------------------------
def engine_port(data_dir: Path) -> int | None:
    try:
        return int(json.loads((data_dir / "mcp" / "engine.json").read_text("utf-8"))["port"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def engine_pid(data_dir: Path) -> int | None:
    try:
        return int(json.loads((data_dir / "mcp" / "engine.json").read_text("utf-8"))["pid"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def healthy(port: int, pid: int | None = None) -> bool:
    """The engine answers and, when `pid` is known (from engine.json), is that very process: a stale engine.json whose port
    now belongs to another program is not mistaken for a running engine."""
    try:
        r = httpx.get(f"http://127.0.0.1:{port}/api/health", timeout=2.0)
        body = r.json()
        return r.status_code == 200 and body.get("status") == "ok" and (pid is None or body.get("pid") in (None, pid))
    except (httpx.HTTPError, ValueError, AttributeError):
        return False


def start_engine(data_dir: Path) -> subprocess.Popen:
    """Start a detached, headless engine. It gets a random launch token, so the API is closed to other programs on this
    computer (only the /mcp route, which has its own bearer tokens, and /api/health stay open). The token is also kept in a
    0600 file next to engine.json, for the desktop app to take over such an engine instead of starting a second one."""
    cmd = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, "-m", "pardeh.main"]
    token = secrets.token_hex(32)
    write_private(data_dir / "mcp" / "launch.token", token)
    env = {**os.environ, "OLY_DATA": str(data_dir), "OLY_TOKEN": token}
    kw: dict = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "env": env, "close_fds": True}
    if sys.platform == "win32":
        kw["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | getattr(subprocess, "CREATE_NO_WINDOW", 0)
    else:
        kw["start_new_session"] = True
    if not getattr(sys, "frozen", False):
        kw["cwd"] = str(Path(__file__).resolve().parents[2])
    return subprocess.Popen(cmd, **kw)


def ensure_engine(data_dir: Path, autostart: bool, timeout: float = START_TIMEOUT) -> int:
    port = engine_port(data_dir)
    if port and healthy(port, engine_pid(data_dir)):
        return port
    if not autostart:
        raise LauncherError("Pisheyar is not running. Start Pisheyar, then try again.")
    say("Pisheyar is not running; starting it in the background...")
    proc = start_engine(data_dir)
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        port = engine_port(data_dir)
        if port and healthy(port, engine_pid(data_dir)):
            return port
        # Exit code 73: another engine holds the data folder (a second launcher won the race, or the desktop app is starting).
        # Keep waiting for that engine to publish its port instead of failing.
        if proc.poll() is not None and proc.returncode != EXIT_ALREADY_RUNNING:
            raise LauncherError(f"Pisheyar could not start (exit code {proc.returncode}). Start it from the desktop app and try again.")
        time.sleep(0.4)
    raise LauncherError("Pisheyar did not become ready in time. Start it from the desktop app and try again.")


def preflight(port: int, token: str) -> None:
    """Turn the engine's refusals into sentences before the protocol starts."""
    detail, status = "", 0
    try:
        # Only the status line matters; a successful GET would be an endless event stream, so never read its body.
        with httpx.stream("GET", f"http://127.0.0.1:{port}/mcp", headers={"Authorization": f"Bearer {token}", "Accept": "text/event-stream"}, timeout=5.0) as r:
            status = r.status_code
            if status >= 400:
                try:
                    detail = json.loads(r.read()).get("detail", "")
                except ValueError:
                    pass
    except httpx.HTTPError as e:
        raise LauncherError(f"cannot reach Pisheyar ({type(e).__name__}).") from None
    if detail == "mcp_disabled":
        raise LauncherError("Agents (MCP) are turned off. Turn them on in Pisheyar Settings > Agents (MCP).", EXIT_AUTH)
    if status == 401:
        raise LauncherError("Pisheyar rejected the token (revoked or wrong). Create the client again in Pisheyar Settings > Agents (MCP).", EXIT_AUTH)
    if status in (403, 421):
        raise LauncherError(f"Pisheyar refused the connection ({detail or status}).")


# ---- bridge ----------------------------------------------------------------------------------------------------------
async def bridge(port: int, token: str) -> None:
    from mcp.client.streamable_http import streamable_http_client
    from mcp.server.stdio import stdio_server
    url = f"http://127.0.0.1:{port}/mcp"
    async with httpx.AsyncClient(headers={"Authorization": f"Bearer {token}"}, timeout=httpx.Timeout(60.0, read=None)) as http:
        async with streamable_http_client(url, http_client=http) as (remote_r, remote_w, _):
            async with stdio_server() as (local_r, local_w):
                async with anyio.create_task_group() as tg:
                    async def pump(src, dst, scope: anyio.CancelScope) -> None:
                        try:
                            async for msg in src:
                                if isinstance(msg, Exception):
                                    say(f"connection problem: {type(msg).__name__}")
                                    continue
                                await dst.send(msg)
                        finally:
                            scope.cancel()  # either side closing ends the bridge

                    tg.start_soon(pump, local_r, remote_w, tg.cancel_scope)
                    tg.start_soon(pump, remote_r, local_w, tg.cancel_scope)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="oly-mcp", description="Connect an MCP client to the running Pisheyar app over stdio.")
    ap.add_argument("--client", help="name of the client created in Pisheyar Settings > Agents (MCP)")
    ap.add_argument("--token-file", help="file holding the client's token (default: from --client)")
    ap.add_argument("--no-start", action="store_true", help="fail instead of starting Pisheyar when it is not running")
    args = ap.parse_args(argv)
    try:
        cfg = load_config()
        token = read_token(cfg.data_dir, args.client, args.token_file)
        port = ensure_engine(cfg.data_dir, autostart=not args.no_start and not os.environ.get("OLY_MCP_NO_START"))
        preflight(port, token)
    except LauncherError as e:
        say(str(e))
        return e.code
    try:
        anyio.run(bridge, port, token)
    except KeyboardInterrupt:
        return 0
    except BaseExceptionGroup as eg:  # noqa: F821 - builtin in 3.11+
        say(f"connection ended: {type(eg.exceptions[0]).__name__}")
        return EXIT_ENGINE
    return 0
