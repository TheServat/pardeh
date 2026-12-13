from __future__ import annotations

import json
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from pardeh.api.app import create_app
from pardeh.config import AppConfig
from pardeh.services import lan as lan_mod
from pardeh.services.model_catalog import ModelCatalog, estimate_cost, parse_openrouter
from pardeh.services.settings import Settings, SettingsStore

from .conftest import FakeDownloader, FakeStt, FakeTranslator


@pytest.fixture
def app_cfg(tmp_path):
    return AppConfig(data_dir=tmp_path / "data")


def remote(app, host="192.168.1.20"):
    return TestClient(app, base_url=f"http://{host}:8765", client=(host, 50000))


@pytest.fixture
def lan_app(app_cfg, sample_mp4, monkeypatch):
    monkeypatch.setattr(lan_mod, "local_addresses", lambda: ["192.168.1.10"])
    app = create_app(app_cfg, FakeDownloader(sample_mp4), lambda: FakeStt(), lambda: FakeTranslator())
    with TestClient(app) as local:
        yield app, local


def test_lan_off_rejects_every_remote_request(lan_app):
    app, _ = lan_app
    c = remote(app)
    assert c.get("/api/videos").status_code == 403
    assert c.post("/api/lan/enter", json={"token": "x"}).status_code == 403


def test_lan_token_flow_cookie_and_rotation(lan_app):
    app, local = lan_app
    assert local.put("/api/settings", json={"lan_access": True}).status_code == 200
    info = local.get("/api/lan").json()
    assert info["enabled"] and info["link"].startswith("http://192.168.1.10:8765/#lan=")
    token = info["link"].split("#lan=")[1]
    c = remote(app)
    r = c.get("/api/videos")
    assert r.status_code == 401 and r.json()["detail"] == "lan_token_required"
    assert c.get("/").status_code in (200, 404)  # app shell is not protected (no data in it)
    assert c.post("/api/lan/enter", json={"token": "wrong"}).status_code == 401
    ok = c.post("/api/lan/enter", json={"token": token}, headers={"Origin": "http://192.168.1.20:8765"})
    assert ok.status_code == 204 and "httponly" in ok.headers["set-cookie"].lower() and token not in ok.headers["set-cookie"]
    assert c.get("/api/videos").status_code == 200
    assert c.post("/api/playlists", json={"name": "p"}, headers={"Origin": "http://192.168.1.20:8765"}).status_code == 201
    assert c.post("/api/playlists", json={"name": "q"}, headers={"Origin": "http://evil.example"}).status_code == 403  # CSRF
    assert c.get("/api/lan").status_code == 403 and c.post("/api/lan/rotate").status_code == 403  # management is local only
    local.post("/api/lan/rotate")
    assert c.get("/api/videos").status_code == 401  # rotation signs every phone out
    assert local.get("/api/videos").status_code == 200  # the PC itself is never locked out
    assert b"<svg" in local.get("/api/lan/qr.svg").content


def test_lan_rejects_foreign_host_headers_and_throttles_guessing(lan_app):
    app, local = lan_app
    local.put("/api/settings", json={"lan_access": True})
    c = remote(app)
    token = local.get("/api/lan").json()["link"].split("#lan=")[1]
    cookie = c.post("/api/lan/enter", json={"token": token}).headers["set-cookie"].split(";")[0]
    evil = remote(app, "evil.example")  # DNS rebinding: a name that is neither an IP nor this machine
    assert evil.get("/api/health", headers={"Cookie": cookie}).status_code == 400
    assert c.get("/api/health").status_code == 200
    codes = [c.post("/api/lan/enter", json={"token": f"guess{i}"}).status_code for i in range(12)]
    assert codes[:10] == [401] * 10 and codes[10:] == [429, 429]


def test_lan_token_file_is_stable_and_compared_safely(app_cfg):
    a = lan_mod.LanAccess(app_cfg, SettingsStore(app_cfg))
    t = a.token()
    assert a.token() == t and len(t) >= 40 and a.rotate() != t
    assert a.exchange("nope") is None and a.exchange(a.token()) == a.session_value()
    assert lan_mod.is_loopback("::ffff:127.0.0.1") and not lan_mod.is_loopback("10.0.0.2") and not lan_mod.is_loopback(None)


