"""Automatic pairing of the browser extension: one-time code, origin checks, throttling, connection status."""
import time

from pardeh.services import browserext
from pardeh.services.cookies import CODE_TTL

from .test_cookies import EXT, LINE, TXT
from .test_desktop import TOKEN, _client


def new_code(env) -> str:
    url = env.post("/api/extension/pair", json={}).json()["url"]
    assert url.startswith("http://127.0.0.1:") and "/oly-pair#" in url
    return url.split("#", 1)[1]


def redeem(env, code, headers=EXT):
    return env.post("/api/cookies/redeem", json={"code": code}, headers=headers)


def test_code_is_single_use_and_returns_the_token(env):
    code = new_code(env)
    r = redeem(env, code)
    assert r.status_code == 200 and r.json()["token"] == env.get("/api/cookies/pairing").json()["token"]
    assert redeem(env, code).status_code == 403  # a replay finds nothing
    assert env.get("/api/extension").json()["link"]["connected"] is True


def test_only_the_extension_origin_can_redeem(env):
    code = new_code(env)
    for h in ({}, {"Origin": "https://evil.example"}, {"Origin": "http://127.0.0.1:5173"}):
        assert redeem(env, code, h).status_code == 403
    assert redeem(env, "made-up", EXT).status_code == 403
    assert redeem(env, code).status_code == 403  # a wrong-origin try burns the code: only the real extension is left to ask again


def test_code_expires(env, monkeypatch):
    code = new_code(env)
    real = time.monotonic
    monkeypatch.setattr("pardeh.services.cookies.time.monotonic", lambda: real() + CODE_TTL + 1)
    assert redeem(env, code).status_code == 403


def test_guessing_is_throttled(env):
    codes = [redeem(env, f"guess{i}").status_code for i in range(12)]
    assert codes[:10] == [403] * 10 and codes[10:] == [429, 429]
    assert redeem(env, new_code(env)).status_code == 429  # even a real code waits out the window


def test_outstanding_codes_are_bounded(env):
    first = new_code(env)
    for _ in range(6):
        new_code(env)
    assert redeem(env, first).status_code == 403  # the oldest was dropped


def test_status_tracks_cookies_and_rotation_resets_the_pairing(env):
    assert env.get("/api/extension").json()["link"] == {"connected": False, "paired_at": None, "last_seen": None, "last_cookies_at": None}
    tok = redeem(env, new_code(env)).json()["token"]
    r = env.post("/api/cookies", content=TXT, headers={**EXT, "X-Pardeh-Token": tok})
    assert r.status_code == 200
    link = env.get("/api/extension").json()["link"]
    assert link["connected"] and link["last_cookies_at"]
    env.post("/api/cookies/pairing/rotate")
    assert env.get("/api/extension").json()["link"]["connected"] is False
    assert redeem(env, new_code(env)).json()["token"] != tok


def test_pair_page_is_public_static_and_keeps_the_code_out_of_the_address_bar(tmp_path):
    c = _client(tmp_path, launch_token=TOKEN)
    page = c.get("/oly-pair")
    assert page.status_code == 200 and "/oly-pair.js" in page.text and "<script>" not in page.text  # CSP: no inline script
    js = c.get("/oly-pair.js")
    assert js.status_code == 200 and "history.replaceState" in js.text and TOKEN not in page.text + js.text
    # engine endpoints that start programs or reveal state still need the launch token
    assert c.post("/api/extension/pair", json={}).status_code == 401
    assert c.get("/api/extension").status_code == 401
    assert c.post("/api/cookies/redeem", json={"code": "x"}, headers=EXT).status_code == 403  # reaches the handler, refused


def test_pair_opens_the_url_in_a_detected_browser_in_desktop_mode(tmp_path, monkeypatch):
    launched = []
    monkeypatch.setattr("pardeh.services.browserext.launch", lambda b, target: launched.append((b.id, target)) or True)
    c = _client(tmp_path, launch_token=TOKEN)
    h = {"x-pardeh-token": TOKEN}
    assert c.post("/api/extension/pair", json={"browser": "edge"}, headers=h).json() == {"opened": True}
    assert launched[0][0] == "edge" and "/oly-pair#" in launched[0][1] and launched[0][1].startswith("http://127.0.0.1:")
    assert c.post("/api/extension/pair", json={"browser": "nope"}, headers=h).status_code == 422


def test_open_uses_only_fixed_targets(tmp_path, monkeypatch):
    launched = []
    monkeypatch.setattr("pardeh.services.browserext.launch", lambda b, target: launched.append((b.id, target)) or True)
    ext = tmp_path / "ext"; ext.mkdir(); (ext / "manifest.json").write_text("{}")
    monkeypatch.setenv("OLY_EXTENSION_DIR", str(ext))
    c = _client(tmp_path / "d", launch_token=TOKEN)
    h = {"x-pardeh-token": TOKEN}
    op = lambda **b: c.post("/api/extension/open", json=b, headers=h)  # noqa: E731
    assert op(browser="chrome").status_code == 204 and launched == [("chrome", "chrome://extensions")]
    assert op(browser="chrome", target="store").status_code == 404  # no store URL configured yet
    assert op(browser="firefox", target="xpi").status_code == 404  # no signed xpi shipped
    (ext / browserext.XPI_NAME).write_bytes(b"x")
    assert op(browser="firefox", target="xpi").status_code == 204 and launched[-1][1].startswith("file:///")
    assert op(browser="chrome", target="xpi").status_code == 404  # only Firefox takes the xpi
    monkeypatch.setitem(browserext.STORE_URLS, "edge", "https://microsoftedge.microsoft.com/addons/detail/x")
    assert op(browser="edge", target="store").status_code == 204 and launched[-1] == ("edge", "https://microsoftedge.microsoft.com/addons/detail/x")
    assert op(browser="x;calc").status_code == 422 and op(browser="chrome", target="https://evil.example").status_code == 422
    assert c.post("/api/extension/open", json={"browser": "chrome"}).status_code == 401


def test_info_reports_the_real_folder(tmp_path, monkeypatch):
    ext = tmp_path / "ext"; ext.mkdir(); (ext / "manifest.json").write_text("{}")
    monkeypatch.setenv("OLY_EXTENSION_DIR", str(ext))
    monkeypatch.setattr("pardeh.services.browserext.installed_browsers", lambda: [browserext.browser_by_id("edge")])
    info = _client(tmp_path / "d", launch_token=TOKEN).get("/api/extension", headers={"x-pardeh-token": TOKEN}).json()
    assert info["path"] == str(ext) and info["found"] and info["desktop"]
    assert info["browsers"] == [{"id": "edge", "name": "Edge", "kind": "chromium", "extensions_page": "edge://extensions", "store": False}]
