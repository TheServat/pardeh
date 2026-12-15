# Local models (speech to text and offline translation)

Pisheyar can run its speech and translation models on your own computer. **No model is part of the installer.** You download
each one from inside the app (Settings > Local models) when you want it, and delete it when you do not. Nothing is
ever downloaded without your click.

## The models

| Id | Role | Languages | Download | RAM (CPU, int8/Q4) | Licence | Source |
|---|---|---|---|---|---|---|
| `tinyasr-en-fa` | speech to text, **default for Persian** | Persian and English | 32 MB (35 MB on disk, plus a 2 MB VAD file) | about 140 MB measured | GPL-3.0-or-later (code and weights); training data CC BY 3.0 | [dkaraush/tinyasr](https://github.com/dkaraush/tinyasr), files pinned to commit `25cfa0b` |
| `nava-fa` | speech to text, optional higher accuracy for conversational Persian | Persian | 1.6 GB | about 2 GB (1.3 GB measured) | MIT | [Nimruz/Nava](https://huggingface.co/Nimruz/Nava), CTranslate2 build [Nimruz/Nava-ct2](https://huggingface.co/Nimruz/Nava-ct2) |
| `whisper-large-v3-turbo` | speech to text, default for English | all (multilingual) | 1.6 GB | about 2 GB (1.3 GB measured) | MIT | [mobiuslabsgmbh/faster-whisper-large-v3-turbo](https://huggingface.co/mobiuslabsgmbh/faster-whisper-large-v3-turbo) |
| `whisper-small` | speech to text | all, lower accuracy | 0.5 GB | about 1 GB | MIT | [Systran/faster-whisper-small](https://huggingface.co/Systran/faster-whisper-small) |
| `translategemma-4b` | offline translation (English and Persian) | 55 languages, Pisheyar uses en and fa | 2.5 GB (Q4_K_M) | about 3.2 GB | Gemma Terms of Use | [google/translategemma-4b-it](https://huggingface.co/google/translategemma-4b-it), GGUF by [bullerwins](https://huggingface.co/bullerwins/translategemma-4b-it-GGUF) |

The catalogue (`backend/pardeh/services/localmodels/catalog.py`) is the only source of truth: repository, **commit hash**
(never a branch), and size plus SHA256 of every file. `scripts/pin_model.py` prints the entries for a new revision.

### Why these models

* **Persian speech: tinyasr en-fa (default).** A 60 M-parameter Zipformer transducer with int4 weights from the tinyasr project (Telegram's
  offline recognizer). On our test machine it was the most accurate Persian model we could run and verify, with a download of 35 MB and about 140 MB of RAM (Nava needs about 2 GB),
  and it is the only one that gives true per-word start and end times without a second alignment pass. See
  [the evaluation](#evaluation-of-tinyasr-and-the-other-persian-options) below. It reads Persian and English only.
* **Persian speech, optional upgrade: Nava.** It is Whisper large-v3-turbo fine-tuned on 579 hours of Persian speech. Word error rate on the model
  card (greedy decoding): Common Voice 22 fa 13.2 versus 47.2 for stock large-v3-turbo, FLEURS fa 8.7 versus 19.7, and
  11.7 / 17.2 on the C1Tech / PSRB conversational and noisy sets. It writes standard Persian spelling with half-spaces.
  On the card's own comparison it is the best of the four open Persian models on the conversational and noisy sets, and second on the read-speech sets.
* **English and other languages: Whisper large-v3-turbo**, the default for English because it is more accurate there (int8 on CPU, GPU when present).
* **Weak machines: Whisper small** for other languages (below about 6 GB of RAM the app recommends it instead of the turbo model);
  for English on such a machine the app prefers tinyasr when it is installed.
* **Offline translation: TranslateGemma 4B.** Google's translation fine-tune of Gemma 3, trained for 55 languages including
  Persian. Q4_K_M keeps the file near 2.5 GB. The 12B and 27B models are better but do not fit weak machines. NLLB is not
  used: its licence (CC-BY-NC) forbids commercial use.
* The Parakeet engine is still a placeholder: Parakeet v3 has no Persian.

### Choosing automatically

`stt_model = "auto"` (default), from what is installed (`selection.auto_stt`):

| Audio language | Choice |
|---|---|
| Persian | **tinyasr** whenever it is installed. Nava only when pinned in Settings (it is a fallback in automatic mode only for an existing install without tinyasr), else a Whisper |
| English | the best installed Whisper; **tinyasr** on a weak machine (under 6 GB of RAM, or an x86 CPU without AVX2, reported by the helper) or when no Whisper is installed |
| unknown | a Whisper detects the language from the first 90 seconds, then the table above applies; with no Whisper (or on a weak machine) tinyasr runs with both languages and picks per sentence, which also covers mixed Persian and English speech |
| any other language | the best installed Whisper |

**Track language.** A generated transcript is filed under the language actually spoken (the forced language, tinyasr's per-sentence language by majority of words, or Whisper's detected language): Persian speech becomes the `fa` track, never `en`. Other languages keep the old behaviour (filed as `en`). A Persian speech video has no English track, so no en to fa translation is made (the translate job finishes with a note); fa to en translation is not supported. A manual, YouTube, edited or translated `fa` track is never overwritten by a generated one.

A pinned model (`stt_model = "<id>"`, chosen in Settings) is used as is; a pinned Nava always transcribes as Persian, and `tinyasr` is accepted
as a short name for `tinyasr-en-fa`. The old value `large-v3-turbo` means automatic. Existing settings keep working: installing tinyasr is what changes the
Persian choice, nothing is switched behind the user's back.

A job that needs a model that is not installed fails with `model_missing:<id>`. The jobs panel and the toast say so in Persian or
English and offer a button to Settings > Local models. Nothing is downloaded behind your back.

### Nava, word timestamps and long audio (tested)

The Nava card says Nava was fine-tuned without timestamp tokens and recommends pieces of at most 30 seconds.
Tested with faster-whisper 1.2.1 on the Nava-ct2 build, int8 on CPU, on FLEURS Persian clips (see the result below).

**Result.**

* **Word timestamps work.** Cross-attention alignment is unchanged by the fine-tune (`Nava-ct2/config.json` is byte-identical to the stock
  large-v3-turbo one, including `alignment_heads`). On six clips the words were monotonic, started at the speech onset found by the VAD
  and had plausible lengths (for example 0.2 to 0.8 s per word). Cues are built from them exactly as for stock Whisper.
* **Long audio must stay in windows of at most 30 s.** Silero VAD (already on) cuts the speech into such windows; on the three clips of 32 to
  36 s the text of every window was correct (word error against the FLEURS reference 17 to 32 percent before normalising
  spelling and punctuation, which the card's scorer removes, so these numbers are not comparable with the card's 8.7).
* **Flaw found and handled: hallucinated tail fragments.** Because Nava never emits timestamp tokens, faster-whisper re-decodes the last
  few tenths of a second of a window and Nava invents a short phrase there ("می‌خوام", "دیگه"; 4 of 6 clips; also with
  `without_timestamps=True` and with `hallucination_silence_threshold`). Those fragments are 0.1 to 0.5 s long with average log-probability about
  -1.0, real speech is between -0.02 and -0.13. The engine drops fragments shorter than 2 s with average log-probability below -0.8
  (`is_tail_hallucination`, Nava only).
* **Cost.** Word alignment makes Nava about 3 to 5 times slower than plain decoding (10 s versus 53 s for a 12 s clip on this CPU while other work ran).
  End to end on a 32 s clip, CPU only, int8: automatic mode (language detection with Whisper small, then Nava) 62 s, Whisper small alone 13 s.
  Whisper small garbles Persian ("پیرینستون", "گناهای"), Nava reads it correctly.
* Not done: aligning words with the stock model's heads, or segment-level timing only. They were not needed.
* On this test machine (NVIDIA T600, no CUDA libraries) `device = auto` hangs in the existing CUDA warm-up of faster-whisper
  (stalls in `encode`); CPU works. That path is older than this change; the `cuda` extra is required for GPU use (see README).

## tinyasr: engine, helper and installation

* **Helper binary, bundled.** `engines/tinyasr-cli` builds `oly-tinyasr`, a ~1 MB Rust program around the vendored tinyasr library
  (`engines/tinyasr-cli/vendor`, upstream commit `25cfa0b`, source checked against the upstream git blob hashes). It is bundled in
  the installer (`tinyasr/` next to the engine) and built from source on every release runner (Windows x64, macOS arm64 and x64,
  Linux x64: `scripts/build_tinyasr.py`), because it is tiny, so every user has Persian speech recognition as soon as the 32 MB model is
  downloaded, with no second trust decision and no download of executable code. Only the weights are downloaded, through the model manager.
  Upstream's git history carries every model (over a gigabyte), which is why the source is vendored instead of a git dependency.
* **Protocol.** `oly-tinyasr --model en-fa.tzf --vad silero_vad.onnx --audio audio.wav --lang fa|en|auto --beam 4 --threads N` (a 16 kHz
  mono WAV made by ffmpeg, or raw PCM on stdin with `--audio -`) prints JSON lines: `ready`, then per sentence a `segment` (language,
  start, end, text and its words with `s`, `e`, `t`, `j` = join flag) and a `progress`, and finally `done`. `--cpu` prints the CPU features (AVX2) used for the weak-machine check.
* **One process per job.** The backend (`adapters/tinyasr.py`) starts it with a fixed argument list (no shell), reads the lines, and kills it on cancel,
  on a stall (5 minutes without a line) or when the run exceeds 300 s plus 1.5 times the audio length; on Windows and Linux the child also
  dies with the backend. A transcript is returned only after `done`: a crash, a truncated stream or a timeout raises a clear error
  (`engine_crashed`, `engine_timeout`, ...) and nothing is saved as a finished subtitle.
* **Cues.** Words keep the engine's true start and end times and go through the same `segment_words` as Whisper words (sentence ends, long
  pauses, 42 characters per line, two lines, 6 s).
* **Installation.** The model manager downloads the two gzipped upstream files (`models/en-fa.tzf.gz`, `models/silero_vad.onnx.gz`) from
  `raw.githubusercontent.com` at the pinned commit, verifies size and SHA256 of the archive, unpacks with a size cap, verifies the unpacked file again
  and publishes the folder atomically, like every other model. The licence (GPL-3.0-or-later) and the data attribution (YODAS v3, CC BY 3.0) are shown with the model before the download.
* **Licence.** tinyasr's code and model weights are GPL-3.0-or-later and the training data is CC BY 3.0 (attribution required). Pisheyar's desktop
  is GPL-3.0-or-later, so the helper and the weights are compatible; the notices are in `THIRD_PARTY_NOTICES.md` and `packaging/notices-manual.md`.

## Evaluation of tinyasr and the other Persian options

**Method.** Google FLEURS test split, read speech, one machine (Windows, CPU only, int8 or int4, 4 threads unless noted), models run exactly as Pisheyar runs them.
Persian: 45 clips; English: 35 clips. Both sides are normalised before scoring (Unicode NFKC, Arabic ی/ک unified, Persian and
Latin digits made equal, diacritics, punctuation and half spaces removed, English lower-cased); WER is on words, CER on characters without spaces. RTF is processing
time divided by audio length. One long recording (204 s, five FLEURS clips joined) tests the engine's own cutting of long audio.

| Engine | Persian WER / CER | English WER | RTF | RAM | Size |
|---|---|---|---|---|---|
| **tinyasr en-fa**, beam 4 | **7.3 / 2.3** | 9.9 | 0.017 | about 140 MB | 35 MB |
| Whisper small | 55 | 5.7 | not recorded | not recorded | 0.5 GB |
| Shenava Koochik (CTC, sherpa-onnx) | 9.9 | not applicable | not recorded | not recorded | not recorded |
| Nava | could not be measured: the model did not fit in memory on this machine | not applicable | | | 1.6 GB |

**Other findings.**

* tinyasr gives true per-word start and end times. Its built-in voice-activity cutting handled the 204 s recording in one call at 6.8 % WER (2.8 % CER).
* Text: English comes with capitalisation and punctuation. Persian has full stops only (no commas), and a half space (ZWNJ) in a suffix is sometimes dropped.
* **Post-processing was measured and not enabled.** We tried the existing Persian normaliser (`domain/persian.py`: half spaces for می/نمی, ها, های, تر, ترین, ezafe ی/ای, common
  compounds; Arabic letters; Persian punctuation) on the words, merging neighbours only when its rules join them. On the 45 clips and the 204 s recording it changed **no word**:
  WER 7.30 and CER 2.26 before and after (also 10.20 / 2.87 before and after with a metric that keeps half spaces, against the
  FLEURS transcripts, which are themselves inconsistent: both "می‌شود" and "می شود" occur). With no measured gain it is not part of the pipeline.
  The rule of the project: only add post-processing that lowers the error on the evaluation set.
* Numbers read aloud are written as words by tinyasr (for example "۲۹ و سه چهارم" where the FLEURS reference has "29¾"), which counts as an error in this scoring.

**Caveats.** Read speech only (FLEURS), a small sample (45 Persian and 35 English clips), one CPU, one run. Conversational, noisy and
music-heavy speech is harder and the ranking may differ: the Nava model card reports its largest advantage on conversational and noisy Persian sets, which this sample
does not cover. Whisper numbers are for the small model only; Whisper large-v3-turbo was not re-measured here (it stays the English default on the strength of
its published accuracy). Shenava and Nava are not claimed to be worse than tinyasr, only that tinyasr was the best option we could run and verify on a weak machine.

## Offline translation runtime

The built-in translator (`translation_provider = "builtin"`) runs the GGUF model in a bundled `llama-server`
(llama.cpp, MIT) that Pisheyar starts on `127.0.0.1` with a random port and stops after 10 minutes without use, at shutdown
and when the backend dies (Windows job object, Linux parent-death signal).

Why a server process and not the `llama-cpp-python` wheel: the wheel is published as source for Windows and macOS and has to
be compiled per platform and CPU feature set, which breaks reproducible PyInstaller builds. llama.cpp publishes prebuilt
binaries for every target we ship (CPU, Vulkan for any GPU vendor, Metal), pinned and checksummed in
`packaging/llama-manifest.json` and fetched by `scripts/fetch_llama.py` (same pattern as ffmpeg). A model crash or out-of-memory also
cannot take the backend down. Packaging cost: about 39 MB zipped for Windows (Vulkan build), 17 MB for macOS arm64, 37 MB for
Linux; nothing grows in the Python sidecar.

Prompt: the exact template of the model card (chat template of the GGUF), written out with the Gemma turn markers and sent to
`/completion`. The lines of a batch are joined with newlines; if the model returns a different number of lines, each line is
translated on its own so the output always matches the input one-to-one. `translation_mode` `auto`/`llm`/`local` all mean
plain batch translation for this provider (no JSON, glossary or fix passes).

## Download rules (`services/localmodels/`)

* **Only the catalogue.** The API takes a model id; it never takes a URL. The URL is `https://huggingface.co/<repo>/resolve/<commit>/<file>`.
  Every hop of a redirect (the Hub redirects large files to its CDN) must be HTTPS on `huggingface.co` or `*.hf.co`, no credentials in the URL (no SSRF, no downgrade).
* **Resumable.** Data goes to `<file>.part`; a retry or an app restart continues with `Range`. A server that ignores `Range` makes the file restart.
* **Verified.** The exact size and SHA256 must match before a file counts. A mismatch deletes the file and fails with `model_checksum`.
* **Atomic.** All files are fetched into `models/.partial/<id>/`; the manifest is written last and the folder is renamed to `models/<id>/` in one step. A model is
  "installed" only with a valid manifest for the pinned revision and files of the right size, so a partial model is never used.
* **Single flight.** One lock guards the running downloads: two clicks or two tabs share one download. Installing an installed model does nothing. Delete is refused while the model downloads.
* **Disk space** (size minus what is already downloaded, plus 512 MB) is checked before the first request; otherwise HTTP 507.
* **Network.** Connect and read timeouts, at most 6 attempts with exponential backoff and jitter for transient errors (network, 429, 5xx); the proxy
  environment variables of the system are honoured. Cancel stops within one chunk and keeps the verified data for the next try.
* **Housekeeping.** At start, `.trash-*` folders, partial folders of unknown models, of installed models and older than 14 days are removed.
* Installing and deleting are accepted from this computer only (a phone on the LAN may look, not change).

## API

| Route | Meaning |
|---|---|
| `GET /api/local-models` | the catalogue with state per model (`not_installed`, `downloading` with `bytes_done`, `bytes_total`, `speed_bps`, `eta_s`, `installed`, `failed` with `error`), `fits` and `recommended` for this machine, `hardware`, `disk_free` |
| `GET /api/local-models/{id}` | one model's state |
| `POST /api/local-models/{id}/install` | start (202); joins a running download |
| `POST /api/local-models/{id}/cancel` | stop; verified data is kept |
| `DELETE /api/local-models/{id}` | remove the model and its partial data |

`recommended` is a hint from installed RAM (a model "fits" when it needs at most 60 percent of the RAM): the multilingual Whisper that fits comfortably (turbo from about 6 GB, otherwise small),
Nava and TranslateGemma when they fit. It never blocks an install.

## Licences and notices

* Whisper models and Nava: MIT. faster-whisper (MIT) and CTranslate2 (MIT) run them. llama.cpp: MIT.
* **TranslateGemma / Gemma.** Gemma is provided under and subject to the [Gemma Terms of Use](https://ai.google.dev/gemma/terms)
  (version of 1 April 2026, read for this feature). Commercial use is allowed; Google claims no rights in outputs. Obligations that matter here: you may use
  the model only in line with the [Prohibited Use Policy](https://ai.google.dev/gemma/prohibited_use_policy) and applicable law (section 3.2), and anyone you *distribute* the model to
  must get the Terms, the notice text and the use restrictions (section 3.1). Pisheyar does not redistribute the weights: each user downloads them from Hugging Face
  and accepts the Terms there. Pisheyar still shows the notice "Gemma is provided under and subject to the Gemma Terms of Use found at ai.google.dev/gemma/terms" next to the model, links the policy,
  and lists the model in THIRD_PARTY_NOTICES.md. The GGUF files are a conversion by a third party (quantisation is a Model Derivative; its card repeats the Gemma licence).
  Google's repository is gated, which is why the app downloads the community GGUF; the commit and SHA256 are pinned.
* A user who distributes a build that bundles Gemma weights takes on the Section 3.1 duties. Pisheyar's installers do not.

## Offline translation test (TranslateGemma 4B Q4_K_M, llama.cpp b13171)

Five subtitle lines each way, greedy decoding, one request per batch. CPU (this laptop): about 14 tokens/s, 6 s per batch of 5. Vulkan on the
NVIDIA T600 (4 GB): 24 to 30 tokens/s. Model load: 3 to 5 s from a warm disk.

| English | Persian output |
|---|---|
| Hello, how are you today? | سلام، حال شما چطور است؟ |
| This is a short subtitle test. | این یک تست کوتاه برای زیرنویس است. |
| I can't believe we actually made it to the finals! | من نمی‌توانم باور کنم که واقعاً به فینال رسیدیم! |
| So, first, let's open the terminal and install the package. | پس، ابتدا، بیایید ترمینال را باز کنیم و بسته را نصب کنیم. |
| Don't worry, it's not as hard as it looks. | نگران نباشید، این به اندازه ظاهرش دشوار نیست. |

Persian to English (informal speech): "سلام، امروز حالتون چطوره؟" gives "Hello, how are you doing today?", "باورم نمی‌شه که واقعاً به فینال رسیدیم!" gives
"I can't believe we actually made it to the final!", "خب، اول ترمینال رو باز می‌کنیم و بسته رو نصب می‌کنیم." gives "Okay, first, let's open the terminal and install the package."
The output is fluent but formal (register is not matched to casual speech). The prompt is the model card's template, checked against the GGUF's
embedded chat template. A first attempt through the server's chat endpoint made the model translate the instruction itself (the template was applied twice), which
is why the raw `/completion` call with the Gemma turn markers is used.

## Models are not covered by the app licence

The app is GPL-3.0-or-later, but model weights are separate works under their own terms (Whisper and Nava: MIT; TranslateGemma: Gemma
Terms of Use). They are downloaded by the user at runtime and never bundled or relinked into the app; `llama-server` runs as a separate
program. The model manager shows each model's licence, its link and (for Gemma) the notice and the prohibited-use policy before the
download button, and the pinned licences live in the catalogue (`catalog.py`).
