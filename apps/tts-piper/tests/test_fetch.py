"""voices.lock: parsing, download and SHA-256 checks (a file:// mirror, no internet)."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from tts_piper import fetch as fetch_mod
from tts_piper.fetch import LockError, fetch, parse_lock

REPO_LOCK = Path(__file__).resolve().parents[1] / "voices.lock"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def test_repository_lock_is_valid() -> None:
    revision, voices = parse_lock(REPO_LOCK.read_text(encoding="utf-8"))
    assert len(revision) == 40
    ids = {v.voice_id for v in voices}
    assert {"ru_RU-denis-medium", "ru_RU-irina-medium", "en_US-norman-medium"} <= ids
    assert "ru_RU-ruslan-medium" not in ids  # CC BY-NC-SA: never baked


def test_parse_lock_rejects_garbage() -> None:
    with pytest.raises(LockError):
        parse_lock("revision abc\nvoice only-two-fields\n")
    with pytest.raises(LockError):
        parse_lock("# nothing\n")


def mirror(tmp_path: Path, monkeypatch, onnx: bytes) -> Path:
    root = tmp_path / "mirror"
    folder = root / "rev1" / "ru" / "v"
    folder.mkdir(parents=True)
    (folder / "ru_RU-v-medium.onnx").write_bytes(onnx)
    (folder / "ru_RU-v-medium.onnx.json").write_bytes(b"{}")
    (folder / "MODEL_CARD").write_bytes(b"card")
    monkeypatch.setattr(fetch_mod, "BASE", root.as_uri())
    lock = tmp_path / "voices.lock"
    lock.write_text(
        f"revision rev1\nru_RU-v-medium ru/v {sha(b'model')} {sha(b'{}')} {sha(b'card')}\n"
    )
    return lock


def test_fetch_downloads_and_verifies(tmp_path: Path, monkeypatch) -> None:
    lock = mirror(tmp_path, monkeypatch, b"model")
    dest = tmp_path / "voices"
    assert fetch(lock, dest) == ["ru_RU-v-medium"]
    assert (dest / "ru_RU-v-medium.onnx").read_bytes() == b"model"
    assert (dest / "ru_RU-v-medium.MODEL_CARD").read_bytes() == b"card"
    assert fetch(lock, dest) == ["ru_RU-v-medium"]  # already there: nothing downloaded


def test_fetch_refuses_a_changed_file(tmp_path: Path, monkeypatch) -> None:
    lock = mirror(tmp_path, monkeypatch, b"tampered")
    dest = tmp_path / "voices"
    with pytest.raises(LockError, match="does not match"):
        fetch(lock, dest)
    assert not list(dest.glob("*.onnx*"))
