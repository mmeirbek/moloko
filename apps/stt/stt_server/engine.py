"""Speech engines on the CPU, behind one ``Router``:

- GigaAM v4 (onnx-asr, ONNX Runtime): Russian and English, ~0.1-0.2 s a phrase. Always loaded.
- Whisper (faster-whisper / CTranslate2): word timestamps (video captions), other languages,
  and everything when ``STT_RU_ENGINE=whisper``. With GigaAM in front it loads on first use
  and is unloaded after ``STT_WHISPER_IDLE_SECONDS`` without a request.

Calls are blocking and run in a worker thread (the API limits how many run at once)."""

from __future__ import annotations

import contextlib
import ctypes
import gc
import hashlib
import logging
import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, BinaryIO, Protocol

from stt_server.catalog import is_complete, model_dir
from stt_server.config import Config
from stt_server.terms import Terms

log = logging.getLogger("stt")


@dataclass(frozen=True)
class Transcription:
    text: str
    language: str | None
    duration: float
    # (word, start, end) in seconds of the original audio; only when asked for (video captions)
    words: tuple[tuple[str, float, float], ...] = ()


class Engine(Protocol):
    def transcribe(
        self, audio: BinaryIO, language: str | None, prompt: str | None, words: bool = False
    ) -> Transcription: ...


class NotReady(RuntimeError):
    """The model this request needs is not downloaded yet."""


SAMPLE_RATE = 16000


def decode_audio(audio: BinaryIO) -> Any:
    """Any recording FFmpeg can read (webm/opus, mp4/aac, ogg, wav, mp3…) → 16 kHz mono
    float32 samples. Our own version of faster-whisper's helper, which passes an option
    the pinned PyAV no longer has. Raises ValueError for a file that is not audio."""
    import av
    import numpy as np

    resampler = av.AudioResampler(format="s16", layout="mono", rate=SAMPLE_RATE)
    chunks: list[Any] = []
    try:
        with av.open(audio, mode="r") as container:
            if not container.streams.audio:
                raise ValueError("no audio stream")
            try:
                for frame in container.decode(audio=0):
                    chunks.extend(o.to_ndarray().reshape(-1) for o in resampler.resample(frame))
            except av.FFmpegError:
                if not chunks:  # a cut-off recording keeps what was decoded before
                    raise
            chunks.extend(o.to_ndarray().reshape(-1) for o in resampler.resample(None))
    except av.FFmpegError as exc:
        raise ValueError(str(exc)) from exc
    if not chunks:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(chunks).astype(np.float32) / 32768.0


def pick_language(
    probs: list[tuple[str, float]], allowed: tuple[str, ...]
) -> tuple[str | None, float]:
    """The most likely language among `allowed` (all of them if `allowed` is empty)."""
    ranked = sorted(probs, key=lambda item: item[1], reverse=True)
    for code, prob in ranked:
        if not allowed or code in allowed:
            return code, prob
    return (allowed[0] if allowed else None), 0.0


class EncoderReuse:
    """Language detection and the first decoding window encode the same 30 seconds of
    audio, and the encoder is most of the CPU time. This wraps `WhisperModel.encode` and
    hands the last result back once when the same features come again, so a dictation
    with automatic language detection runs the encoder once instead of twice."""

    def __init__(self, encode: Any) -> None:
        self._encode = encode
        self._local = threading.local()
        self.hits = 0

    def forget(self) -> None:
        self._local.cached = None

    def __call__(self, features: Any) -> Any:
        import numpy as np

        data = np.ascontiguousarray(features)
        key = (data.shape, hashlib.blake2b(data.tobytes(), digest_size=16).digest())
        cached = getattr(self._local, "cached", None)
        self._local.cached = None
        if cached is not None and cached[0] == key:
            self.hits += 1
            return cached[1]
        out = self._encode(features)
        self._local.cached = (key, out)
        return out


