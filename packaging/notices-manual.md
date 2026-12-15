# Third-party notices (hand-maintained part)

Models and online services (YouTube, Google Translate, OpenRouter, Gemini) are used under their own terms; you are
responsible for complying with them. Components below are bundled in the desktop installers. All of them are
compatible with the GPL-3.0-or-later licence of Pisheyar (see the compatibility notes); nothing is GPL-2.0-only, non-commercial or SSPL.

| Bundled program | Use | Licence |
|---|---|---|
| [yt-dlp](https://github.com/yt-dlp/yt-dlp) (Python package) | downloading | Unlicense |
| [bgutil-ytdlp-pot-provider](https://github.com/Brainicism/bgutil-ytdlp-pot-provider) (yt-dlp plugin) | YouTube PO tokens | GPL-3.0 (compatible; one more reason Pisheyar is GPL-3.0-or-later) |
| FFmpeg (`ffmpeg`, `ffprobe` and the `libav*` libraries they load) | media processing and audio decoding for speech to text, run as separate programs | LGPL-2.1-or-later / LGPL-3.0-or-later (see below) |
| [llama.cpp](https://github.com/ggml-org/llama.cpp) `llama-server` (pinned in `packaging/llama-manifest.json`) | runs the offline translation model as a separate program | MIT |
| [tinyasr](https://github.com/dkaraush/tinyasr) (vendored source in `engines/tinyasr-cli/vendor/tinyasr`, commit `25cfa0b2a486b4f72b5fd59fdd8c86367a8870b6`), built into the `oly-tinyasr` helper | runs the tinyasr speech models, as a separate program | GPL-3.0-or-later (the same licence as Pisheyar; the helper source is `engines/tinyasr-cli` in this repository) |
| [Deno](https://github.com/denoland/deno) (PyPI package) | JavaScript runtime for yt-dlp | MIT (its dependencies, including V8, keep their licences: <https://github.com/denoland/deno/blob/main/LICENSE.md>) |
| [CTranslate2](https://github.com/OpenNMT/CTranslate2) | runs the speech models | MIT. Its Windows wheel also ships Intel's OpenMP runtime `libiomp5md.dll` (Intel redistribution terms, redistribution of the unmodified binary is permitted). NVIDIA's `cudnn64_9.dll` is removed from the installer by `backend/pardeh.spec` |
| [ONNX Runtime](https://github.com/microsoft/onnxruntime) | voice activity detection | MIT |
| [Vazirmatn](https://github.com/rastikerdar/vazirmatn) via @fontsource | Persian font | SIL Open Font License 1.1 |
| [Tauri](https://github.com/tauri-apps/tauri) and its plugins | desktop shell | MIT / Apache-2.0 |
| [PyInstaller](https://github.com/pyinstaller/pyinstaller) bootloader | freezes the backend | GPL-2.0-or-later with the bootloader exception, which permits bundling in any application |

The CUDA libraries (NVIDIA cuBLAS and cuDNN, proprietary NVIDIA licence) are **not** bundled; GPU speech recognition needs a source
install with the optional `cuda` extra, where the user installs them. Codec patents are not covered by the GPL: FFmpeg's H.264/H.265
code may be subject to patent licensing in some countries. (faster-whisper's PyAV dependency is not shipped.)

## Source offer for the GPL parts

The complete corresponding source of Pisheyar is <https://github.com/TheServat/pardeh> (a tag per release). The GPL parts of the bundle are Pisheyar itself, the `oly-tinyasr` helper and the bgutil plugin, all in this repository or at the
links above. You can also ask for any of it by opening an issue at <https://github.com/TheServat/pardeh/issues>; this offer is valid for
at least three years after the release you received. Installers carry the full text of the GPL in `LICENSE`.

## FFmpeg in the desktop installers (LGPL)

The installers include unmodified FFmpeg builds (`ffmpeg` and `ffprobe`) that are licensed under the GNU Lesser General
Public License. They are built **without** `--enable-gpl` and `--enable-nonfree`. Pisheyar runs them as separate programs
and does not link against them; you may replace the bundled files (folder `ffmpeg` next to the engine) with your own build.

* Version: FFmpeg 8.1.4. Pinned download URLs and SHA256 checksums for every platform are in
  [`packaging/ffmpeg-manifest.json`](packaging/ffmpeg-manifest.json); the release build verifies them.
* Windows: the shared build (`ffmpeg.exe` and `ffprobe.exe` over one set of `libav*.dll` in the same folder, which you may replace too) from [BtbN/FFmpeg-Builds](https://github.com/BtbN/FFmpeg-Builds). Linux: the static build from [BtbN/FFmpeg-Builds](https://github.com/BtbN/FFmpeg-Builds) (the build recipe is
  public there).
* macOS: compiled during the release build from the official source tarball with `--disable-gpl --disable-nonfree
  --enable-libmp3lame` and a static LAME 3.100.
* **Source offer:** the complete corresponding source of FFmpeg 8.1.4 is available at
  <https://ffmpeg.org/releases/ffmpeg-8.1.4.tar.xz> (LAME: <https://downloads.sourceforge.net/project/lame/lame/3.100/lame-3.100.tar.gz>).
  You can also request it by opening an issue at <https://github.com/TheServat/pardeh/issues> (the repository keeps its name).
* FFmpeg is a trademark of Fabrice Bellard, originator of the FFmpeg project. License texts:
  <https://www.gnu.org/licenses/old-licenses/lgpl-2.1.html> and <https://www.gnu.org/licenses/lgpl-3.0.html>.

## Downloadable models (not part of the installers)

Pisheyar does not ship any model. The user downloads each one (from Hugging Face, and the tinyasr model from the pinned commit of its GitHub repository) inside the app (Settings > Local models); the exact
revisions and SHA256 checksums are pinned in `backend/pardeh/services/localmodels/catalog.py`. See [docs/models.md](docs/models.md).

| Model | Use | Licence |
|---|---|---|
| [tinyasr `en-fa`](https://github.com/dkaraush/tinyasr) recognition model (Persian and English) with its Silero VAD file | speech to text (the default for Persian) | GPL-3.0-or-later (code and model weights); training data YODAS v3 under CC BY 3.0 (attribution below); Silero VAD MIT |
| [Nimruz/Nava](https://huggingface.co/Nimruz/Nava) (CTranslate2 build Nava-ct2), a fine-tune of OpenAI Whisper large-v3-turbo | Persian speech to text | MIT |
| [Whisper large-v3-turbo](https://huggingface.co/mobiuslabsgmbh/faster-whisper-large-v3-turbo) and [Whisper small](https://huggingface.co/Systran/faster-whisper-small) (CTranslate2 conversions of OpenAI Whisper) | speech to text | MIT |
| [TranslateGemma 4B](https://huggingface.co/google/translategemma-4b-it) (GGUF Q4_K_M conversion by [bullerwins](https://huggingface.co/bullerwins/translategemma-4b-it-GGUF)) | offline translation | [Gemma Terms of Use](https://ai.google.dev/gemma/terms) |

**tinyasr attribution.** The tinyasr models were trained mainly on [YODAS v3](https://huggingface.co/datasets/espnet/yodas3)
(ESPnet), a corpus of Creative Commons-licensed YouTube audio published under
[CC BY 3.0](https://creativecommons.org/licenses/by/3.0/); the per-source credits are on the dataset card. Voice activity detection
uses [Silero VAD](https://github.com/snakers4/silero-vad) (MIT, Copyright (c) 2020-present Silero Team). The recognizer and the
model weights are by the tinyasr project (<https://github.com/dkaraush/tinyasr>, GPL-3.0-or-later); the licence text is `LICENSE-tinyasr`
next to the helper in the installer and in the repository. Pisheyar shows this attribution next to the model before you download it.

**Gemma notice.** Gemma is provided under and subject to the Gemma Terms of Use found at ai.google.dev/gemma/terms.
Use of TranslateGemma is subject to the [Gemma Prohibited Use Policy](https://ai.google.dev/gemma/prohibited_use_policy). Pisheyar does not
redistribute the model weights; each user downloads them and accepts these terms. Anyone who redistributes the weights
must follow section 3.1 of the Terms (include the Terms, this notice and the use restrictions, and mark modified files).
Outputs are not claimed by Google. Gemma and Google are trademarks of Google LLC; Pisheyar is not affiliated with or endorsed by Google.
