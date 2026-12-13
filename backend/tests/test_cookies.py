import os

from pardeh.adapters.ytdlp import _classify
from pardeh.domain.errors import NeedsCookies

from .conftest import wait_jobs

EXT = {"Origin": "chrome-extension://abcdefghijklmnop"}
LINE = ".youtube.com\tTRUE\t/\tTRUE\t1893456000\tSID\tsecretvalue"
TXT = "# Netscape HTTP Cookie File\n" + LINE + "\n#HttpOnly_.google.com\tTRUE\t/\tTRUE\t0\tHSID\tx\n.evil.com\tTRUE\t/\tFALSE\t0\tA\tb\n"


def post(env, body=TXT, token=None, headers=EXT):
    tok = token if token is not None else env.get("/api/cookies/pairing").json()["token"]
    return env.post("/api/cookies", content=body, headers={**headers, "X-Pardeh-Token": tok})


def test_requires_extension_origin_and_token(env):
    assert post(env, headers={}).status_code == 403                                   # no origin
    assert post(env, headers={"Origin": "https://evil.example"}).status_code == 403    # web page
    assert post(env, headers={"Origin": "http://127.0.0.1:5173"}).status_code == 403   # even our own web page
    assert post(env, token="wrong").status_code == 403
    assert env.get("/api/cookies/status").json()["present"] is False


def test_stores_only_youtube_google_cookies_and_never_returns_them(env):
    r = post(env)
    assert r.status_code == 200 and r.json() == {"count": 2}
    stored = env.svc.cookies.file.read_text()
    assert "SID" in stored and "HSID" in stored and "evil.com" not in stored and "#HttpOnly_.google.com" in stored
    assert env.get("/api/cookies/status").json()["count"] == 2
    assert "secretvalue" not in env.get("/api/cookies/status").text + env.get("/api/settings").text
    if os.name != "nt":
        assert oct(env.svc.cookies.file.stat().st_mode & 0o777) == "0o600"
    assert env.delete("/api/cookies").status_code == 204
    assert not env.svc.cookies.file.exists()


def test_validates_format_and_size(env):
    assert post(env, "not a cookie file").status_code == 422
    assert post(env, ".youtube.com\tMAYBE\t/\tTRUE\t1\tn\tv").status_code == 422
    assert post(env, ".evil.com\tTRUE\t/\tTRUE\t1\tn\tv").status_code == 422   # nothing relevant left
    assert post(env, "x" * 1_200_000).status_code == 413


def test_bruteforce_is_throttled(env):
    codes = [post(env, token="bad").status_code for _ in range(12)]
    assert 429 in codes
    assert post(env).status_code == 429  # even the right token waits out the window


def test_token_rotation_invalidates_old(env):
    old = env.get("/api/cookies/pairing").json()["token"]
    new = env.post("/api/cookies/pairing/rotate").json()["token"]
    assert old != new and post(env, token=old).status_code == 403 and post(env, token=new).status_code == 200


def test_bot_check_is_classified_and_not_retried(env):
    assert isinstance(_classify(Exception("ERROR: [youtube] x: Sign in to confirm you’re not a bot.")), NeedsCookies)
    assert _classify(Exception("HTTP 500")) is None
    env.dl.needs_cookies = True
    env.post("/api/downloads", json={"url": "https://www.youtube.com/watch?v=abcdefghijk"})
    job = wait_jobs(env)[0]
    assert job["status"] == "failed" and job["message"] == "needs_cookies" and job["attempts"] == 1


def test_wizard_upload_test_and_delete(env):
    assert env.post("/api/cookies/upload", json={"text": "garbage"}).status_code == 422
    assert env.post("/api/cookies/upload", json={"text": TXT}, headers={"Origin": "https://evil.example"}).status_code == 403
    assert env.post("/api/cookies/upload", json={"text": TXT}).json() == {"count": 2}
    assert env.post("/api/cookies/test").json() == {"ok": True, "code": "ok"}
    env.dl.needs_cookies = True
    assert env.post("/api/cookies/test").json() == {"ok": False, "code": "needs_cookies"}
    assert env.post("/api/cookies/upload", json={"text": "x" * 1_100_000}).status_code == 422
