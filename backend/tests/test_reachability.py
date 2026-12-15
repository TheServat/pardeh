import threading
import time

from pardeh.services.reachability import FAIL_TTL, FORCE_GAP, OK_TTL, SiteReachability


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_caches_success_and_failure_for_their_ttls():
    clock, answers, calls = Clock(), [True, False, True], []

    def probe(url):
        calls.append(url)
        return answers[len(calls) - 1]

    site = SiteReachability(urls=("https://pisheyar.com",), probe=probe, clock=clock)
    assert site.status().reachable and len(calls) == 1
    clock.now += OK_TTL - 1
    assert site.status().reachable and len(calls) == 1  # cached
    clock.now += 2
    assert not site.status().reachable and len(calls) == 2
    clock.now += FAIL_TTL - 1
    assert not site.status().reachable and len(calls) == 2
    clock.now += 2
    assert site.status().reachable and len(calls) == 3
    assert calls == ["https://pisheyar.com"] * 3  # only the fixed product URL is ever probed


def test_force_rechecks_but_not_more_than_every_few_seconds():
    clock, calls = Clock(), []
    site = SiteReachability(probe=lambda u: calls.append(u) or True, clock=clock)
    site.status()
    assert len(calls) == 1
    site.status(force=True)
    assert len(calls) == 1  # inside the force gap
    clock.now += FORCE_GAP + 0.1
    site.status(force=True)
    assert len(calls) == 2


def test_concurrent_callers_share_one_probe():
    calls, gate = [], threading.Event()

    def slow(url):
        calls.append(url)
        gate.wait(2)
        return True

    site = SiteReachability(probe=slow)
    out = []
    ts = [threading.Thread(target=lambda: out.append(site.status().reachable)) for _ in range(8)]
    [t.start() for t in ts]
    time.sleep(0.2)
    gate.set()
    [t.join() for t in ts]
    assert out == [True] * 8 and len(calls) == 1


def test_endpoint_uses_injected_probe(tmp_path):
    from fastapi.testclient import TestClient

    from pardeh.api.app import create_app
    from pardeh.config import AppConfig

    app = create_app(AppConfig(data_dir=tmp_path / "data"), start_queue=False, site_probe=lambda u: False)
    with TestClient(app) as c:
        r = c.get("/api/system/oly").json()
    assert r["reachable"] is False and r["via"] is None and r["servers"] == ["https://pisheyar.com", "https://pisheyar.yaadestan.ir"]


def test_falls_back_to_the_direct_server_when_the_primary_fails():
    tried = []
    site = SiteReachability(urls=("https://a", "https://b"), probe=lambda u: tried.append(u) or u == "https://b")
    r = site.status()
    assert r.reachable and r.via == "https://b" and tried == ["https://a", "https://b"]
    tried.clear()
    ok = SiteReachability(urls=("https://a", "https://b"), probe=lambda u: tried.append(u) or True).status()
    assert ok.via == "https://a" and tried == ["https://a"]  # the fallback is not touched while the primary answers
