"""Hub client: sync merge rules, tombstones, idempotent retries, crash safety, single flight, resync, offline pause, fallback server,
privacy of shared and synced subtitles, the library, community subtitles and the security rules. Uses the in-process FakeHub."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path

import httpx
import pytest

from pardeh.adapters.db import Database
from pardeh.config import AppConfig
from pardeh.domain.subtitles import Cue
from pardeh.services.hub import hlc as hlcmod
from pardeh.services.hub.client import HubClient
from pardeh.services.hub.errors import HubAuthError, HubBadResponse, HubUnavailable
from pardeh.services.hub.mappers import SYNCED_SETTINGS
from pardeh.services.hub.service import HubService
from pardeh.services.hub.store import record_id
from pardeh.services.jobs import EventBus, JobQueue
from pardeh.services.library import Library
from pardeh.services.reachability import SiteReachability
from pardeh.services.settings import SettingsStore

from .fake_hub import FakeHub

YT = "abcdefghijk"
NO_WAIT = lambda s, ev: False  # noqa: E731  (retries without sleeping)


class Device:
    """One desktop installation: its own data folder, database and HubService, all talking to a shared FakeHub."""

    def __init__(self, tmp_path: Path, name: str, fake: FakeHub, reachable: bool = True) -> None:
        self.cfg = AppConfig(data_dir=tmp_path / name)
        self.fake, self.reachable = fake, reachable
        self.boot()

    def boot(self) -> None:
        """(Re)start the app on the same data folder, as after a crash."""
        self.db = Database(self.cfg.db_path)
        self.settings = SettingsStore(self.cfg)
        self.lib = Library(self.db, self.settings)
        self.queue = JobQueue(self.db, EventBus(), lambda: {"net": 1, "hub": 1})
        self.site = SiteReachability(probe=lambda url: self.reachable)
        self.hub = HubService(self.db, self.settings, self.lib, self.queue, self.site, self.fake.transport(), sleep=NO_WAIT)

    def sign_in(self, user_id: int = 7) -> "Device":
        self.settings.set_secret("hub_token", "tok-1")
        self.hub.store.put("account", json.dumps(self.fake.valid_tokens["tok-1"]))
        self.hub.engine.bind_account(user_id)
        return self

    def sync(self) -> None:
        self.hub.run_sync(threading.Event())

    def sql(self, query: str, *args):
        with self.db.connect() as c:
            return [dict(r) for r in c.execute(query, args)]

    def run(self, query: str, *args) -> None:
        with self.db.tx() as c:
            c.execute(query, args)

    def video(self, yt: str = YT, title: str = "Video") -> int:
        with self.db.tx() as c:
            return c.execute("INSERT INTO videos(title,youtube_id,status,duration,channel) VALUES(?,?,'ready',100,'Chan')", (title, yt)).lastrowid

    def subtitle(self, vid: int, lang: str, kind: str, text: str = "hello") -> None:
        self.lib.save_subtitle(vid, lang, kind, [Cue(0.0, 1.0, text)], provider="gemini")


@pytest.fixture
def fake() -> FakeHub:
    return FakeHub()


@pytest.fixture
def a(tmp_path, fake) -> Device:
    return Device(tmp_path, "a", fake).sign_in()


@pytest.fixture
def b(tmp_path, fake) -> Device:
    return Device(tmp_path, "b", fake).sign_in()


# ---- clock ---------------------------------------------------------------------------------
def test_hlc_is_monotonic_and_formats_like_the_hub():
    clock = hlcmod.HlcClock()
    first = clock.stamp(1_765_700_000_000)
    assert first == "001765700000000.00000" and hlcmod.valid(first)
    assert clock.stamp(1_765_700_000_000) == "001765700000000.00001"  # same millisecond: counter
    assert clock.stamp(1_765_699_999_000) == "001765700000000.00002"  # the system clock went back: never backwards
    clock.observe("001765700009999.00003", 1_765_700_000_000)
    assert clock.stamp(1_765_700_000_001) > "001765700009999.00003"
    clock.observe("009999999999999.00000", 1_765_700_000_000)  # a far-future stamp is not adopted
    assert clock.last < "009999999999999.00000"
    assert hlcmod.wins("001.00000".zfill(21), "b", "001.00000".zfill(21), "a")  # tie: higher device id


# ---- merge rules -------------------------------------------------------------------------------
def test_vocabulary_and_known_words_reach_the_other_device(a, b):
    a.run("INSERT INTO vocabulary(word,meaning,sentence) VALUES('serendipity','خوش‌شانسی','A happy accident.')")
    a.run("INSERT INTO known_words(lemma) VALUES('cat')")
    a.sync()
    b.sync()
    assert [r["meaning"] for r in b.sql("SELECT meaning FROM vocabulary WHERE word='serendipity'")] == ["خوش‌شانسی"]
    assert b.sql("SELECT lemma FROM known_words") == [{"lemma": "cat"}]
    assert b.hub.store.pending_count() == 0, "applying remote data must not echo it back as a local change"


def test_last_writer_wins_and_tombstones(a, b):
    va, vb = a.video(), b.video()
    a.run("INSERT INTO bookmarks(video_id,at_ms,note) VALUES(?,1000,'first')", va)
    a.sync()
    b.sync()
    assert b.sql("SELECT note FROM bookmarks")[0]["note"] == "first"
    a.run("UPDATE bookmarks SET note='from a'")
    time.sleep(0.02)
    b.run("UPDATE bookmarks SET note='from b'")
    b.sync()  # b edited last; a syncs afterwards, but its older edit is refused as stale
    a.sync()
    b.sync()
    assert a.sql("SELECT note FROM bookmarks")[0]["note"] == "from b" == b.sql("SELECT note FROM bookmarks")[0]["note"]
    a.run("DELETE FROM bookmarks WHERE video_id=?", va)
    a.sync()
    b.sync()
    assert b.sql("SELECT * FROM bookmarks") == []
    assert [r for (k, r) in a.fake.records.items() if k[0] == "bookmarks"][0]["deleted"] is True
    assert vb  # the video itself is untouched on b


def test_deleting_a_video_does_not_delete_its_data_elsewhere(a, b):
    va, _ = a.video(), b.video()
    a.run("INSERT INTO bookmarks(video_id,at_ms,note) VALUES(?,500,'keep')", va)
    a.sync()
    a.run("DELETE FROM videos WHERE id=?", va)  # cascades to the bookmark
    a.sync()
    b.sync()
    assert b.sql("SELECT note FROM bookmarks") == [{"note": "keep"}]


def test_records_for_a_video_not_in_this_library_wait_until_it_exists(a, b):
    va = a.video()
    a.run("INSERT INTO bookmarks(video_id,at_ms,note) VALUES(?,700,'later')", va)
    a.run("UPDATE videos SET position=42 WHERE id=?", va)
    a.sync()
    b.sync()
    assert b.sql("SELECT * FROM bookmarks") == []
    vb = b.video()
    b.sync()
    assert b.sql("SELECT note FROM bookmarks WHERE video_id=?", vb) == [{"note": "later"}]
    assert b.sql("SELECT position FROM videos WHERE id=?", vb)[0]["position"] == 42


def test_review_log_is_append_only_and_watch_time_sums(a, b):
    a.run("INSERT INTO vocabulary(word,meaning,sentence) VALUES('word','m','s')")
    a.run("INSERT INTO review_log(at,word_id,quality) VALUES(1700000000,1,2)")
    a.run("INSERT INTO watch_days(day,video_id,seconds) VALUES('2026-12-01',1,60)")
    a.sync()
    b.run("INSERT INTO watch_days(day,video_id,seconds) VALUES('2026-12-01',1,30)")
    b.sync()
    a.sync()
    assert b.sql("SELECT quality FROM review_log") == [{"quality": 2}]
    assert b.sql("SELECT seconds FROM hub_remote_watch") == [{"seconds": 60}]
    assert [r["seconds"] for r in a.sql("SELECT seconds FROM hub_remote_watch")] == [30]
    assert a.fake.records[("review_log", next(k[1] for k in a.fake.records if k[0] == "review_log"))]["deleted"] is False


def test_settings_sync_only_the_allowlist_and_ignore_hostile_keys(a, b, fake):
    a.settings.update({"ui_language": "en", "storage_root": "D:/secret-place", "ollama_url": "http://x"})
    a.sync()
    keys = {r["data"]["key"] for (c, _), r in fake.records.items() if c == "settings" and r["data"]}
    assert keys == {"ui_language"}
    # a hostile or newer client sends a key outside the allowlist: ignored
    fake.records[("settings", record_id("settings", "storage_root"))] = {"hlc": "009999999999999.00000", "device": "x", "deleted": False, "seq": 99,
                                                                          "data": {"key": "storage_root", "value": "C:/evil"}}
    fake.seq = 99
    b.sync()
    assert b.settings.get().ui_language == "en" and b.settings.get().storage_root == ""
    assert set(SYNCED_SETTINGS).isdisjoint({"storage_root", "cookies_file", "ollama_url", "lan_access", "hub_sync"})


def test_invalid_remote_records_are_skipped_not_applied(a, fake):
    fake.records[("known_words", record_id("known_words", "x"))] = {"hlc": "009999999999999.00000", "device": "x", "deleted": False, "seq": 1,
                                                                    "data": {"word": "x" * 500, "known": "maybe"}}
    fake.seq = 1
    a.sync()
    assert a.sql("SELECT * FROM known_words") == [] and a.hub.engine.skipped == 1


# ---- crash safety and retries ---------------------------------------------------------------------
def test_crash_between_local_write_and_push_loses_nothing(a, fake):
    a.run("INSERT INTO known_words(lemma) VALUES('dog')")
    a.boot()  # the app died before any sync; nothing was in memory
    a.sync()
    assert any(k[0] == "known_words" for k in fake.records)


def test_hub_down_keeps_the_outbox_and_recovers(a, fake):
    a.run("INSERT INTO known_words(lemma) VALUES('bird')")
    fake.down_hosts = {"pisheyar.com", "pisheyar.yaadestan.ir"}
    a.sync()
    assert a.hub.status()["sync"]["error"] == "hub_unreachable" and a.hub.store.pending_count() == 1
    fake.down_hosts = set()
    a.hub._next_attempt = 0
    a.sync()
    assert a.hub.status()["sync"]["error"] is None and a.hub.store.pending_count() == 0 and fake.seq == 1


def test_push_retry_after_a_lost_response_is_idempotent(a, fake):
    for w in ("one", "two", "three"):
        a.run("INSERT INTO known_words(lemma) VALUES(?)", w)
    fake.lose_response_next = 1  # the Hub applied the batch but the answer never arrived; the client retries
    a.sync()
    assert fake.seq == 3 and len(fake.records) == 3 and a.hub.store.pending_count() == 0
    assert len([c for c in fake.calls if c[2] == "/api/v1/sync/push"]) == 2


def test_crash_after_push_before_acknowledgement_resends_the_same_stamp(a, fake, monkeypatch):
    a.run("INSERT INTO known_words(lemma) VALUES('fish')")
    real = a.hub.engine._acknowledge
    monkeypatch.setattr(a.hub.engine, "_acknowledge", lambda *x: (_ for _ in ()).throw(RuntimeError("crash")))
    a.sync()  # unexpected error: the outbox row stays
    assert fake.seq == 1 and a.hub.store.pending_count() == 1
    monkeypatch.setattr(a.hub.engine, "_acknowledge", real)
    a.hub._next_attempt = 0
    a.sync()
    assert fake.seq == 1, "the resend carries the same hlc and is a duplicate on the Hub"
    assert a.hub.store.pending_count() == 0


def test_single_flight_two_runs_at_once_push_once(a, fake):
    a.run("INSERT INTO known_words(lemma) VALUES('x1')")
    gate, entered = threading.Event(), threading.Event()

    def slow(req: httpx.Request) -> None:
        if req.url.path.endswith("/sync/push"):
            entered.set()
            gate.wait(2)
    fake.on_request = slow
    t = threading.Thread(target=a.sync)
    t.start()
    assert entered.wait(2)
    a.sync()  # a second click while the first is running returns at once
    gate.set()
    t.join(5)
    assert len([c for c in fake.calls if c[2] == "/api/v1/sync/push"]) == 1


def test_full_resync_required_restarts_from_zero(a, b, fake):
    a.run("INSERT INTO known_words(lemma) VALUES('keep')")
    a.sync()
    b.sync()
    fake.full_resync = True
    a.run("INSERT INTO known_words(lemma) VALUES('new')")
    b.run("INSERT INTO known_words(lemma) VALUES('mine')")
    b.sync()
    a.sync()
    assert {r["lemma"] for r in a.sql("SELECT lemma FROM known_words")} >= {"keep", "new"}
    assert b.hub.store.get("cursor") != ""


def test_bad_pull_cursor_and_schema_are_rejected(a, fake):
    fake.records[("known_words", "not-a-uuid")] = {"hlc": "bad", "device": "x", "deleted": False, "seq": 1, "data": {}}
    fake.seq = 1
    a.sync()
    assert a.hub.status()["sync"]["error"] == "hub_schema"


# ---- scheduling, offline, servers ---------------------------------------------------------------------
def test_offline_pauses_without_any_request_and_resumes(tmp_path, fake):
    d = Device(tmp_path, "off", fake, reachable=False).sign_in()
    d.run("INSERT INTO known_words(lemma) VALUES('z')")
    d.hub._last_start = -1e9
    assert d.hub.tick() is False and fake.calls == []
    assert d.hub.status()["sync"]["state"] == "offline"
    d.reachable = True
    d.site._last = None  # forget the cached "offline" answer
    assert d.hub.tick() is True and d.sql("SELECT kind FROM jobs WHERE kind='hubsync'")


def test_debounce_waits_for_quiet_then_runs(a, fake):
    t = [time.time()]
    a.hub._clock = lambda: t[0]
    a.hub._last_start = t[0]
    a.run("INSERT INTO known_words(lemma) VALUES('d')")
    assert a.hub.tick() is False  # the change is brand new: wait for the burst to end
    a.run("UPDATE hub_dirty SET changed_ms=changed_ms-10000")
    t[0] += 20
    assert a.hub.tick() is True


def test_fallback_server_is_used_when_the_first_is_blocked(a, fake):
    fake.down_hosts = {"pisheyar.com"}
    a.run("INSERT INTO known_words(lemma) VALUES('fb')")
    a.sync()
    hosts = [c[1] for c in fake.calls]
    assert hosts[0] == "pisheyar.com" and "pisheyar.yaadestan.ir" in hosts and fake.seq == 1


def test_token_only_goes_to_the_fixed_servers_and_redirects_are_not_followed(fake):
    seen: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req.url.host)
        return httpx.Response(302, headers={"location": "https://evil.example/steal"})
    c = HubClient(lambda: ["https://pisheyar.com", "https://pisheyar.yaadestan.ir"], lambda: "secret-token", transport=httpx.MockTransport(handler), sleep=NO_WAIT)
    with pytest.raises(HubBadResponse):
        c.request("GET", "/api/v1/me")
    assert seen == ["pisheyar.com"], "a redirect must not make the client talk to another host"


def test_401_drops_the_token_and_asks_to_sign_in_again(a, fake):
    fake.valid_tokens.clear()
    a.run("INSERT INTO known_words(lemma) VALUES('t')")
    a.sync()
    st = a.hub.status()
    assert not st["signed_in"] and st["auth_error"] == "expired"
    assert a.settings.secret("hub_token") == ""


def test_oversized_responses_are_refused(fake):
    big = httpx.MockTransport(lambda r: httpx.Response(200, content=b"x" * 5000))
    with pytest.raises(HubBadResponse):
        HubClient(lambda: ["https://pisheyar.com"], lambda: "t", transport=big).request("GET", "/api/v1/me", max_bytes=1000)


def test_different_account_starts_clean(a, fake):
    a.run("INSERT INTO known_words(lemma) VALUES('mine')")
    a.sync()
    assert a.hub.store.get("cursor") != ""
    a.hub.engine.bind_account(99)  # another person signs in on this computer
    assert a.hub.store.get("cursor") == "" and a.hub.store.get("account_id") == "99"
    assert a.sql("SELECT COUNT(*) n FROM hub_dirty")[0]["n"] > 0  # everything local is marked for the new account


# ---- private library, sharing, community ---------------------------------------------------------------------
def test_generated_subtitles_sync_privately_even_for_private_videos(a, b, fake):
    va, vb = a.video(), b.video()
    a.run("UPDATE videos SET private=1 WHERE id=?", va)
    a.subtitle(va, "en", "generated", "Hello")
    a.subtitle(va, "fa", "translated", "سلام")
    a.sync()
    lib = fake.library[YT]
    assert set(lib["tracks"]) == {"en", "fa"} and lib["video"]["languages"] == ["en", "fa"]
    assert lib["video"]["thumbnail_url"].startswith("https://i.ytimg.com/") and lib["tracks"]["fa"]["meta"]["kind"] == "translated"
    assert fake.uploads == [], "a private video is never shared with the community"
    b.sync()  # the second computer gets the same tracks
    assert {s["lang"]: s["kind"] for s in b.sql("SELECT lang, kind FROM subtitles WHERE video_id=?", vb)} == {"en": "generated", "fa": "translated"}
    b.sync()
    assert len([c for c in fake.calls if c[0] == "PUT" and "tracks" in c[2]]) == 2, "received tracks are not sent back"


def test_do_not_sync_keeps_everything_on_this_computer(a, fake):
    va = a.video()
    a.subtitle(va, "fa", "translated")
    a.run("INSERT INTO bookmarks(video_id,at_ms,note) VALUES(?,100,'n')", va)
    a.sync()
    assert YT in fake.library and any(k[0] == "bookmarks" for k in fake.records)
    a.run("UPDATE videos SET no_sync=1 WHERE id=?", va)
    a.sync()
    assert fake.library[YT]["deleted"] is True and all(t["deleted"] for t in fake.library[YT]["tracks"].values())
    assert all(r["deleted"] for k, r in fake.records.items() if k[0] == "bookmarks")


def test_share_switch_private_flag_and_kinds(a, fake):
    va = a.video()
    a.subtitle(va, "fa", "translated", "سلام")
    a.sync()
    assert [u["language"] for u in fake.uploads] == ["fa"]
    u = fake.uploads[0]
    assert u["private"] is False and u["kind"] == "subtitle" and u["video"]["urls"] == [f"https://www.youtube.com/watch?v={YT}"] and u["meta"]["provider"] == "gemini"
    a.sync()
    assert len(fake.uploads) == 1, "an unchanged track is shared once"
    a.subtitle(va, "en", "manual")  # YouTube's own captions are not the user's work
    a.run("UPDATE videos SET private=1 WHERE id=?", va)
    a.subtitle(va, "fa", "edited", "تغییر")
    a.sync()
    assert len(fake.uploads) == 1
    a.run("UPDATE videos SET private=0 WHERE id=?", va)
    a.settings.update({"share_subtitles": False})
    a.subtitle(va, "fa", "edited", "دوباره")
    a.sync()
    assert len(fake.uploads) == 1, "the switch is off"


def test_community_listing_and_applying_a_revision(a, fake):
    va = a.video()
    vtt = "WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nسلام جامعه\n"
    fake.community[YT] = {"video": 5, "tracks": {"fa": {"id": 11, "revisions": [
        {"id": 31, "parent_id": None, "author": {"id": 1, "name": "Ali"}, "stars_count": 5, "stars_average": 4.8, "score": 0.8, "size": 50, "is_default": True, "meta": {"model": "gemini"}},
        {"id": 32, "parent_id": 31, "author": None, "stars_count": 1, "stars_average": 3.0, "score": 0.2, "size": 60, "is_default": False, "meta": None}],
        "content": {31: vtt, 32: vtt.replace("جامعه", "دیگر")}}}}
    listing = a.hub.community.listing(va)
    assert listing["available"] and [r["id"] for r in listing["tracks"]["fa"]["revisions"]] == [31, 32]
    assert listing["tracks"]["fa"]["has_local"] is False
    assert a.hub.community.apply(va, "fa", None) == {"lang": "fa", "revision_id": 31}
    assert a.lib.load_subtitle(va, "fa")[0].text == "سلام جامعه" and a.lib.subtitle_info(va, "fa")["kind"] == "community"
    a.hub.community.apply(va, "fa", 32)
    assert a.hub.community.listing(va)["tracks"]["fa"]["selected_revision_id"] == 32 and fake.selections[-1] == (11, 32)
    a.run("UPDATE videos SET private=1 WHERE id=?", va)
    assert a.hub.community.listing(va)["reason"] == "disabled"
    a.sync()
    assert fake.uploads == [], "a community track is never shared again"


def test_community_listing_reasons(a, fake):
    local = a.lib.add_local_video("x", 1.0, "f.mp4")
    assert a.hub.community.listing(local)["reason"] == "no_youtube"
    va = a.video()
    assert a.hub.community.listing(va)["reason"] == "none"
    a.reachable = False
    a.site._last = None
    assert a.hub.community.listing(va)["reason"] == "offline"


# ---- security ---------------------------------------------------------------------------------------------------
def test_token_is_private_and_never_logged(a, caplog, fake):
    a.run("INSERT INTO known_words(lemma) VALUES('log')")
    with caplog.at_level("DEBUG"):
        a.sync()
    assert "tok-1" not in caplog.text
    assert "tok-1" not in json.dumps(a.hub.status())
    assert a.settings.masked_secrets().keys() == {"openrouter_api_key", "gemini_api_key"}
    with pytest.raises(KeyError):
        a.settings.set_secret("anything_else", "x")


def test_no_request_without_a_token(tmp_path, fake):
    d = Device(tmp_path, "anon", fake)
    with pytest.raises(HubAuthError):
        d.hub.client.request("GET", "/api/v1/me")
    d.sync()
    assert fake.calls == []


def test_dev_override_only_from_environment(monkeypatch):
    from pardeh.services.hub.servers import configured_servers
    from pardeh import brand
    assert configured_servers() == brand.SERVERS
    monkeypatch.setenv("OLY_HUB_URL", "http://127.0.0.1:8080")
    assert configured_servers() == ("http://127.0.0.1:8080",)
    monkeypatch.setenv("OLY_HUB_URL", "http://evil.example")  # plain http to a non-loopback host is refused
    assert configured_servers() == brand.SERVERS
    monkeypatch.setenv("OLY_HUB_URL", "https://user:pw@pisheyar.com/")
    assert configured_servers() == brand.SERVERS


def test_migration_is_idempotent_and_keeps_data(tmp_path):
    cfg = AppConfig(data_dir=tmp_path / "m")
    db = Database(cfg.db_path)
    with db.tx() as c:
        c.execute("INSERT INTO videos(title,youtube_id) VALUES('t','zzzzzzzzzzz')")
    db2 = Database(cfg.db_path)
    db2.ensure_schema()
    with db2.connect() as c:
        assert c.execute("SELECT private, no_sync FROM videos").fetchone()["private"] == 0
        assert c.execute("SELECT COUNT(*) n FROM sqlite_master WHERE type='trigger' AND name LIKE 'hub_%'").fetchone()["n"] > 10
        assert isinstance(c, sqlite3.Connection)


# ---- HTTP API ------------------------------------------------------------------------------------------------------
def test_api_signin_flow_stores_the_token_privately(tmp_path, sample_mp4, fake):
    import time
    from fastapi.testclient import TestClient
    from pardeh.api.app import create_app
    from .conftest import FakeDownloader, FakeStt, FakeTranslator
    cfg = AppConfig(data_dir=tmp_path / "api")
    fake.issue_token = "tok-api-0123456789"
    fake.valid_tokens[fake.issue_token] = fake.valid_tokens["tok-1"]
    app = create_app(cfg, FakeDownloader(sample_mp4), lambda: FakeStt(), lambda: FakeTranslator(), site_probe=lambda u: True, hub_transport=fake.transport())
    with TestClient(app) as client:
        st = client.get("/api/hub/status").json()
        assert st["signed_in"] is False and st["signin"]["phase"] == "idle"
        r = client.post("/api/hub/signin")
        assert r.status_code == 202 and r.json()["user_code"] == "BCDF-2345" and r.json()["verification_uri"].startswith("https://pisheyar.com/device?code=")
        deadline = time.time() + 15
        while time.time() < deadline and not client.get("/api/hub/status").json()["signed_in"]:
            time.sleep(0.2)
        st = client.get("/api/hub/status").json()
        assert st["signed_in"] and st["account"]["email"] == "s@example.com" and st["signin"]["phase"] == "idle"
        blob = json.dumps(st) + client.get("/api/settings").text
        assert "tok-api" not in blob
        assert (cfg.data_dir / "secrets.json").read_text("utf-8").count("tok-api-0123456789") == 1
        assert client.put("/api/settings/secret", json={"key": "hub_token", "value": "x"}).status_code == 422  # not writable through the API
        assert client.post("/api/hub/sync").status_code == 202
        client.post("/api/hub/signout")
        assert client.get("/api/hub/status").json()["signed_in"] is False
        assert "tok-api" not in (cfg.data_dir / "secrets.json").read_text("utf-8") and "tok-api-0123456789" not in fake.valid_tokens


def test_api_video_privacy_flags(env):
    vid = env.post("/api/downloads", json={"url": "https://www.youtube.com/watch?v=abcdefghijk"})
    assert vid.status_code == 202
    v = env.svc.lib.upsert_youtube_video("zzzzzzzzzzz", "T", 1.0, "https://youtu.be/zzzzzzzzzzz")
    r = env.patch(f"/api/videos/{v}", json={"private": True, "no_sync": True}).json()
    assert r["private"] is True and r["no_sync"] is True
    assert env.patch(f"/api/videos/{v}", json={"private": False}).json()["no_sync"] is True
    assert env.get("/api/settings").json()["settings"]["share_subtitles"] is True


def test_api_hub_routes_are_loopback_only(env):
    env.cookies.set("x", "y")
    r = env.get("/api/hub/status", headers={"x-forwarded-for": "8.8.8.8"})
    assert r.status_code == 200  # the test client is loopback; a LAN peer is refused by the dependency (see below)
    from pardeh.api.guard import local_only as _local_only
    from fastapi import HTTPException
    class Req:  # noqa: D401
        client = type("C", (), {"host": "192.168.1.20"})()
    with pytest.raises(HTTPException) as e:
        _local_only(Req())
    assert e.value.status_code == 403


# ---- library pull is never lost (cursor only moves past finished items) ------------------------------------------
def test_failed_track_fetch_keeps_the_cursor_and_is_retried(a, b, monkeypatch):
    va, vb = a.video(), b.video()
    a.subtitle(va, "en", "generated", "Hello")
    a.sync()
    real = b.hub._fetch_track

    def failing(*args):
        raise HubUnavailable("down")

    monkeypatch.setattr(b.hub, "_fetch_track", failing)
    b.sync()
    assert b.sql("SELECT 1 FROM subtitles WHERE video_id=?", vb) == [] and b.hub.store.get("lib_cursor", "0") == "0"
    monkeypatch.setattr(b.hub, "_fetch_track", real)
    b.sync()
    assert [s["lang"] for s in b.sql("SELECT lang FROM subtitles WHERE video_id=?", vb)] == ["en"]


def test_item_for_a_video_downloaded_later_is_applied_after_the_download(a, b):
    va = a.video()
    a.subtitle(va, "en", "generated", "Hello")
    a.sync()
    b.sync()  # b does not have the video yet: nothing to attach, the item is remembered
    assert b.sql("SELECT 1 FROM subtitles") == []
    vb = b.video()
    b.sync()
    assert [s["lang"] for s in b.sql("SELECT lang FROM subtitles WHERE video_id=?", vb)] == ["en"]


# ---- account switching and sign-in safety ------------------------------------------------------------------------
def test_sign_in_is_refused_while_signed_in_and_pages_are_https(a):
    from pardeh.domain.errors import Conflict
    with pytest.raises(Conflict):
        a.hub.auth.start()
    page = a.hub.auth._page("http://pisheyar.com/device", "ABCD-2345")
    assert page.startswith("https://")


def test_token_is_stored_only_after_the_account_is_bound(tmp_path, fake):
    d = Device(tmp_path, "c", fake)
    order: list[str] = []
    real_bind, real_set = d.hub.engine.bind_account, d.settings.set_secret
    d.hub.engine.bind_account = lambda account_id: (order.append("bind"), real_bind(account_id))[1]
    d.settings.set_secret = lambda key, value: (order.append("secret:" + ("set" if value else "clear")), real_set(key, value))[1]
    fake.issue_token = "tok-1"
    from pardeh.services.hub.auth import _Flow
    flow = _Flow("d", "U", "u", time.time() + 100, 1.0)
    d.hub.auth._flow = flow
    assert d.hub.auth._complete(flow, "tok-1")
    assert order[:2] == ["bind", "secret:set"], order


def test_cancelled_flow_never_stores_a_token(tmp_path, fake):
    d = Device(tmp_path, "c", fake)
    from pardeh.services.hub.auth import _Flow
    flow = _Flow("d", "U", "u", time.time() + 100, 1.0)
    d.hub.auth._flow = flow
    flow.cancel.set()
    assert d.hub.auth._complete(flow, "tok-1")
    assert d.settings.secret("hub_token") == ""


def test_unknown_push_rejections_are_bounded_and_surface_an_error(a):
    from pardeh.services.hub.errors import HubRejected
    from pardeh.services.hub.schemas import Rejected, SyncPushResult
    va = a.video()
    a.run("INSERT INTO bookmarks(video_id,at_ms,note) VALUES(?,100,'n')", va)
    a.hub.engine.collect()
    row = next(r for r in a.hub.store.outbox(("bookmarks",), 10))
    result = SyncPushResult(rejected=[Rejected(collection=row.collection, record_id=row.record_id, reason="weird")])
    for _ in range(4):
        a.hub.engine._acknowledge([(row, {})], result)
        assert a.hub.store.outbox(("bookmarks",), 10)  # still queued
    with pytest.raises(HubRejected):
        a.hub.engine._acknowledge([(row, {})], result)
    assert not a.hub.store.outbox(("bookmarks",), 10)
