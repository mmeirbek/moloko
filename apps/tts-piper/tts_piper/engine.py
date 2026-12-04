"""Piper itself: its own HTTP server (``python -m piper_tts.http_server``, GPL-3.0-or-later,
unmodified) runs as a child process on 127.0.0.1 inside this container and keeps the voices
loaded. This package never imports Piper — it only sends it HTTP requests.
"""

from __future__ import annotations

import asyncio
import logging
import sys
from typing import Protocol

import httpx2

from tts_piper.audio import read_wav
from tts_piper.config import Config

log = logging.getLogger("tts-piper")


class EngineError(RuntimeError):
    pass


class Engine(Protocol):
    async def synthesize(
        self, text: str, voice_id: str, length_scale: float | None, sentence_silence: float
    ) -> tuple[bytes, int]: ...

    async def aclose(self) -> None: ...


class PiperEngine:
    def __init__(self, config: Config, transport: httpx2.AsyncBaseTransport | None = None) -> None:
        self.client = httpx2.AsyncClient(
            base_url=config.engine_url, timeout=120.0, transport=transport
        )

    async def ready(self) -> bool:
        try:
            resp = await self.client.get("/health", timeout=2.0)
        except httpx2.HTTPError:
            return False
        return resp.status_code == 200

    async def synthesize(
        self, text: str, voice_id: str, length_scale: float | None, sentence_silence: float
    ) -> tuple[bytes, int]:
        body: dict[str, object] = {
            "text": text,
            "voice": voice_id,
            "sentence_silence": sentence_silence,
        }
        if length_scale is not None:
            body["length_scale"] = length_scale
        try:
            resp = await self.client.post("/synthesize", json=body)
            resp.raise_for_status()
        except httpx2.HTTPError as exc:
            raise EngineError(f"Piper did not answer: {type(exc).__name__}") from exc
        return read_wav(resp.content)

    async def aclose(self) -> None:
        await self.client.aclose()


async def start_piper(config: Config) -> asyncio.subprocess.Process:
    """Start Piper's server with the default Russian voice; the others load on warm-up."""
    first = config.voices[config.default_language][config.default_gender]
    return await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "piper_tts.http_server",
        "--host",
        "127.0.0.1",
        "--port",
        str(config.engine_port),
        "--model",
        str(config.voices_dir / f"{first}.onnx"),
        "--data-dir",
        str(config.voices_dir),
        cwd=str(config.voices_dir),
    )
