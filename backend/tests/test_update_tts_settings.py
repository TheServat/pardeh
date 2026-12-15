"""Settings for desktop updates and system-voice pronunciation, and the guard rails of the update configuration."""
from __future__ import annotations

import json
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
CONF = json.loads((ROOT / "desktop/src-tauri/tauri.conf.json").read_text("utf-8"))


def test_defaults_download_updates_and_use_the_system_voice(env):
    s = env.get("/api/settings").json()["settings"]
    assert s["auto_update"] is True
    assert (s["tts_voice"], s["tts_rate"], s["tts_accent"], s["tts_pause_video"]) == ("", 1.0, "", False)


def test_speech_and_update_settings_round_trip(env):
    patch = {"auto_update": False, "tts_voice": "Microsoft Zira", "tts_rate": 1.5, "tts_accent": "gb", "tts_pause_video": True}
    assert env.put("/api/settings", json=patch).status_code == 200
    s = env.get("/api/settings").json()["settings"]
    assert {k: s[k] for k in patch} == patch


@pytest.mark.parametrize("bad", [{"tts_rate": 0.1}, {"tts_rate": 5}, {"tts_accent": "au"}, {"tts_voice": "x" * 301}, {"auto_update": "maybe"}])
def test_invalid_speech_settings_are_refused(env, bad):
    assert env.put("/api/settings", json=bad).status_code == 422
    assert env.get("/api/settings").json()["settings"]["tts_rate"] == 1.0  # nothing was half-saved


def test_foreign_page_cannot_change_speech_settings(env):
    assert env.put("/api/settings", json={"tts_rate": 2}, headers={"X-Oly-Client": ""}).status_code == 403


def test_updater_config_is_signed_https_and_github_only():
    updater = CONF["plugins"]["updater"]
    assert updater["pubkey"].strip(), "unsigned updates must never be installable"
    assert updater["endpoints"] == ["https://github.com/TheServat/pardeh/releases/latest/download/latest.json"]
    assert updater["windows"]["installMode"] == "passive"
    assert CONF["bundle"]["createUpdaterArtifacts"] is True


def test_webview_ipc_is_limited_to_loopback_and_named_commands():
    cap = json.loads((ROOT / "desktop/src-tauri/capabilities/app.json").read_text("utf-8"))
    assert all(u.startswith(("http://127.0.0.1:", "http://localhost:")) for u in cap["remote"]["urls"])
    assert not any(p.startswith(("core:", "updater:", "shell:", "fs:")) for p in cap["permissions"])  # app commands only
    assert "dangerousRemoteDomainIpcAccess" not in json.dumps(CONF)


def test_no_private_key_material_in_the_repository():
    for path in [ROOT / "desktop/src-tauri/tauri.conf.json", ROOT / ".github/workflows/release.yml"]:
        text = path.read_text("utf-8")
        assert "RWRTY0Iy" not in text  # base64 prefix of a minisign secret key
        assert "untrusted comment: minisign encrypted secret key" not in text


# ---- the update manifest written by the release workflow ---------------------------------------------------------------
def _manifest(tmp_path, platforms, *extra):
    import subprocess, sys
    for target, suffix in platforms:
        (tmp_path / f"Oly_0.2.0_{target}{suffix}.sig").write_text("SIGNATURE-" + target)
    return subprocess.run([sys.executable, str(ROOT / "scripts/make_latest_json.py"), "--assets", str(tmp_path), "--repo", "TheServat/pardeh",
                           "--tag", "v0.2.0", *extra], capture_output=True, text=True)


ALL = [("windows-x64", "-setup.exe"), ("macos-arm64", ".app.tar.gz"), ("macos-x64", ".app.tar.gz"), ("linux-x64", ".AppImage")]


def test_manifest_lists_every_platform_with_its_signature_over_https(tmp_path):
    notes = tmp_path / "notes.txt"
    notes.write_text("- faster\n- fixes")
    out = _manifest(tmp_path, ALL, "--notes-file", str(notes))
    assert out.returncode == 0, out.stderr
    manifest = json.loads(out.stdout)
    assert manifest["version"] == "0.2.0" and manifest["notes"] == "- faster\n- fixes"
    assert set(manifest["platforms"]) == {"windows-x86_64", "darwin-aarch64", "darwin-x86_64", "linux-x86_64"}
    for entry in manifest["platforms"].values():
        assert entry["url"].startswith("https://github.com/TheServat/pardeh/releases/download/v0.2.0/")
        assert entry["signature"].startswith("SIGNATURE-")


def test_manifest_refuses_to_leave_a_platform_unsigned(tmp_path):
    out = _manifest(tmp_path, ALL[:3])
    assert out.returncode == 3 and out.stdout == "" and "linux-x86_64" in out.stderr
    assert _manifest(tmp_path, ALL[:3], "--allow-partial").returncode == 0


def test_manifest_needs_at_least_one_signature(tmp_path):
    assert _manifest(tmp_path, [], "--allow-partial").returncode == 3


def test_csp_lets_the_desktop_page_reach_the_shell_ipc_and_nothing_else():
    from pardeh.api.guard import SECURITY_HEADERS
    connect = [d for d in SECURITY_HEADERS["Content-Security-Policy"].split(";") if d.strip().startswith("connect-src")][0].split()
    assert connect[1:] == ["'self'", "ipc:", "http://ipc.localhost"]