class WhisperEngine:
    def __init__(self, config: Config) -> None:
        from faster_whisper import WhisperModel

        self.config = config
        self.model: Any = WhisperModel(
            str(model_dir(config.models_dir, config.model)),
            device="cpu",
            compute_type=config.compute_type,
            cpu_threads=config.cpu_threads,
            num_workers=config.concurrency,
            local_files_only=True,
        )
        self.encoder = EncoderReuse(self.model.encode)
        self.model.encode = self.encoder

    def _language(self, audio: Any, language: str | None) -> str | None:
        allowed = self.config.languages
        if language:
            return language
        if len(allowed) == 1:
            return allowed[0]
        if not allowed:
            return None  # Whisper's own detection over all languages
        extractor = self.model.feature_extractor
        # The first 30 s, cut exactly like transcribe() cuts its first window (it drops
        # the last frame), so EncoderReuse hands that window's encoding back.
        features = extractor(audio[: extractor.n_samples])[:, :-1]
        _, _, probs = self.model.detect_language(features=features, language_detection_segments=1)
        code, prob = pick_language(list(probs), allowed)
        log.info("language %s (p=%.2f)", code, prob)
        return code

    def _speech(self, samples: Any) -> Any:
        """Only the parts with speech (Silero VAD): less to decode, fewer hallucinations."""
        if not self.config.vad:
            return samples
        import numpy as np
        from faster_whisper.vad import VadOptions, collect_chunks, get_speech_timestamps

        chunks = get_speech_timestamps(samples, VadOptions())
        if not chunks:
            return samples[:0]
        parts, _ = collect_chunks(samples, chunks)
        return np.concatenate(parts)

    def transcribe(
        self, audio: BinaryIO, language: str | None, prompt: str | None, words: bool = False
    ) -> Transcription:
        self.encoder.forget()
        samples = decode_audio(audio)
        duration = len(samples) / SAMPLE_RATE
        if words:
            return self._timed(samples, duration, language, prompt)
        speech = self._speech(samples)
        if len(speech) < 0.2 * SAMPLE_RATE:  # silence
            return Transcription("", language, duration)
        lang = self._language(speech, language)
        segments, info = self.model.transcribe(
            speech,
            language=lang,
            beam_size=self.config.beam_size,
            vad_filter=False,  # done above, once
            initial_prompt=prompt or None,
            # Dictation: each segment on its own — avoids Whisper's repetition loops.
            condition_on_previous_text=False,
        )
        text = " ".join(s.text.strip() for s in segments if s.text.strip())
        return Transcription(text, info.language, duration)

    def _timed(
        self, samples: Any, duration: float, language: str | None, prompt: str | None
    ) -> Transcription:
        """Word timestamps on the original timeline: faster-whisper's own VAD maps the times
        back, unlike ``_speech`` which glues the speech together."""
        lang = language or (self.config.languages[0] if len(self.config.languages) == 1 else None)
        segments, info = self.model.transcribe(
            samples,
            language=lang,
            beam_size=self.config.beam_size,
            vad_filter=self.config.vad,
            initial_prompt=prompt or None,
            condition_on_previous_text=False,
            word_timestamps=True,
        )
        parts: list[str] = []
        timed: list[tuple[str, float, float]] = []
        for segment in segments:
            if segment.text.strip():
                parts.append(segment.text.strip())
            for word in segment.words or []:
                token = word.word.strip()
                if token:
                    timed.append((token, round(word.start, 3), round(word.end, 3)))
        return Transcription(" ".join(parts), info.language, duration, tuple(timed))


def speech_parts(samples: Any, vad: bool, max_seconds: float) -> list[Any]:
    """The speech in ``samples`` as pieces of at most ``max_seconds`` (Silero VAD; split at
    pauses). Without VAD: plain slices. Empty list = silence."""
    if not vad:
        step = int(max_seconds * SAMPLE_RATE)
        return [samples[i : i + step] for i in range(0, len(samples), step)]
    from faster_whisper.vad import VadOptions, collect_chunks, get_speech_timestamps

    chunks = get_speech_timestamps(samples, VadOptions(max_speech_duration_s=max_seconds))
    if not chunks:
        return []
    parts, _ = collect_chunks(samples, chunks, max_duration=max_seconds)
    return list(parts)


_LATIN = re.compile(r"[A-Za-z]")
_CYRILLIC = re.compile("[\u0400-\u04ff]")


def script_language(text: str) -> str:
    """GigaAM does not name the language; the letters it wrote do."""
    return "en" if len(_LATIN.findall(text)) > len(_CYRILLIC.findall(text)) else "ru"


class GigaamEngine:
    """GigaAM v4 through onnx-asr. Its full-context encoder is meant for up to ~25 s, so
    longer audio is cut at pauses into pieces of at most ``MAX_SECONDS``."""

    MAX_SECONDS = 20.0

    def __init__(self, config: Config) -> None:
        import onnx_asr
        import onnxruntime as rt

        self.config = config
        options = rt.SessionOptions()
        if config.cpu_threads:
            options.intra_op_num_threads = config.cpu_threads
        options.inter_op_num_threads = 1
        # Without this, the RNN-T decoder's many tiny calls wait on spinning worker
        # threads: 0.5 s a phrase instead of 0.13 s (measured on the i5-12450H).
        options.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self.model: Any = onnx_asr.load_model(
            config.gigaam_model,
            str(model_dir(config.models_dir, config.gigaam_model)),
            quantization="int8",
            sess_options=options,
        )
        self.terms = Terms.load() if config.terms else None

    def transcribe(
        self, audio: BinaryIO, language: str | None, prompt: str | None, words: bool = False
    ) -> Transcription:
        del prompt, words  # no prompt; word times come from Whisper (the router decides)
        samples = decode_audio(audio)
        duration = len(samples) / SAMPLE_RATE
        parts = [
            p
            for p in speech_parts(samples, self.config.vad, self.MAX_SECONDS)
            if len(p) >= 0.2 * SAMPLE_RATE
        ]
        if not parts:  # silence
            return Transcription("", language, duration)
        texts = [str(self.model.recognize(part)).strip() for part in parts]
        text = " ".join(t for t in texts if t)
        lang = language or script_language(text)
        if self.terms is not None and lang == "ru":
            text = self.terms.apply(text)
        return Transcription(text, lang, duration)


