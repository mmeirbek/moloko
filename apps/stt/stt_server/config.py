"""Settings from the environment (nothing hardcoded: compose and .env set them)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    return int(raw) if raw else default


def _float(name: str, default: float) -> float:
    raw = os.environ.get(name, "").strip()
    return float(raw) if raw else default


def _bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name, "").strip().lower()
    return default if not raw else raw in ("1", "true", "yes", "on")


def _choice(name: str, allowed: tuple[str, ...]) -> str:
    raw = os.environ.get(name, "").strip().lower() or allowed[0]
    if raw not in allowed:
        raise ValueError(f"{name} must be one of: {', '.join(allowed)} (got {raw!r})")
    return raw


@dataclass(frozen=True)
class Config:
    model: str
    models_dir: Path
    compute_type: str
    cpu_threads: int
    beam_size: int
    vad: bool
    # Auto-detection picks only among these (Whisper alone sometimes hears Russian as
    # Ukrainian or Kazakh). Empty = any language Whisper knows.
    languages: tuple[str, ...]
    max_bytes: int
    concurrency: int
    poll_seconds: float
    # Russian (and English) speech: "gigaam" = GigaAM v4, ~0.1-0.2 s a phrase on the CPU;
    # "whisper" = Whisper for everything, as before. Whisper still does word timestamps
    # (video captions) and languages other than ru/en.
    ru_engine: str = "gigaam"
    gigaam_model: str = "gigaam-v4-e2e-rnnt"
    # With GigaAM in front, Whisper loads on first use and is unloaded after this many
    # seconds without a request (0 = keep it once loaded).
    whisper_idle_seconds: float = 600.0
    # Cyrillic → Latin for common dev terms in GigaAM's text (stt_server/terms_ru.tsv).
    terms: bool = True

    @property
    def gigaam(self) -> bool:
        return self.ru_engine == "gigaam"

    @classmethod
    def from_env(cls) -> Config:
        langs = os.environ.get("STT_LANGUAGES", "ru,en")
        return cls(
            model=os.environ.get("STT_MODEL", "").strip() or "large-v3-turbo",
            models_dir=Path(os.environ.get("STT_MODELS_DIR", "/models")),
            compute_type=os.environ.get("STT_COMPUTE_TYPE", "").strip() or "int8",
            cpu_threads=_int("STT_CPU_THREADS", 0),
            beam_size=max(1, _int("STT_BEAM_SIZE", 1)),
            vad=_bool("STT_VAD", True),
            languages=tuple(x.strip().lower() for x in langs.split(",") if x.strip()),
            max_bytes=_int("STT_MAX_BYTES", 300_000_000),
            concurrency=max(1, _int("STT_CONCURRENCY", 1)),
            poll_seconds=max(1.0, _float("STT_MODEL_POLL_SECONDS", 15.0)),
            ru_engine=_choice("STT_RU_ENGINE", ("gigaam", "whisper")),
            gigaam_model=os.environ.get("STT_GIGAAM_MODEL", "").strip() or "gigaam-v4-e2e-rnnt",
            whisper_idle_seconds=max(0.0, _float("STT_WHISPER_IDLE_SECONDS", 600.0)),
            terms=_bool("STT_TERMS", True),
        )
