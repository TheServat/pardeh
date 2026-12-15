"""Catalogue of the local models Pisheyar can download on request (speech-to-text and offline translation).

Everything a download needs is pinned here and nowhere else: repository, commit revision, and size plus SHA256 of every
file. The client never supplies a URL; the download URL is built from these entries, so a request can only name a model
id. Models are NOT part of the installer. To add or update a model, change the pinned revision and recompute the hashes
(`scripts/pin_model.py <repo> <revision>`), then update docs/models.md and THIRD_PARTY_NOTICES.md.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Role = Literal["stt", "translate"]
HF_HOST = "huggingface.co"
GITHUB_RAW_HOST = "raw.githubusercontent.com"
Source = Literal["hf", "github"]


@dataclass(frozen=True)
class FileSpec:
    name: str       # path inside the model folder (also the file name in the repository)
    size: int       # bytes; an exact match is required
    sha256: str     # hex digest, verified before the model becomes visible
    # Only for a file the upstream repository ships gzipped (tinyasr): `name`, `size` and `sha256` describe the unpacked file
    # that is used; `archive`, `archive_size` and `archive_sha256` describe what is downloaded. Both are verified.
    archive: str = ""
    archive_size: int = 0
    archive_sha256: str = ""

    @property
    def transfer_size(self) -> int:
        return self.archive_size or self.size


@dataclass(frozen=True)
class ModelSpec:
    id: str
    role: Role
    name: str
    languages: tuple[str, ...]   # languages the model is meant for ("*" = multilingual)
    repo: str                    # Hugging Face repository
    revision: str                # full commit hash: never a branch name
    files: tuple[FileSpec, ...]
    ram_mb: int                  # approximate peak memory while running (CPU, int8 / Q4), measured
    licence: str                 # SPDX-like short name
    licence_url: str
    source_url: str              # human page of the model
    notice: str = ""             # extra obligation shown with the licence (empty = none)
    legacy_names: tuple[str, ...] = ()  # old `stt_model` setting values that mean this model
    source: Source = "hf"        # where the files are hosted: Hugging Face, or a GitHub repository (raw file at the pinned commit)
    attribution: str = ""        # credit line required by the licence of the training data, shown before the download
    optional: bool = False       # offered but never the recommendation (a heavier upgrade for strong machines)
    engine: str = "whisper"      # which speech engine runs it ("whisper" = faster-whisper, "tinyasr" = the bundled helper)

    @property
    def size(self) -> int:
        """Bytes to download."""
        return sum(f.transfer_size for f in self.files)

    @property
    def disk_size(self) -> int:
        """Bytes on disk once installed (a gzipped file is unpacked)."""
        return sum(f.size for f in self.files)

    def url(self, f: FileSpec) -> str:
        name = f.archive or f.name
        if self.source == "github":
            return f"https://{GITHUB_RAW_HOST}/{self.repo}/{self.revision}/{name}"
        return f"https://{HF_HOST}/{self.repo}/resolve/{self.revision}/{name}"


_WHISPER_V3_COMMON = (
    FileSpec("config.json", 2263, "b0253ea6c0d3bea6b1e19e91a02acfd3b53f4467362efcb5a3e6b16c9b3a9b7e"),
    FileSpec("preprocessor_config.json", 340, "7ccc62c6f2765af1f3b46c00c9b5894426835a05021c8b9c01eecb6dfb542711"),
    FileSpec("tokenizer.json", 2710337, "297b13372ac43916285644fb9687add3cc62ee2a1adb60da3dc25cc94c1871fd"),
    FileSpec("vocabulary.json", 1068114, "c69260f2ab26d659b7c398f9a2b2b48ed0df16c3b47d7326782fd9cba71690c1"),
)

CATALOG: tuple[ModelSpec, ...] = (
    ModelSpec(
        id="tinyasr-en-fa", role="stt", name="tinyasr en-fa (Persian and English)", languages=("fa", "en"),
        repo="dkaraush/tinyasr", revision="25cfa0b2a486b4f72b5fd59fdd8c86367a8870b6", source="github", engine="tinyasr",
        files=(
            FileSpec("en-fa.tzf", 34619127, "35464d05b0f542c898a1194fb7d5abcb99f2743760abcf4dc48934e08a0583c8",
                     archive="models/en-fa.tzf.gz", archive_size=30111631, archive_sha256="026ec5da9f9eede7619f2c18e1fe2766a389dd6368f998572d2edc7cb9e36411"),
            FileSpec("silero_vad.onnx", 2204103, "f6f4407b41e05e277e7f5cfd9b9ae957b1dfe763c6076a934734c0b448e09b31",
                     archive="models/silero_vad.onnx.gz", archive_size=1936861, archive_sha256="4f4fd094f7d05a852d037c5c190c91fd2c0b87047f4f788da63ad7322e7fbc13"),
        ),
        ram_mb=300, licence="GPL-3.0-or-later", licence_url="https://github.com/dkaraush/tinyasr/blob/25cfa0b2a486b4f72b5fd59fdd8c86367a8870b6/LICENSE",
        source_url="https://github.com/dkaraush/tinyasr",
        attribution="Trained mainly on YODAS v3 (ESPnet, CC BY 3.0, https://creativecommons.org/licenses/by/3.0/) from Creative Commons YouTube audio. "
                    "Voice activity detection: Silero VAD (MIT). Recogniser and model: tinyasr by dkaraush (GPL-3.0-or-later).",
        legacy_names=("tinyasr",),
    ),
    ModelSpec(
        id="nava-fa", role="stt", name="Nava (Persian)", languages=("fa",),
        repo="Nimruz/Nava-ct2", revision="f13b8604be2e0776b5015a4b8ccb3b6ea1dfa99c",
        files=_WHISPER_V3_COMMON + (FileSpec("model.bin", 1617884929, "ced47a50241dbec7eef02464aa9a3acb525d197d95f2961bc22974f9f2ba93f9"),),
        ram_mb=2000, licence="MIT", licence_url="https://huggingface.co/Nimruz/Nava/blob/main/README.md",
        source_url="https://huggingface.co/Nimruz/Nava", optional=True,
    ),
    ModelSpec(
        id="whisper-large-v3-turbo", role="stt", name="Whisper large-v3-turbo", languages=("*",),
        repo="mobiuslabsgmbh/faster-whisper-large-v3-turbo", revision="0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf",
        files=_WHISPER_V3_COMMON + (FileSpec("model.bin", 1617884929, "e76620f83d5f5b69efd3d87e3dc180c1bd21df9fbebacfd4335e5e1efcc018da"),),
        ram_mb=2000, licence="MIT", licence_url="https://github.com/openai/whisper/blob/main/LICENSE",
        source_url="https://huggingface.co/mobiuslabsgmbh/faster-whisper-large-v3-turbo",
        legacy_names=("large-v3-turbo", "turbo"),
    ),
    ModelSpec(
        id="whisper-small", role="stt", name="Whisper small", languages=("*",),
        repo="Systran/faster-whisper-small", revision="536b0662742c02347bc0e980a01041f333bce120",
        files=(
            FileSpec("config.json", 2370, "b55496ac7940a7ae47d2c01eab40edfd8701feec1229d9cce3b40014383fb828"),
            FileSpec("model.bin", 483546902, "3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671"),
            FileSpec("tokenizer.json", 2203239, "fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab"),
            FileSpec("vocabulary.txt", 459861, "34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913"),
        ),
        ram_mb=1000, licence="MIT", licence_url="https://github.com/openai/whisper/blob/main/LICENSE",
        source_url="https://huggingface.co/Systran/faster-whisper-small", legacy_names=("small",),
    ),
    ModelSpec(
        id="translategemma-4b", role="translate", name="TranslateGemma 4B (Q4_K_M)", languages=("en", "fa"),
        repo="bullerwins/translategemma-4b-it-GGUF", revision="7c938465a870d8624bcfa98a8e4a3510053c19a8",
        files=(FileSpec("translategemma-4b-it-Q4_K_M.gguf", 2489909312, "7f7357c14abd9da4eb200b38b05da502cd6e10d7e1d403fbc9f78c19f3209b72"),),
        ram_mb=3200, licence="Gemma Terms of Use", licence_url="https://ai.google.dev/gemma/terms",
        source_url="https://huggingface.co/google/translategemma-4b-it",
        notice="gemma",
    ),
)

BY_ID = {m.id: m for m in CATALOG}
ALIASES = {n: m.id for m in CATALOG for n in m.legacy_names}


def get(model_id: str) -> ModelSpec | None:
    return BY_ID.get(ALIASES.get(model_id, model_id))