def test_listening_follows_config_host(app_cfg):
    from dataclasses import replace
    s = SettingsStore(app_cfg)
    assert not lan_mod.LanAccess(app_cfg, s).listening
    assert lan_mod.LanAccess(replace(app_cfg, host="0.0.0.0"), s).listening


# ---- per-task models -----------------------------------------------------------
def test_old_single_model_settings_carry_forward():
    s = Settings(translation_provider="openrouter", openrouter_model="x/legacy", polish_provider="ollama", ollama_model="llama",
                 summary_provider="gemini", gemini_model="g-old")
    assert (s.model_for("translate").provider, s.model_for("translate").model) == ("openrouter", "x/legacy")
    assert (s.model_for("polish").provider, s.model_for("polish").model) == ("ollama", "llama")
    assert (s.model_for("summary").provider, s.model_for("summary").model) == ("gemini", "g-old")
    assert s.model_for("lookup").model == "llama" and s.model_for("chapters").model == "g-old"


def test_per_task_entries_override_and_validate():
    s = Settings(openrouter_model="legacy", task_models={"summary": {"provider": "openrouter", "model": "google/gemini-3.8-flash"},
                                                          "chapters": {"provider": "openrouter", "model": ""}})
    assert s.model_for("summary").model == "google/gemini-3.8-flash"
    assert s.model_for("chapters").model == "legacy"  # empty model falls back to the provider's old default
    with pytest.raises(ValueError):
        Settings(task_models={"nonsense": {"provider": "ollama"}})
    with pytest.raises(ValueError):
        Settings(task_models={"summary": {"provider": "google"}})  # Google Translate cannot summarise
    with pytest.raises(KeyError):
        s.model_for("nonsense")


def test_settings_api_round_trips_task_models(lan_app):
    _, local = lan_app
    patch = {"task_models": {"lookup": {"provider": "openrouter", "model": "z-ai/glm-5.3-flash"}}}
    assert local.put("/api/settings", json=patch).json()["settings"]["task_models"]["lookup"]["model"] == "z-ai/glm-5.3-flash"
    assert local.put("/api/settings", json={"task_models": {"bad": {"provider": "ollama"}}}).status_code == 422


# ---- model catalogue -----------------------------------------------------------
PAYLOAD = {"data": [
    {"id": "anthropic/claude-haiku-5.5", "name": "Haiku", "context_length": 200000, "pricing": {"prompt": "0.0000001", "completion": "0.0000005"},
     "architecture": {"output_modalities": ["text"]}},
    {"id": "some/image-model", "name": "Img", "context_length": 1000, "pricing": {"prompt": "0.000001", "completion": "0.000001"},
     "architecture": {"output_modalities": ["text", "image"]}},
    {"id": "openrouter/auto", "name": "Router", "pricing": {"prompt": "-1", "completion": "-1"}, "architecture": {"output_modalities": ["text"]}},
    {"id": "google/gemma-4-31b-it:free", "name": "Gemma", "context_length": 131072, "pricing": {"prompt": "0", "completion": "0"},
     "architecture": {"modality": "text->text"}},
]}


class FakeHttp:
    def __init__(self, payload=PAYLOAD):
        self.payload, self.calls, self.fail = payload, 0, False

    def get(self, url, **kw):
        self.calls += 1
        if self.fail:
            raise httpx.ConnectError("down")
        req = httpx.Request("GET", url)
        return httpx.Response(200, json=self.payload, request=req)


def catalog(app_cfg, http, clock):
    app_cfg.data_dir.mkdir(parents=True, exist_ok=True)
    return ModelCatalog(app_cfg, SettingsStore(app_cfg), http, clock)


def test_parse_openrouter_text_only_prices_per_million_and_free():
    got = {m["id"]: m for m in parse_openrouter(PAYLOAD)}
    assert set(got) == {"anthropic/claude-haiku-5.5", "google/gemma-4-31b-it:free"}
    h = got["anthropic/claude-haiku-5.5"]
    assert h["price_in"] == pytest.approx(0.10) and h["price_out"] == pytest.approx(0.50) and not h["free"]
    assert got["google/gemma-4-31b-it:free"]["free"]


