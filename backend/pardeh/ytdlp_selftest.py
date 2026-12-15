"""`--selftest-ytdlp <release dir> [expected version]`: prove a downloaded yt-dlp release works before it is switched on.

Runs in a throw-away process started with the engine's own interpreter (the frozen executable in the installed app), so it
sees the same bundled libraries and import rules as the real engine and a crash or hang cannot touch the running one.
Prints one JSON line and exits 0 only when the release was the copy that got imported and can build a YoutubeDL object.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


def run(argv: list[str]) -> int:
    release = Path(argv[0]).resolve()
    expected = argv[1] if len(argv) > 1 else ""
    try:
        from .adapters.ytdlp_override import install_finder
        install_finder(release)
        import importlib
        yt = importlib.import_module("yt_dlp")
        version = importlib.import_module("yt_dlp.version").__version__
        if not str(yt.__file__).startswith(str(release)):
            raise ImportError("the release directory did not take precedence over the bundled copy")
        if expected and version != expected:
            raise ImportError(f"expected version {expected}, found {version}")
        names = [ie.IE_NAME for ie in importlib.import_module("yt_dlp.extractor").gen_extractor_classes()]
        if "youtube" not in names:
            raise ImportError("the YouTube extractor is missing")
        if (release / "yt_dlp_ejs").is_dir():
            ejs = importlib.import_module("yt_dlp_ejs")
            if not str(ejs.__file__).startswith(str(release)):
                raise ImportError("the challenge solver did not come from the release")
        yt.YoutubeDL({"quiet": True, "no_warnings": True}).close()
        print(json.dumps({"ok": True, "version": version, "extractors": len(names)}))
        return 0
    except Exception as e:  # noqa: BLE001 - every failure is a "do not install" verdict
        print(json.dumps({"ok": False, "error": f"{type(e).__name__}: {e}"[:300]}))
        return 1


if __name__ == "__main__":
    raise SystemExit(run(sys.argv[1:]))
