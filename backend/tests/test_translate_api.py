import json
import re

import pytest
from fastapi.testclient import TestClient

from pardeh.adapters.translators import Usage
from pardeh.api.app import create_app
from pardeh.config import AppConfig

from .conftest import FakeDownloader, FakeStt, wait_jobs


class LlmAndGoogle:
    """One fake serving every role: structured-output LLM and the numbered-lines Google fallback."""
    model = "anthropic/claude-haiku-5.5"

    def __init__(self):
        self.usage, self.calls = Usage(), 0

    def complete_json(self, system, user, expected_tokens=0):
        self.calls += 1
        self.usage.add(1000, 500)
        if "translation glossary" in system:
            return json.dumps({"terms": [{"en": "Hello", "fa": "درود"}]})
        ids = [int(i) for i in re.findall(r"^\[(\d+)\]", user, re.M)]
        return json.dumps({"items": [{"id": i, "fa": "سلام دوست من می خواهم" } for i in ids]})

    def translate(self, lines, before, after, src, dst):
        return [re.sub(r"^(\d+)\. ", r"\1. گوگل ", l) for l in lines]


@pytest.fixture
def api(tmp_path, sample_mp4):
    dl, stt, fake = FakeDownloader(sample_mp4), FakeStt(), LlmAndGoogle()
    app = create_app(AppConfig(data_dir=tmp_path / "data"), dl, lambda: stt, lambda: fake)
    with TestClient(app) as client:
        client.dl, client.fake = dl, fake
        yield client


def make_video(api):
    assert api.post("/api/downloads", json={"url": "https://www.youtube.com/watch?v=abcdefghijk"}).status_code == 202
    wait_jobs(api)
    return api.get("/api/videos").json()[0]


def test_llm_mode_job_stores_track_info_and_shows_cost_in_the_job_message(api):
    v = make_video(api)
    assert api.put("/api/settings", json={"translation_mode": "llm"}).status_code == 200
    api.post(f"/api/videos/{v['id']}/subtitles/translate")
    jobs = wait_jobs(api)
    job = next(j for j in jobs if j["kind"] == "translate")
    assert job["status"] == "done" and "tokens" in job["message"] and job["message"].startswith("llm")
    info = api.get(f"/api/videos/{v['id']}/translation/fa").json()["info"]
    assert info["mode"] == "llm" and info["model"] == "anthropic/claude-haiku-5.5" and info["input_tokens"] >= 1000 and info["cost_usd"] > 0
    assert info["glossary_terms"] == 1 and info["fallback_sentences"] == []
    sub = next(s for s in api.get(f"/api/videos/{v['id']}").json()["subtitles"] if s["lang"] == "fa")
    assert sub["kind"] == "translated" and sub["provider"]
    assert "می‌خواهم" in api.get(f"/api/videos/{v['id']}/subtitles/fa?format=vtt").text  # normalised


def test_default_auto_mode_keeps_the_old_google_behaviour(api):
    v = make_video(api)
    api.post(f"/api/videos/{v['id']}/subtitles/translate")
    wait_jobs(api)
    assert api.get(f"/api/videos/{v['id']}/translation/fa").json()["info"]["mode"] == "google"
    assert api.get(f"/api/videos/{v['id']}/translation/en").json()["info"] is None


def test_glossary_endpoints_validate_and_keep_user_edits(api):
    v = make_video(api)
    url = f"/api/videos/{v['id']}/glossary"
    assert api.get(url).json() == {"transcript_hash": "", "terms": [], "edited": False}
    body = {"terms": [{"en": "GPU", "keep": True}, {"en": "loss", "fa": "زیان"}, {"en": "gpu", "fa": "dup"}, {"en": "nofa"}]}
    got = api.put(url, json=body).json()
    assert got["edited"] is True and [t["en"] for t in got["terms"]] == ["GPU", "loss"]
    assert api.put(url, json={"terms": [{"en": "x" * 81}]}).status_code == 422
    assert api.put(url, json={"terms": [{"en": f"t{i}", "fa": "ت"} for i in range(61)]}).status_code == 422
    # a translation run reuses the user's glossary and does not replace it
    api.put("/api/settings", json={"translation_mode": "llm"})
    api.post(f"/api/videos/{v['id']}/subtitles/translate")
    wait_jobs(api)
    assert [t["en"] for t in api.get(url).json()["terms"]] == ["GPU", "loss"]
    assert api.delete(url).status_code == 204 and api.get(url).json()["terms"] == []
    assert api.get("/api/videos/9999/glossary").status_code == 404
    assert api.put("/api/videos/9999/glossary", json={"terms": []}).status_code == 404


def test_effective_mode_from_legacy_settings():
    from pardeh.services.settings import Settings
    assert Settings().effective_mode() == "google"
    assert Settings(translation_provider="ollama").effective_mode() == "local"
    assert Settings(translation_provider="openrouter").effective_mode() == "llm"
    assert Settings(translation_provider="openrouter", translation_mode="google+llm-fix").effective_mode() == "google+llm-fix"
