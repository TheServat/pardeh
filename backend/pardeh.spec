# PyInstaller spec for the Pardeh backend sidecar (onedir: faster start than onefile, no temp extraction).
# Build with `python scripts/build_sidecar.py` (it adds the frontend, deno and ffmpeg next to the result).
import hashlib
import importlib.util
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

# collect_submodules("pardeh") imports the package in a child process that does not see `pathex`; without this it finds only the
# top package and every module loaded by name at run time (pardeh.mcp.capabilities.*) is left out of the bundle.
sys.path.insert(0, SPECPATH)

datas, binaries, hiddenimports = [], [], []
for pkg in ("faster_whisper", "ctranslate2", "onnxruntime", "tokenizers", "yt_dlp", "yt_dlp_ejs", "certifi", "mcp", "jsonschema", "jsonschema_specifications", "referencing"):
    # mcp.cli exits on import without the optional typer extra (the build env has no typer), which aborts the whole collection.
    d, b, h = collect_all(pkg, filter_submodules=lambda name: pkg != "mcp" or not name.startswith("mcp.cli"))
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
    # Ship the compiled modules as plain files instead of one zlib archive inside the .exe: the installer's LZMA cannot compress
    # data that is already compressed, so this makes the installer about 12 MB smaller (the installed size grows by ~25 MB).
    noarchive=True,
    excludes=["tkinter", "pytest", "matplotlib", "IPython",
              # PyAV only decodes audio for faster-whisper, and pardeh.adapters.pcm does that with the bundled ffmpeg. Leaving it out
              # drops a second FFmpeg with every video encoder (x264, x265, AV1, VP9): about 75 MB installed, 21 MB compressed.
              "av",
              # Optional accelerator of the Hugging Face client's downloads. The app downloads models with its own verified fetcher and
              # never calls that client, so the 10 MB native module would only be dead weight.
              "hf_xet",
              # ONNX Runtime tooling for converting and quantising models: only the inference runtime (capi) is used for VAD.
              "onnxruntime.transformers", "onnxruntime.quantization", "onnxruntime.tools", "onnxruntime.datasets"],
)
# NVIDIA's cuDNN stub ships inside the ctranslate2 Windows wheel. It is proprietary and only used for GPU speech recognition,
# which needs the user's own CUDA install anyway: leave it out (the CPU path does not load it).
a.binaries = [b for b in a.binaries if not Path(b[0]).name.lower().startswith("cudnn")]


def drop_duplicate_libraries(entries):
    """PyInstaller finds a wheel's native libraries twice: as dependencies of the extension modules (placed at the bundle root,
    where the DLL search already looks) and again through collect_all next to the package (av.libs/, numpy.libs/, ctranslate2/).
    Keep one byte-identical copy per library, the one nearest the root, and drop the others (about 160 MB of the installed size)."""
    def depth(dest):
        return dest.replace("\\", "/").count("/")

    digests = {}  # entry index -> content hash, for the libraries only
    for i, entry in enumerate(entries):
        if entry[0].lower().endswith(".dll") and Path(entry[1]).is_file():
            digests[i] = hashlib.sha256(Path(entry[1]).read_bytes()).hexdigest()
    keep = {}  # content hash -> index of the copy to keep
    for i, digest in digests.items():
        if digest not in keep or depth(entries[i][0]) < depth(entries[keep[digest]][0]):
            keep[digest] = i
    return [e for i, e in enumerate(entries) if i not in digests or keep[digests[i]] == i]


a.binaries = drop_duplicate_libraries(a.binaries)
# collect_all copies whole package folders as data; the ONNX Runtime conversion and quantisation tools are never imported (see excludes).
a.datas = [d for d in a.datas if not d[0].replace("\\", "/").startswith(
    ("onnxruntime/transformers/", "onnxruntime/quantization/", "onnxruntime/tools/", "onnxruntime/datasets/"))]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="pardeh-backend", console=True, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name="pardeh-backend", upx=False)
