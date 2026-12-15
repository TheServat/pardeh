"""The companion browser extension: where its files are, which browsers are installed, how to open them.

Nothing here takes a path, command or URL from the client. The extension folder comes from the app's own install, the
browser programs from the registry or fixed install locations, and the pages opened are the fixed constants below
(plus the local pairing page the engine builds itself).
"""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from ..runtime import bundle_dir, env, is_frozen

log = logging.getLogger("pardeh.browserext")

# Store pages. Empty until the extension is published there; once a URL is set, "Install browser extension" opens the
# store page in that browser (one click). Brave uses the Chrome Web Store. See extension/README.md.
STORE_URLS: dict[str, str] = {"chrome": "", "edge": "", "firefox": ""}
XPI_NAME = "oly-cookies.xpi"  # signed Firefox build, placed in the extension folder by the release (scripts/sign_firefox_ext.py)


@dataclass(frozen=True)
class BrowserDef:
    id: str
    name: str
    kind: str  # "chromium" | "firefox"
    store: str  # key in STORE_URLS
    extensions_page: str
    exe_names: tuple[str, ...]
    win_paths: tuple[str, ...]  # relative to ProgramFiles, ProgramFiles(x86) or LocalAppData


BROWSERS: tuple[BrowserDef, ...] = (
    BrowserDef("chrome", "Chrome", "chromium", "chrome", "chrome://extensions", ("chrome.exe",), (r"Google\Chrome\Application\chrome.exe",)),
    BrowserDef("edge", "Edge", "chromium", "edge", "edge://extensions", ("msedge.exe",), (r"Microsoft\Edge\Application\msedge.exe",)),
    BrowserDef("brave", "Brave", "chromium", "chrome", "brave://extensions", ("brave.exe",), (r"BraveSoftware\Brave-Browser\Application\brave.exe",)),
    BrowserDef("firefox", "Firefox", "firefox", "firefox", "about:debugging#/runtime/this-firefox", ("firefox.exe",), (r"Mozilla Firefox\firefox.exe",)),
)
_BY_ID = {b.id: b for b in BROWSERS}
_UNIX_NAMES = {"chrome": ("google-chrome", "google-chrome-stable", "chromium"), "edge": ("microsoft-edge",), "brave": ("brave-browser", "brave"), "firefox": ("firefox",)}
_MAC_APPS = {"chrome": "Google Chrome", "edge": "Microsoft Edge", "brave": "Brave Browser", "firefox": "Firefox"}


def extension_dir() -> Path | None:
    """The folder of the shipped extension (the one with manifest.json), or None when this build does not include it."""
    candidates: list[Path] = []
    if override := env("EXTENSION_DIR"):
        candidates.append(Path(override))
    if is_frozen():
        candidates += [bundle_dir().parent / "extension", bundle_dir() / "extension"]  # Tauri resource next to the engine folder
    else:
        candidates.append(Path(__file__).resolve().parents[3] / "extension")
    return next((c for c in candidates if (c / "manifest.json").is_file()), None)


def xpi_path(folder: Path | None) -> Path | None:
    p = folder / XPI_NAME if folder else None
    return p if p and p.is_file() else None


def _registry_exe(name: str) -> str | None:
    if sys.platform != "win32":
        return None
    import winreg
    key = rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{name}"
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, key) as k:
                value, _ = winreg.QueryValueEx(k, "")
                if value and Path(value.strip('"')).is_file():
                    return value.strip('"')
        except OSError:
            continue
    return None


def find_browser(b: BrowserDef) -> str | None:
    """Path of the browser program, or None when it is not installed. A registry read and a few file checks: cheap."""
    if sys.platform == "win32":
        for name in b.exe_names:
            if (exe := _registry_exe(name)):
                return exe
        roots = [os.environ.get(v) for v in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")]
        for root in filter(None, roots):
            for rel in b.win_paths:
                if (Path(root) / rel).is_file():
                    return str(Path(root) / rel)
        return None
    if sys.platform == "darwin":
        app = Path("/Applications") / f"{_MAC_APPS[b.id]}.app"
        return str(app) if app.is_dir() else None
    return next((p for n in _UNIX_NAMES[b.id] if (p := shutil.which(n))), None)


def installed_browsers() -> list[BrowserDef]:
    return [b for b in BROWSERS if find_browser(b)]


def browser_by_id(browser_id: str) -> BrowserDef | None:
    return _BY_ID.get(browser_id)


def store_url(b: BrowserDef) -> str:
    return STORE_URLS.get(b.store, "")


def launch(b: BrowserDef, target: str) -> bool:
    """Start the browser on one page (a fixed constant or an engine-built URL). False when it is not installed."""
    exe = find_browser(b)
    if not exe:
        return False
    args = ["open", "-a", exe, target] if sys.platform == "darwin" else [exe, target]
    try:
        subprocess.Popen(args, close_fds=True)  # noqa: S603 (program from the registry/known paths, target is not client input)
    except OSError as err:
        log.warning("could not start %s: %s", b.id, err)
        return False
    return True


def reveal(folder: Path) -> None:
    """Show the extension folder in the file manager (Explorer selects manifest.json inside it)."""
    if sys.platform == "win32":
        subprocess.Popen(["explorer", f"/select,{folder / 'manifest.json'}"])  # noqa: S603,S607 (fixed program, our own path)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(folder)])  # noqa: S603,S607
    else:
        subprocess.Popen(["xdg-open", str(folder)])  # noqa: S603,S607
