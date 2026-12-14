# PyInstaller spec for the Pardeh backend sidecar (onedir: faster start than onefile, no temp extraction).
# Build with `python scripts/build_sidecar.py` (it adds the frontend, deno and ffmpeg next to the result).
import importlib.util
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

datas, binaries, hiddenimports = [], [], []
for pkg in ("faster_whisper", "ctranslate2", "av", "onnxruntime", "tokenizers", "yt_dlp", "yt_dlp_ejs", "certifi"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h
hiddenimports += collect_submodules("pardeh") + collect_submodules("uvicorn") + collect_submodules("bgutil_ytdlp_pot_provider")

# yt-dlp finds plugins by scanning sys.path for a real `yt_dlp_plugins` folder, so ship it as files, not inside the PYZ.
plugins = list(importlib.util.find_spec("yt_dlp_plugins").submodule_search_locations)[0]
datas.append((plugins, "yt_dlp_plugins"))
datas.append((str(Path(SPECPATH).parent / "VERSION"), "."))  # read by pardeh/version.py

a = Analysis(
    ["pardeh_entry.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter", "pytest", "matplotlib", "IPython"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="pardeh-backend", console=True, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name="pardeh-backend", upx=False)
