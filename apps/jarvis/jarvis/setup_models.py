"""Download Jarvis's models at pinned revisions (skipped when already there)."""

from __future__ import annotations

import httpx
from huggingface_hub import snapshot_download

from jarvis.config import Config

MODELS = [
    # GigaAM v4 (MIT), the same revision as apps/stt.
    (
        "istupakov/gigaam-v4-onnx",
        "a1aca9f54f4e6bb5703836d8978548e2fdab1583",
        "asr",
        [
            "v4_rnnt_encoder.int8.onnx",
            "v4_rnnt_e2e_decoder.int8.onnx",
            "v4_rnnt_e2e_joint.int8.onnx",
            "config.json",
            "LICENSE.txt",
            "v4_rnnt_e2e_vocab.txt",
        ],
    ),
    # MOSS-TTS-Nano ONNX (Apache-2.0).
    (
        "OpenMOSS-Team/MOSS-TTS-Nano-100M-ONNX",
        "1a901c370ea95b087bb36ed0b6e227c51c9801ef",
        "moss/MOSS-TTS-Nano-100M-ONNX",
        None,
    ),
    (
        "OpenMOSS-Team/MOSS-Audio-Tokenizer-Nano-ONNX",
        "ceff0d0749bfb3fa2d61149794ec6feef0d1e1ae",
        "moss/MOSS-Audio-Tokenizer-Nano-ONNX",
        None,
    ),
    # CAM++ speaker embeddings from WeSpeaker (Apache-2.0): tells the owner's voice from others.
    (
        "Wespeaker/wespeaker-voxceleb-campplus-LM",
        "c5e01c6fcffcce160861e7e79782828320192b5c",
        "speaker",
        ["voxceleb_CAM++_LM.onnx"],
    ),
]


# Files not on Hugging Face, pinned to a commit.
FILES = [
    # Silero VAD v5 (MIT): speech or not, for cutting phrases.
    (
        "https://raw.githubusercontent.com/snakers4/silero-vad/"
        "446da2ad95fc90d67a3b12e12ea3f5410b9b3ec4/src/silero_vad/data/silero_vad.onnx",
        "vad/silero_vad.onnx",
    ),
]


def main() -> None:
    cfg = Config()
    for url, where in FILES:
        target = cfg.data_dir / "models" / where
        if not target.exists():
            print(f"Downloading {url}…")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(
                httpx.get(url, follow_redirects=True, timeout=60).raise_for_status().content
            )
    for repo, rev, where, files in MODELS:
        target = cfg.asr_models if where == "asr" else cfg.data_dir / "models" / where
        if target.exists() and any(target.iterdir()):
            continue
        print(f"Downloading {repo}…")
        snapshot_download(repo, revision=rev, allow_patterns=files, local_dir=str(target))


if __name__ == "__main__":
    main()
