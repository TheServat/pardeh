"""PyInstaller entry point (the frozen equivalent of `python -m pardeh.main`)."""
import sys
from multiprocessing import freeze_support

if __name__ == "__main__":
    freeze_support()
    if "--selftest-ytdlp" in sys.argv[1:]:  # fast path: skip importing the whole engine just to validate a downloader release
        from pardeh.ytdlp_selftest import run
        raise SystemExit(run([a for a in sys.argv[1:] if a != "--selftest-ytdlp"]))
    from pardeh.main import main
    main()
