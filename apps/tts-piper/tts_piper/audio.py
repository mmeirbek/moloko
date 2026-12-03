"""PCM (16-bit mono) → the response format: mp3 (LAME via lameenc), wav or raw pcm."""

from __future__ import annotations

import array
import io
import wave

import lameenc

MEDIA_TYPES = {"mp3": "audio/mpeg", "wav": "audio/wav", "pcm": "audio/pcm"}


class UnsupportedFormat(ValueError):
    pass


def read_wav(data: bytes) -> tuple[bytes, int]:
    """(16-bit mono PCM, sample rate) from Piper's WAV answer."""
    with wave.open(io.BytesIO(data), "rb") as wav:
        if wav.getsampwidth() != 2 or wav.getnchannels() != 1:
            raise ValueError("expected 16-bit mono WAV from Piper")
        return wav.readframes(wav.getnframes()), wav.getframerate()


def resample(pcm: bytes, source: int, target: int) -> bytes:
    """Linear resampling — only for mixing voices with different rates (all baked ones
    are 22,050 Hz, so normally a no-op)."""
    if source == target or not pcm:
        return pcm
    samples = array.array("h", pcm)
    count = max(1, round(len(samples) * target / source))
    step = (len(samples) - 1) / max(1, count - 1)
    out = array.array("h", bytes(2 * count))
    for i in range(count):
        pos = i * step
        left = int(pos)
        right = min(left + 1, len(samples) - 1)
        frac = pos - left
        out[i] = round(samples[left] * (1 - frac) + samples[right] * frac)
    return out.tobytes()


def silence(seconds: float, rate: int) -> bytes:
    return bytes(2 * int(seconds * rate))


def encode(pcm: bytes, rate: int, fmt: str, mp3_kbps: int = 64) -> bytes:
    if fmt == "pcm":
        return pcm
    if fmt == "wav":
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(rate)
            wav.writeframes(pcm)
        return buf.getvalue()
    if fmt == "mp3":
        encoder = lameenc.Encoder()
        encoder.set_bit_rate(mp3_kbps)
        encoder.set_in_sample_rate(rate)
        encoder.set_channels(1)
        encoder.set_quality(2)
        return bytes(encoder.encode(pcm) + encoder.flush())
    raise UnsupportedFormat(fmt)