def _release_memory() -> None:
    gc.collect()
    # Give the freed heap back to the OS (glibc); harmless elsewhere.
    with contextlib.suppress(OSError, AttributeError):
        ctypes.CDLL("libc.so.6").malloc_trim(0)


class Router:
    """The engine the API talks to. With ``STT_RU_ENGINE=gigaam``: GigaAM for ru/en speech,
    Whisper (loaded lazily, unloaded when idle) for word timestamps and other languages.
    With ``whisper``: Whisper for everything, loaded at start and kept, as before."""

    def __init__(
        self,
        config: Config,
        make_whisper: Callable[[Config], Engine] = WhisperEngine,
        make_gigaam: Callable[[Config], Engine] = GigaamEngine,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.config = config
        self._make_whisper = make_whisper
        self._clock = clock
        self._lock = threading.Lock()  # guards loading, unloading and the use count
        self._whisper_ready = threading.Condition(self._lock)
        self._whisper: Engine | None = None
        self._whisper_loading = False
        self._busy = 0
        self._last_used = clock()
        self.whisper_load_seconds: float | None = None
        self.gigaam: Engine | None = make_gigaam(config) if config.gigaam else None
        if not config.gigaam:
            self._whisper = make_whisper(config)

    # -- routing ---------------------------------------------------------------------
    def route(self, language: str | None, words: bool) -> str:
        if self.gigaam is None or words:
            return "whisper"
        if language is not None:
            return "gigaam" if language in ("ru", "en") else "whisper"
        allowed = self.config.languages
        # GigaAM v4 knows Russian and English and needs no language detection; anything
        # else (or "any language", an empty list) is Whisper's.
        return "gigaam" if allowed and set(allowed) <= {"ru", "en"} else "whisper"

    def transcribe(
        self, audio: BinaryIO, language: str | None, prompt: str | None, words: bool = False
    ) -> Transcription:
        if self.route(language, words) == "gigaam":
            assert self.gigaam is not None
            return self.gigaam.transcribe(audio, language, prompt, words)
        whisper = self._acquire_whisper()
        try:
            return whisper.transcribe(audio, language, prompt, words)
        finally:
            with self._lock:
                self._busy -= 1
                self._last_used = self._clock()

    # -- Whisper's lifetime ----------------------------------------------------------
    def _acquire_whisper(self) -> Engine:
        with self._lock:
            while self._whisper_loading:
                self._whisper_ready.wait()
            if self._whisper is not None:
                self._busy += 1
                return self._whisper
            if not is_complete(self.config.models_dir, self.config.model):
                raise NotReady(f"Whisper model {self.config.model} is not downloaded yet")
            self._whisper_loading = True
        started = self._clock()
        try:
            engine = self._make_whisper(self.config)
        except BaseException:
            with self._lock:
                self._whisper_loading = False
                self._whisper_ready.notify_all()
            raise
        took = self._clock() - started
        log.info("whisper %s loaded on demand in %.1fs", self.config.model, took)
        with self._lock:
            self._whisper, self._whisper_loading = engine, False
            self.whisper_load_seconds = took
            self._busy += 1
            self._whisper_ready.notify_all()
            return engine

    def unload_idle(self) -> bool:
        """Drop Whisper after ``STT_WHISPER_IDLE_SECONDS`` without use (GigaAM mode only).
        Returns True when it was unloaded."""
        idle = self.config.whisper_idle_seconds
        if self.gigaam is None or idle <= 0:
            return False
        with self._lock:
            if self._whisper is None or self._busy or self._clock() - self._last_used < idle:
                return False
            self._whisper = None
        _release_memory()
        log.info("whisper %s unloaded after %.0fs idle", self.config.model, idle)
        return True

    def engines(self) -> dict[str, dict[str, Any]]:
        """For /health: each engine's model and state (loaded | loading | unloaded)."""
        with self._lock:
            whisper_state = (
                "loaded"
                if self._whisper is not None
                else "loading"
                if self._whisper_loading
                else "unloaded"
            )
        out: dict[str, dict[str, Any]] = {}
        if self.gigaam is not None:
            out["gigaam"] = {"model": self.config.gigaam_model, "state": "loaded"}
        out["whisper"] = {
            "model": self.config.model,
            "state": whisper_state,
            "downloaded": is_complete(self.config.models_dir, self.config.model),
        }
        return out
