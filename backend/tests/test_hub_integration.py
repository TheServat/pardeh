"""End-to-end against a real local Hub (Docker). Skipped unless OLY_HUB_IT_URL and OLY_HUB_IT_TOKEN are set; see docs/hub.md,
"Desktop client", for the three commands that start the Hub and create the token. Two desktops, one account."""
from __future__ import annotations

import os
import threading

import httpx
import pytest

from pardeh.services.hub.service import HubService

from .test_hub_sync import NO_WAIT, YT, Device
from .fake_hub import FakeHub

URL, TOKEN = os.environ.get("OLY_HUB_IT_URL", ""), os.environ.get("OLY_HUB_IT_TOKEN", "")
pytestmark = [pytest.mark.skipif(not (URL and TOKEN), reason="needs a running local Hub (OLY_HUB_IT_URL, OLY_HUB_IT_TOKEN)"), pytest.mark.timeout(600)]


def real(tmp_path, name: str, token: str = TOKEN) -> Device:
    d = Device(tmp_path, name, FakeHub())
    d.hub = HubService(d.db, d.settings, d.lib, d.queue, d.site, None, servers=lambda: (URL,), sleep=NO_WAIT)
    d.settings.set_secret("hub_token", token)
    me = d.hub.client.request("GET", "/api/v1/me").json()
    d.hub.store.put("account", httpx.Response(200, json=me).text)
    d.hub.engine.bind_account(me["id"])
    return d


def test_two_desktops_one_account(tmp_path):
    a, b = real(tmp_path, "a"), real(tmp_path, "b")
    va, vb = a.video(), b.video()
    a.subtitle(va, "en", "generated", "Hello there")
    a.subtitle(va, "fa", "translated", "سلام")
    a.run("INSERT INTO bookmarks(video_id,at_ms,note) VALUES(?,2000,'real hub')", va)
    a.run("INSERT INTO known_words(lemma) VALUES('integration')")
    a.sync()
    assert a.hub.status()["sync"]["error"] is None, a.hub.status()
    b.sync()
    assert b.hub.status()["sync"]["error"] is None, b.hub.status()
    assert {s["lang"]: s["kind"] for s in b.sql("SELECT lang, kind FROM subtitles WHERE video_id=?", vb)} == {"en": "generated", "fa": "translated"}
    assert b.sql("SELECT note FROM bookmarks WHERE video_id=?", vb) == [{"note": "real hub"}]
    assert b.sql("SELECT lemma FROM known_words") == [{"lemma": "integration"}]
    assert b.lib.load_subtitle(vb, "fa")[0].text == "سلام"
    # the community got the shared tracks; a signed-out third computer can find them
    c = Device(tmp_path, "c", FakeHub())
    c.hub = HubService(c.db, c.settings, c.lib, c.queue, c.site, None, servers=lambda: (URL,), sleep=NO_WAIT)
    vc = c.video()
    listing = c.hub.community.listing(vc)
    assert listing["available"] and "fa" in listing["tracks"], listing
    c.hub.community.apply(vc, "fa", None)
    assert c.lib.load_subtitle(vc, "fa")[0].text == "سلام"
    # deletion travels as a tombstone
    a.run("DELETE FROM bookmarks")
    a.sync()
    b.sync()
    assert b.sql("SELECT * FROM bookmarks") == []
