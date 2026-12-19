"""Whose voice is it: CAM++ speaker embeddings (WeSpeaker, Apache-2.0, ONNX on the CPU) compared
with the owner's voiceprint. Without a voiceprint everyone counts as the owner."""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np

log = logging.getLogger("jarvis.voice")
RATE = 16000
# Measured on the owner's laptop: his phrases 0.58–0.70, Jarvis's own voice and the room ≤ 0.31.
MATCH = 0.45
ENROLL_PHRASES = 4


def similarity(a: np.ndarray, b: np.ndarray) -> float:
    return float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9))


def voiceprint(embeddings: list[np.ndarray]) -> np.ndarray:
    """The owner's voice: the mean of his phrases' embeddings, each normalised first."""
    unit = [e / (np.linalg.norm(e) + 1e-9) for e in embeddings]
    mean = np.mean(unit, axis=0)
    return mean / (np.linalg.norm(mean) + 1e-9)


class VoiceId:
    def __init__(self, model: Path, print_path: Path, match: float = MATCH) -> None:
        import onnxruntime as rt

        options = rt.SessionOptions()
        options.intra_op_num_threads = 1
        options.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self.print_path = print_path
        self.match = match
        self.owner: np.ndarray | None = None
        if not model.exists():  # not downloaded (setup_models): everyone counts as the owner
            log.warning("no speaker model at %s; every voice counts", model)
            self.session = None
            return
        self.session = rt.InferenceSession(str(model), sess_options=options)
        self.owner = np.load(print_path) if print_path.exists() else None

    def embed(self, audio: np.ndarray) -> np.ndarray:
        assert self.session is not None
        import torch
        import torchaudio.compliance.kaldi as kaldi

        wave = torch.tensor(audio, dtype=torch.float32)[None] * 32768
        feats = kaldi.fbank(
            wave,
            num_mel_bins=80,
            frame_length=25,
            frame_shift=10,
            dither=0.0,
            sample_frequency=RATE,
            window_type="hamming",
        )
        feats = feats - feats.mean(0)
        return self.session.run(None, {"feats": feats[None].numpy()})[0][0]

    def is_owner(self, audio: np.ndarray) -> bool:
        if self.owner is None:
            return True
        score = similarity(self.embed(audio), self.owner)
        log.info("voice match %.2f", score)
        return score >= self.match

    def remember(self, phrases: list[np.ndarray]) -> None:
        if self.session is None:
            return
        self.owner = voiceprint([self.embed(p) for p in phrases])
        self.print_path.parent.mkdir(parents=True, exist_ok=True)
        np.save(self.print_path, self.owner)

    def forget(self) -> None:
        self.owner = None
        self.print_path.unlink(missing_ok=True)
