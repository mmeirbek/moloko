"""The speech models moloko can run, pinned to exact Hugging Face commits, and their
one-time download (the only step that needs the internet).

Whisper: CTranslate2 conversions of OpenAI Whisper (MIT). GigaAM: Sber's GigaAM v4 (MIT),
converted to ONNX by the onnx-asr author (MIT). Every weights file is checked against its
SHA-256 before the model is marked complete; an interrupted download resumes.
"""

from __future__ import annotations

import hashlib
import json
import logging
import shutil
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger("stt")

COMPLETE = ".complete"


@dataclass(frozen=True)
class ModelSpec:
    repo: str
    revision: str  # exact commit on huggingface.co
    sha256: dict[str, str]  # the weights files and their checksums
    files: tuple[str, ...]  # everything else to fetch (small text files)
    size_mb: int
    kind: str = "whisper"  # whisper | gigaam

    @property
    def all_files(self) -> tuple[str, ...]:
        return (*self.files, *self.sha256)


_COMMON = ("config.json", "tokenizer.json")

CATALOG: dict[str, ModelSpec] = {
    "small": ModelSpec(
        "Systran/faster-whisper-small",
        "536b0662742c02347bc0e980a01041f333bce120",
        {"model.bin": "3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671"},
        (*_COMMON, "vocabulary.txt"),
        484,
    ),
    "medium": ModelSpec(
        "Systran/faster-whisper-medium",
        "08e178d48790749d25932bbc082711ddcfdfbc4f",
        {"model.bin": "9b45e1009dcc4ab601eff815b61d80e60ce3fd8c74c1a14f4a282258286b51ae"},
        (*_COMMON, "vocabulary.txt"),
        1528,
    ),
    "large-v3": ModelSpec(
        "Systran/faster-whisper-large-v3",
        "edaa852ec7e145841d8ffdb056a99866b5f0a478",
        {"model.bin": "69f74147e3334731bc3a76048724833325d2ec74642fb52620eda87352e3d4f1"},
        (*_COMMON, "vocabulary.json", "preprocessor_config.json"),
        3087,
    ),
    # Whisper large-v3 with 4 decoder layers instead of 32 (OpenAI, MIT): close to
    # large-v3 quality at a fraction of the decoding time.
    "large-v3-turbo": ModelSpec(
        "dropbox-dash/faster-whisper-large-v3-turbo",
        "0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf",
        {"model.bin": "e76620f83d5f5b69efd3d87e3dc180c1bd21df9fbebacfd4335e5e1efcc018da"},
        (*_COMMON, "vocabulary.json", "preprocessor_config.json"),
        1618,
    ),
}

# GigaAM v4 (Sber, MIT): Russian and English, RNN-T with the "e2e" head (punctuation,
# capitals, digits). int8 ONNX for onnx-asr; the encoder is shared with the raw head.
_GIGAAM_V4 = "istupakov/gigaam-v4-onnx"
_GIGAAM_V4_REV = "a1aca9f54f4e6bb5703836d8978548e2fdab1583"

GIGAAM: dict[str, ModelSpec] = {
    "gigaam-v4-e2e-rnnt": ModelSpec(
        _GIGAAM_V4,
        _GIGAAM_V4_REV,
        {
            "v4_rnnt_encoder.int8.onnx": (
                "3abfdcb3eb0d5577b217c3e5ccb7ce7a758aa3d44e8f4b5e3ebe27d03d39c157"
            ),
            "v4_rnnt_e2e_decoder.int8.onnx": (
                "2a99ad1b0628ed070c1abacfa96625580b9bdc53c698191a4946855e3c42bd5a"
            ),
            "v4_rnnt_e2e_joint.int8.onnx": (
                "e1071b3d31206d9afcc4e9f9e13fea4f8e2fe3f32aaecce1195d1a886849372b"
            ),
        },
        ("config.json", "LICENSE.txt", "v4_rnnt_e2e_vocab.txt"),
        250,
        "gigaam",
    ),
    # The same model with a CTC head: a little faster, a little less accurate.
    "gigaam-v4-e2e-ctc": ModelSpec(
        _GIGAAM_V4,
        _GIGAAM_V4_REV,
        {"v4_ctc.int8.onnx": "0baf443323183ebd8570fdf22c2221820dd37a2d4f2e22cd44ba53c35ea7479a"},
        ("config.json", "LICENSE.txt", "v4_ctc_e2e_vocab.txt"),
        248,
        "gigaam",
    ),
}

CATALOG.update(GIGAAM)


class UnknownModel(ValueError):
    pass


def spec(name: str, kind: str | None = None) -> ModelSpec:
    """The catalog entry for ``name``; with ``kind``, it must be that kind of model."""
    found = CATALOG.get(name)
    if found is None or (kind is not None and found.kind != kind):
        names = [n for n, m in CATALOG.items() if kind is None or m.kind == kind]
        raise UnknownModel(f"Unknown STT model {name!r}; choose one of: {', '.join(names)}")
    return found


def model_dir(models_dir: Path, name: str) -> Path:
    return models_dir / name


def is_complete(models_dir: Path, name: str) -> bool:
    marker = model_dir(models_dir, name) / COMPLETE
    try:
        return bool(json.loads(marker.read_text()).get("revision") == spec(name).revision)
    except (OSError, ValueError):
        return False


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(4 * 1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def download(models_dir: Path, name: str) -> Path:
    """Fetch ``name`` into ``models_dir/name`` unless it is already there. Idempotent."""
    from huggingface_hub import hf_hub_download

    model = spec(name)
    target = model_dir(models_dir, name)
    if is_complete(models_dir, name):
        log.info("model %s is already downloaded", name)
        return target
    partial = models_dir / f".partial-{name}"
    partial.mkdir(parents=True, exist_ok=True)
    log.info(
        "downloading %s (%s @ %s, ~%d MB)", name, model.repo, model.revision[:7], model.size_mb
    )
    for filename in model.all_files:
        hf_hub_download(model.repo, filename, revision=model.revision, local_dir=partial)
    for filename, expected in model.sha256.items():
        actual = sha256_of(partial / filename)
        if actual != expected:
            shutil.rmtree(partial, ignore_errors=True)
            raise RuntimeError(f"checksum mismatch for {name}/{filename}: got {actual}")
    shutil.rmtree(partial / ".cache", ignore_errors=True)
    if target.exists():
        shutil.rmtree(target)
    partial.rename(target)
    (target / COMPLETE).write_text(json.dumps({"repo": model.repo, "revision": model.revision}))
    log.info("model %s is ready in %s", name, target)
    return target