def test_catalog_caches_six_hours_survives_restart_and_serves_stale(app_cfg):
    now = [1000.0]
    http = FakeHttp()
    c = catalog(app_cfg, http, lambda: now[0])
    assert c.openrouter()[1] == "live" and c.openrouter()[1] == "cache" and http.calls == 1
    c2 = catalog(app_cfg, http, lambda: now[0] + 60)  # a new process reads the disk cache
    assert c2.openrouter()[1] == "cache" and http.calls == 1
    now[0] += 6 * 3600 + 1
    http.fail = True
    models, source = c.openrouter()
    assert source == "stale" and len(models) == 2  # network down: old list, not an error
    assert c.openrouter()[1] == "stale"


def test_catalog_falls_back_to_builtin_list_without_any_cache(app_cfg):
    http = FakeHttp()
    http.fail = True
    models, source = catalog(app_cfg, http, time.time).openrouter()
    assert source == "fallback" and any(m["id"] == "anthropic/claude-haiku-5.5" for m in models)


def test_recommendation_marks_missing_ids_and_suggests_next(app_cfg):
    c = catalog(app_cfg, FakeHttp({"data": [PAYLOAD["data"][3]]}), time.time)
    out = c.list("openrouter", "translate")
    rec = out["recommendation"]
    assert rec["id"] == "google/gemma-4-31b-it:free" and "anthropic/claude-haiku-5.5" in rec["unavailable"] and rec["top_available"] is False
    gem = next(m for m in out["models"] if m["id"] == "google/gemma-4-31b-it:free")
    assert gem["role"] == "free" and gem["reason"] and gem["cost_30min"] == 0
    from dataclasses import replace
    full = catalog(replace(app_cfg, data_dir=app_cfg.data_dir / "other"), FakeHttp(), time.time).list("openrouter", "translate")
    haiku = next(m for m in full["models"] if m["id"] == "anthropic/claude-haiku-5.5")
    assert haiku["role"] == "recommended" and full["recommendation"]["id"] == haiku["id"]


def test_cost_estimate_per_thirty_minutes():
    # 7k in + 14k out for translation, 7k in + 3k out for a summary, 7k in + 1k out for chapters
    assert estimate_cost("translate", 0.10, 0.50) == pytest.approx(0.0077)
    assert estimate_cost("summary", 0.825, 4.125) == pytest.approx(0.018150)
    assert estimate_cost("chapters", 0.10, 0.50) == pytest.approx(0.0012)
    assert estimate_cost("lookup", 0.1, 0.5) is None and estimate_cost("summary", None, None) is None
    assert estimate_cost("translate", 0, 0) == 0


def test_ollama_and_gemini_lists(app_cfg):
    class H(FakeHttp):
        def get(self, url, **kw):
            self.calls += 1
            if "11434" in url:
                return httpx.Response(200, json={"models": [{"name": "llama3:8b"}]}, request=httpx.Request("GET", url))
            return httpx.Response(200, json={"models": [{"name": "models/gemini-x", "displayName": "X", "inputTokenLimit": 5,
                                                         "supportedGenerationMethods": ["generateContent"]},
                                                        {"name": "models/emb", "supportedGenerationMethods": ["embedContent"]}]},
                                  request=httpx.Request("GET", url))
    c = catalog(app_cfg, H(), time.time)
    assert [m["id"] for m in c.list("ollama")["models"]] == ["llama3:8b"]
    assert c.list("gemini")["source"] == "fallback"  # no key: static list
    SettingsStore(app_cfg).set_secret("gemini_api_key", "k" * 12)
    g = c.list("gemini")
    assert g["source"] == "live" and [m["id"] for m in g["models"]] == ["gemini-x"]
    down = FakeHttp()
    down.fail = True
    assert catalog(app_cfg, down, time.time).list("ollama")["models"] == []


def test_models_endpoint_validates(lan_app):
    app, local = lan_app
    app.state.svc.discover.models = catalog(app.state.svc.cfg, FakeHttp(), time.time)
    r = local.get("/api/models?provider=openrouter&task=summary")
    assert r.status_code == 200 and r.json()["source"] == "live" and r.json()["task"] == "summary"
    assert local.get("/api/models?provider=nope").status_code == 422
    assert local.get("/api/models?provider=openrouter&task=nope").status_code == 422
