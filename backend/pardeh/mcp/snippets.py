"""Copyable client configuration (Claude Desktop, Claude Code, Cursor; stdio and HTTP). Pure functions, no secrets unless given."""
from __future__ import annotations

import json
import shlex
import sys
from pathlib import Path
from typing import Any


def launcher(frozen: bool | None = None, backend_dir: Path | None = None) -> tuple[str, list[str], dict[str, str]]:
    """(command, args, env) that start the stdio launcher: the engine binary with a flag when packaged, else python -m."""
    frozen = bool(getattr(sys, "frozen", False)) if frozen is None else frozen
    if frozen:
        return sys.executable, ["--mcp-stdio"], {}
    backend = backend_dir or Path(__file__).resolve().parents[2]
    return sys.executable, ["-m", "pardeh.mcp"], {"PYTHONPATH": str(backend)}


def build(client_name: str, port: int, token: str | None = None, *, frozen: bool | None = None, backend_dir: Path | None = None) -> dict[str, Any]:
    """Configuration for every supported client. `token` (only known right after creating a client) goes into the HTTP forms;
    stdio forms never contain it: the launcher reads it from a private file."""
    cmd, args, env = launcher(frozen, backend_dir)
    full_args = [*args, "--client", client_name]
    url = f"http://127.0.0.1:{port}/mcp"
    bearer = f"Bearer {token or '<paste the token shown when you created this client>'}"
    stdio = {"command": cmd, "args": full_args, **({"env": env} if env else {})}
    http_header = {"Authorization": bearer}
    env_flags = [x for k, v in env.items() for x in ("-e", f"{k}={v}")]
    claude_cli = " ".join(shlex.quote(x) for x in ["claude", "mcp", "add", "oly", *env_flags, "--", cmd, *full_args])
    return {
        "claude_desktop": {"file": "claude_desktop_config.json", "stdio": json.dumps({"mcpServers": {"oly": stdio}}, indent=2),
                           "http": json.dumps({"mcpServers": {"oly": {"command": "npx", "args": ["-y", "mcp-remote", url, "--header", "Authorization:${OLY_AUTH}"],
                                                                      "env": {"OLY_AUTH": bearer}}}}, indent=2)},
        "claude_code": {"stdio": claude_cli,
                        "http": f"claude mcp add --transport http oly {url} --header {shlex.quote('Authorization: ' + bearer)}"},
        "cursor": {"file": "~/.cursor/mcp.json", "stdio": json.dumps({"mcpServers": {"oly": stdio}}, indent=2),
                   "http": json.dumps({"mcpServers": {"oly": {"url": url, "headers": http_header}}}, indent=2)},
        "url": url,
    }
