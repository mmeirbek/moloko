"""Download Jarvis's models at pinned revisions (skipped when already there)."""

from __future__ import annotations

from huggingface_hub import snapshot_download

from jarvis.config import Config

MODELS = [
    # GigaAM v4 (MIT), the same revision as apps/stt.
    ("istupakov/gigaam-v4-onnx", "a1aca9f54f4e6bb5703836d8978548e2fdab1583", "asr",
     ["v4_rnnt_encoder.int8.onnx", "v4_rnnt_e2e_decoder.int8.onnx", "v4_rnnt_e2e_joint.int8.onnx",
      "config.json", "LICENSE.txt", "v4_rnnt_e2e_vocab.txt"]),
    # MOSS-TTS-Nano ONNX (Apache-2.0).
    ("OpenMOSS-Team/MOSS-TTS-Nano-100M-ONNX", "1a901c370ea95b087bb36ed0b6e227c51c9801ef",
     "moss/MOSS-TTS-Nano-100M-ONNX", None),
    ("OpenMOSS-Team/MOSS-Audio-Tokenizer-Nano-ONNX", "ceff0d0749bfb3fa2d61149794ec6feef0d1e1ae",
     "moss/MOSS-Audio-Tokenizer-Nano-ONNX", None),
    # CAM++ speaker embeddings from WeSpeaker (Apache-2.0): tells the owner's voice from others.
    ("Wespeaker/wespeaker-voxceleb-campplus-LM", "c5e01c6fcffcce160861e7e79782828320192b5c",
     "speaker", ["voxceleb_CAM++_LM.onnx"]),
]


def main() -> None:
    cfg = Config()
    for repo, rev, where, files in MODELS:
        target = cfg.asr_models if where == "asr" else cfg.data_dir / "models" / where
        if target.exists() and any(target.iterdir()):
            continue
        print(f"Downloading {repo}…")
        snapshot_download(repo, revision=rev, allow_patterns=files, local_dir=str(target))


if __name__ == "__main__":
    main()
