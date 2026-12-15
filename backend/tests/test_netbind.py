"""Port binding with fallback, and the LAN listener's address/phone reporting."""
from __future__ import annotations

import errno
import socket

import pytest
from fastapi.testclient import TestClient

from pardeh import netbind
from pardeh.api.app import create_app
from pardeh.config import AppConfig
from pardeh.services import lan as lan_mod
from pardeh.services.settings import Settings, SettingsStore

from .conftest import FakeDownloader, FakeStt, FakeTranslator


def _conflict(code=errno.EADDRINUSE) -> OSError:
    return OSError(code, "taken")


def test_candidates_are_bounded_and_start_with_the_preferred_port():
    assert netbind.candidates(47865, fallback=False) == [47865]
    c = netbind.candidates(47865, fallback=True)
    assert c[0] == 47865 and c[1:5] == [47866, 47867, 47868, 47869] and c[5:] == [0] * netbind.OS_PICKED_ATTEMPTS
    assert max(netbind.candidates(65534, fallback=True)) <= 65535


def test_conflicts_are_retryable_but_other_errors_are_not():
    assert netbind.is_bind_conflict(_conflict()) and netbind.is_bind_conflict(_conflict(errno.EACCES))
    win = OSError(); win.winerror = 10013  # Hyper-V / WSL excluded port range
    assert netbind.is_bind_conflict(win)
    assert not netbind.is_bind_conflict(OSError(errno.EADDRNOTAVAIL, "no such address"))


def test_falls_back_to_the_next_port_and_reports_it():
    calls: list[int] = []

    def opener(host, port):
        calls.append(port)
        if port in (100, 101):
            raise _conflict()
        return _FakeSock(port or 5555)

    b = netbind.bind_tcp("0.0.0.0", 100, fallback=True, opener=opener)
    assert calls == [100, 101, 102] and b.port == 102 and b.fell_back and b.preferred == 100


def test_gives_up_after_the_bounded_attempts_with_a_clear_error():
    calls: list[int] = []

    def opener(host, port):
        calls.append(port)
        raise _conflict(errno.EACCES)

    with pytest.raises(netbind.PortUnavailable) as e:
        netbind.bind_tcp("0.0.0.0", 100, fallback=True, opener=opener)
    assert len(calls) == len(netbind.candidates(100, fallback=True)) and e.value.tried == calls
    with pytest.raises(netbind.PortUnavailable):  # strict mode: exactly one attempt
        netbind.bind_tcp("127.0.0.1", 100, opener=lambda h, p: (_ for _ in ()).throw(_conflict()))


def test_a_non_port_error_is_not_retried():
    calls: list[int] = []

    def opener(host, port):
        calls.append(port)
        raise OSError(errno.EADDRNOTAVAIL, "bad address")

    with pytest.raises(OSError):
        netbind.bind_tcp("10.9.9.9", 100, fallback=True, opener=opener)
    assert calls == [100]


def test_real_sockets_taken_port_falls_back_and_the_socket_is_held():
    holder = netbind._open("127.0.0.1", 0)
    try:
        taken = holder.getsockname()[1]
        b = netbind.bind_tcp("127.0.0.1", taken, fallback=True)
        try:
            assert b.port != taken and b.fell_back
            with pytest.raises(OSError):  # the chosen port stays ours: nobody can bind it now
                netbind._open("127.0.0.1", b.port)
        finally:
            b.sock.close()
        with pytest.raises(netbind.PortUnavailable):
            netbind.bind_tcp("127.0.0.1", taken)
    finally:
        holder.close()


class _FakeSock:
    def __init__(self, port): self._port = port
    def getsockname(self): return ("0.0.0.0", self._port)


# ---- LAN access reporting --------------------------------------------------------------------------------------------
@pytest.fixture
def lan_app(tmp_path, sample_mp4, monkeypatch):
    monkeypatch.setattr(lan_mod, "local_addresses", lambda: ["192.168.1.10"])
    cfg = AppConfig(data_dir=tmp_path / "data")
    app = create_app(cfg, FakeDownloader(sample_mp4), lambda: FakeStt(), lambda: FakeTranslator())
    with TestClient(app) as local:
        yield app, local


def test_lan_port_setting_is_validated_and_has_a_stable_default():
    assert Settings().lan_port == 47865
    for bad in (80, 70000):
        with pytest.raises(ValueError):
            Settings(lan_port=bad)


def test_qr_link_uses_the_actual_port_after_a_fallback(lan_app):
    app, local = lan_app
    local.put("/api/settings", json={"lan_access": True, "lan_port": 50100})
    lan = app.state.svc.discover.lan
    assert local.get("/api/lan").json()["link"].startswith("http://192.168.1.10:50100/#lan=")  # next start's first choice
    lan.set_listener(50102)
    info = local.get("/api/lan").json()
    assert info["listening"] and info["port"] == 50102 and info["preferred_port"] == 50100 and info["port_changed"]
    assert info["link"].startswith("http://192.168.1.10:50102/#lan=") and info["bind_error"] == ""
    lan.set_listener(None, "port_unavailable")
    info = local.get("/api/lan").json()
    assert not info["listening"] and info["bind_error"] == "port_unavailable"


def test_a_phone_on_the_lan_port_is_served_and_seen(lan_app):
    app, local = lan_app
    local.put("/api/settings", json={"lan_access": True})
    lan = app.state.svc.discover.lan
    lan.set_listener(47866)
    token = local.get("/api/lan").json()["link"].split("#lan=")[1]
    phone = TestClient(app, base_url="http://192.168.1.20:47866", client=("192.168.1.20", 50000))
    assert local.get("/api/lan").json()["phone"] is None
    assert phone.get("/api/health").status_code == 401  # no cookie yet
    assert phone.post("/api/lan/enter", json={"token": token}).status_code == 204
    seen = local.get("/api/lan").json()["phone"]
    assert seen["address"] == "192.168.1.20" and seen["recent"]
    assert phone.get("/api/videos").status_code == 200
    wrong = TestClient(app, base_url="http://192.168.1.20:9999", client=("192.168.1.20", 50000))
    assert wrong.post("/api/lan/enter", json={"token": token}).status_code == 400  # a port this server does not own


def test_failed_token_does_not_mark_a_phone_connected(lan_app):
    app, local = lan_app
    local.put("/api/settings", json={"lan_access": True})
    app.state.svc.discover.lan.set_listener(47865)
    phone = TestClient(app, base_url="http://192.168.1.20:47865", client=("192.168.1.20", 50000))
    assert phone.post("/api/lan/enter", json={"token": "bad"}).status_code == 401
    assert local.get("/api/lan").json()["phone"] is None
