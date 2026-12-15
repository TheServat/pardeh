"""Binding TCP listeners robustly.

A port can be unavailable for reasons the user cannot see: another program holds it (EADDRINUSE, WinError 10048), Windows
reserved its range for Hyper-V/WSL/Docker (WinError 10013, see `netsh int ipv4 show excludedportrange protocol=tcp`), or another
program grabbed it between "pick" and "bind". All of them are the same case here: "try another port". The socket is bound
and kept by us and then handed to uvicorn, so a port we hold cannot be taken by anyone else afterwards.
"""
from __future__ import annotations

import errno
import socket
import sys
from dataclasses import dataclass

EXIT_PORT_UNAVAILABLE = 74  # the desktop shell recognises this exit code: "pick another port and start again"
NEARBY_PORTS = 4  # preferred+1 .. preferred+N are tried first so the address stays close to the one the user knows
OS_PICKED_ATTEMPTS = 3  # then the operating system chooses (it never offers an excluded range)
_WIN_ADDR_IN_USE, _WIN_ACCESS = 10048, 10013
_RETRYABLE = {errno.EADDRINUSE, errno.EACCES, errno.EPERM}


class PortUnavailable(OSError):
    """No port could be bound after the bounded number of attempts."""

    def __init__(self, host: str, tried: list[int], last: OSError) -> None:
        super().__init__(f"cannot listen on {host}, ports tried {tried}: {last}")
        self.host, self.tried, self.last = host, tried, last


@dataclass(frozen=True)
class Bound:
    sock: socket.socket
    port: int
    preferred: int

    @property
    def fell_back(self) -> bool:
        return self.port != self.preferred


def is_bind_conflict(exc: OSError) -> bool:
    """True when another port could help (in use, or not allowed on this one)."""
    return exc.errno in _RETRYABLE or getattr(exc, "winerror", None) in (_WIN_ADDR_IN_USE, _WIN_ACCESS)


def candidates(preferred: int, *, fallback: bool) -> list[int]:
    if not fallback:
        return [preferred]
    nearby = [p for p in range(preferred + 1, preferred + 1 + NEARBY_PORTS) if p <= 65535]
    return [preferred, *nearby, *([0] * OS_PICKED_ATTEMPTS)]


def _open(host: str, port: int) -> socket.socket:
    sock = socket.socket(socket.AF_INET6 if ":" in host else socket.AF_INET, socket.SOCK_STREAM)
    try:
        if sys.platform == "win32":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)  # no other program may share the port
        else:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)  # a restart must not wait for TIME_WAIT
        sock.bind((host, port))
        # Listening makes the hold real on Linux and macOS: two SO_REUSEADDR sockets may share a port until one of
        # them listens. The server accepts on this same socket later; listen() again there is harmless.
        sock.listen(128)
        sock.set_inheritable(True)
        return sock
    except OSError:
        sock.close()
        raise


def bind_tcp(host: str, preferred: int, *, fallback: bool = False, opener=_open) -> Bound:
    """Bind `host:preferred`; with `fallback`, nearby and then OS-chosen ports are tried. Raises PortUnavailable."""
    tried: list[int] = []
    last: OSError = OSError(errno.EADDRINUSE, "no attempt made")
    for port in candidates(preferred, fallback=fallback):
        try:
            sock = opener(host, port)
        except OSError as e:
            if not is_bind_conflict(e):
                raise  # not a port problem (bad address, no network stack): another port would not help
            tried.append(port)
            last = e
            continue
        return Bound(sock, sock.getsockname()[1], preferred)
    raise PortUnavailable(host, tried, last)
