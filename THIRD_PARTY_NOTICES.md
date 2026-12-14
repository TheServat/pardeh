# Third-party notices

Oly uses these components; each keeps its own license. In the source repository they are installed from their registries
(PyPI, npm, crates.io) and are not copied. The desktop installers bundle the components marked *bundled*.

| Component | Use | License |
|---|---|---|
| [yt-dlp](https://github.com/yt-dlp/yt-dlp) | downloading | Unlicense |
| [bgutil-ytdlp-pot-provider](https://github.com/Brainicism/bgutil-ytdlp-pot-provider) | YouTube PO tokens | GPL-3.0 |
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper) | speech to text | MIT |
| [FastAPI](https://github.com/fastapi/fastapi), [Uvicorn](https://github.com/encode/uvicorn), [Pydantic](https://github.com/pydantic/pydantic), [HTTPX](https://github.com/encode/httpx) | backend | MIT / BSD-3-Clause |
| [PyAV](https://github.com/PyAV-Org/PyAV) | media decoding | BSD-3-Clause |
| [Deno](https://github.com/denoland/deno) (PyPI package) | JavaScript runtime for yt-dlp | MIT |
| [segno](https://github.com/heuer/segno) | QR codes | BSD-3-Clause |
| [Vue](https://github.com/vuejs/core), [Vite](https://github.com/vitejs/vite) | frontend | MIT |
| [Vazirmatn](https://github.com/rastikerdar/vazirmatn) via @fontsource | Persian font | SIL Open Font License 1.1 |
| [FFmpeg](https://ffmpeg.org) | media processing, called as a separate program (*bundled* in the desktop installers, see below) | LGPL-2.1+ / LGPL-3.0+ |
| [LAME](https://lame.sourceforge.io) | MP3 encoding inside the macOS ffmpeg build | LGPL-2.0+ |
| [Tauri](https://github.com/tauri-apps/tauri) and its plugins (single-instance, window-state, opener, updater) | desktop shell | MIT / Apache-2.0 |
| [PyInstaller](https://github.com/pyinstaller/pyinstaller) | freezes the backend for the installers (build tool) | GPL-2.0+ with the bootloader exception, which permits bundling in any application |
| Rust crates used by the desktop shell (`ureq`, `serde`, `thiserror`, `getrandom`, `win32job`, `libc`) | desktop shell | MIT / Apache-2.0 |

Models (Whisper, Ollama models) and online services (YouTube, Google Translate, OpenRouter, Gemini) are used under their
own terms; you are responsible for complying with them.

## FFmpeg in the desktop installers (LGPL)

The installers include unmodified FFmpeg builds (`ffmpeg` and `ffprobe`) that are licensed under the GNU Lesser General
Public License. They are built **without** `--enable-gpl` and `--enable-nonfree`. Oly runs them as separate programs
and does not link against them; you may replace the bundled files (folder `ffmpeg` next to the engine) with your own build.

* Version: FFmpeg 8.1.4. Pinned download URLs and SHA256 checksums for every platform are in
  [`packaging/ffmpeg-manifest.json`](packaging/ffmpeg-manifest.json); the release build verifies them.
* Windows and Linux: static builds from [BtbN/FFmpeg-Builds](https://github.com/BtbN/FFmpeg-Builds) (the build recipe is
  public there).
* macOS: compiled during the release build from the official source tarball with `--disable-gpl --disable-nonfree
  --enable-libmp3lame` and a static LAME 3.100.
* **Source offer:** the complete corresponding source of FFmpeg 8.1.4 is available at
  <https://ffmpeg.org/releases/ffmpeg-8.1.4.tar.xz> (LAME: <https://downloads.sourceforge.net/project/lame/lame/3.100/lame-3.100.tar.gz>).
  You can also request it by opening an issue at <https://github.com/TheServat/pardeh/issues> (the repository keeps its name).
* FFmpeg is a trademark of Fabrice Bellard, originator of the FFmpeg project. License texts:
  <https://www.gnu.org/licenses/old-licenses/lgpl-2.1.html> and <https://www.gnu.org/licenses/lgpl-3.0.html>.
