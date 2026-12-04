"""Settings from the environment (compose and .env set them; nothing else is hardcoded)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def _str(name: str, default: str) -> str:
    return os.environ.get(name, "").strip() or default


def _int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    return int(raw) if raw else default


def _float(name: str, default: float) -> float:
    raw = os.environ.get(name, "").strip()
    return float(raw) if raw else default


@dataclass(frozen=True)
class Config:
    voices_dir: Path = Path("/voices")
    # language → gender → Piper voice id. The service speaks Russian and English.
    voices: dict[str, dict[str, str]] = field(
        default_factory=lambda: {
            "ru": {"male": "ru_RU-denis-medium", "female": "ru_RU-irina-medium"},
            "en": {"male": "en_US-norman-medium", "female": "en_US-ljspeech-medium"},
        }
    )
    default_gender: str = "male"  # when the request names no (known) voice
    default_language: str = "ru"  # text without letters (numbers, symbols)
    speed: float = 1.0  # multiplies the request's speed
    sentence_silence: float = 0.15  # seconds between sentences (Piper adds it)
    max_chars: int = 4000
    mp3_kbps: int = 64
    concurrency: int = 2
    engine_port: int = 5000  # Piper's own server, 127.0.0.1 inside the container
    engine_start_seconds: float = 120.0

    @property
    def engine_url(self) -> str:
        return f"http://127.0.0.1:{self.engine_port}"

    def voice_ids(self) -> list[str]:
        return sorted({v for genders in self.voices.values() for v in genders.values()})

    @classmethod
    def from_env(cls) -> Config:
        gender = _str("PIPER_DEFAULT_GENDER", "male").lower()
        if gender not in ("male", "female"):
            raise ValueError("PIPER_DEFAULT_GENDER must be male or female")
        return cls(
            voices_dir=Path(_str("PIPER_VOICES_DIR", "/voices")),
            voices={
                "ru": {
                    "male": _str("PIPER_RU_MALE", "ru_RU-denis-medium"),
                    "female": _str("PIPER_RU_FEMALE", "ru_RU-irina-medium"),
                },
                "en": {
                    "male": _str("PIPER_EN_MALE", "en_US-norman-medium"),
                    "female": _str("PIPER_EN_FEMALE", "en_US-ljspeech-medium"),
                },
            },
            default_gender=gender,
            default_language=_str("PIPER_DEFAULT_LANGUAGE", "ru"),
            speed=min(4.0, max(0.25, _float("PIPER_SPEED", 1.0))),
            sentence_silence=max(0.0, _float("PIPER_SENTENCE_SILENCE", 0.15)),
            max_chars=max(100, _int("PIPER_MAX_CHARS", 4000)),
            mp3_kbps=_int("PIPER_MP3_KBPS", 64),
            concurrency=max(1, _int("PIPER_CONCURRENCY", 2)),
            engine_port=_int("PIPER_ENGINE_PORT", 5000),
            engine_start_seconds=_float("PIPER_ENGINE_START_SECONDS", 120.0),
        )
