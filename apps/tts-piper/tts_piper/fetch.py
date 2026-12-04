"""Download the voices listed in ``voices.lock`` and check every file's SHA-256.

Runs once at image build time (the running service has no internet). Standard library only.
"""

from __future__ import annotations

import hashlib
import urllib.request
from dataclasses import dataclass
from pathlib import Path

BASE = "https://huggingface.co/rhasspy/piper-voices/resolve"


@dataclass(frozen=True)
class LockedVoice:
    voice_id: str
    folder: str
    onnx_sha: str
    json_sha: str
    card_sha: str

    def files(self) -> list[tuple[str, str, str]]:
        """(file in the repository, name on disk, expected sha256)."""
        return [
            (f"{self.folder}/{self.voice_id}.onnx", f"{self.voice_id}.onnx", self.onnx_sha),
            (
                f"{self.folder}/{self.voice_id}.onnx.json",
                f"{self.voice_id}.onnx.json",
                self.json_sha,
            ),
            (f"{self.folder}/MODEL_CARD", f"{self.voice_id}.MODEL_CARD", self.card_sha),
        ]


class LockError(ValueError):
    pass


def parse_lock(text: str) -> tuple[str, list[LockedVoice]]:
    revision = ""
    voices: list[LockedVoice] = []
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        if parts[0] == "revision" and len(parts) == 2:
            revision = parts[1]
        elif len(parts) == 5 and all(len(p) == 64 for p in parts[2:]):
            voices.append(LockedVoice(*parts))
        else:
            raise LockError(f"voices.lock line {number}: cannot read {raw!r}")
    if not revision or not voices:
        raise LockError("voices.lock needs a revision line and at least one voice")
    return revision, voices


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def fetch(lock: Path, dest: Path) -> list[str]:
    revision, voices = parse_lock(lock.read_text(encoding="utf-8"))
    dest.mkdir(parents=True, exist_ok=True)
    for voice in voices:
        for remote, name, expected in voice.files():
            target = dest / name
            if target.exists() and sha256_of(target) == expected:
                continue
            partial = target.with_suffix(target.suffix + ".part")
            url = f"{BASE}/{revision}/{remote}"
            with urllib.request.urlopen(url, timeout=120) as resp, partial.open("wb") as out:  # noqa: S310 — fixed https URL
                while block := resp.read(1 << 20):
                    out.write(block)
            actual = sha256_of(partial)
            if actual != expected:
                partial.unlink()
                raise LockError(f"{remote}: sha256 {actual} does not match {expected}")
            partial.replace(target)
    return [v.voice_id for v in voices]
