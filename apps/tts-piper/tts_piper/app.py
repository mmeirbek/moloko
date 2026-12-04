"""HTTP API: ``POST /v1/audio/speech`` (the OpenAI shape) and ``GET /health``.

Reachable only on moloko's internal Docker network (no published port, no internet). Logs
timings, languages and lengths — never the text.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import signal
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any, Literal

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field

from tts_piper.audio import MEDIA_TYPES, encode, resample, silence
from tts_piper.config import Config
from tts_piper.engine import Engine, EngineError, PiperEngine, start_piper
from tts_piper.text import segments
from tts_piper.voices import pick

log = logging.getLogger("tts-piper")

WARM = {"ru": "Привет.", "en": "Hello."}


class SpeechIn(BaseModel):
    model_config = ConfigDict(extra="ignore")  # OpenAI clients may send `instructions` etc.

    input: str = Field(min_length=1)
    model: str = "piper"
    voice: str = ""
    response_format: Literal["mp3", "wav", "pcm", "opus", "aac", "flac"] = "mp3"
    speed: float = Field(1.0, ge=0.25, le=4.0)


class State:
    def __init__(self, config: Config) -> None:
        self.config = config
        self.status = "starting"  # starting | ready | error
        self.detail: str | None = None
        self.engine: Engine | None = None
        self.installed: set[str] = set()
        self.gate = asyncio.Semaphore(config.concurrency)


def _error(status: int, message: str, kind: str) -> JSONResponse:
    return JSONResponse({"error": {"message": message, "type": kind}}, status_code=status)


def installed_voices(config: Config) -> set[str]:
    return {
        p.name.removesuffix(".onnx")
        for p in config.voices_dir.glob("*.onnx")
        if (config.voices_dir / f"{p.name}.json").exists()
    }


async def _warm(state: State) -> None:
    """Load every configured voice once so the first real reply does not wait for it."""
    assert state.engine is not None
    for lang, genders in state.config.voices.items():
        for voice_id in sorted(set(genders.values())):
            started = time.monotonic()
            await state.engine.synthesize(WARM.get(lang, "Hello."), voice_id, None, 0.0)
            log.info("voice %s ready in %.2fs", voice_id, time.monotonic() - started)


@asynccontextmanager
async def _real_engine(state: State) -> AsyncIterator[None]:
    config = state.config
    proc = await start_piper(config)
    engine = PiperEngine(config)
    state.engine = engine

    async def watch() -> None:
        code = await proc.wait()
        # Piper died: stop the whole service so Docker restarts the container.
        log.error("Piper's server exited with code %s; stopping", code)
        os.kill(os.getpid(), signal.SIGTERM)

    watcher = asyncio.create_task(watch())
    deadline = time.monotonic() + config.engine_start_seconds
    while not await engine.ready():
        if time.monotonic() > deadline:
            state.status, state.detail = "error", "Piper's server did not start"
            break
        await asyncio.sleep(0.25)
    else:
        await _warm(state)
        state.status = "ready"
    try:
        yield
    finally:
        watcher.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await watcher
        if proc.returncode is None:
            proc.terminate()
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(proc.wait(), 5)
        await engine.aclose()


def create_app(
    config: Config | None = None, make_engine: Callable[[Config], Engine] | None = None
) -> FastAPI:
    """``make_engine`` = a stand-in for tests; without it Piper's server is started."""
    state = State(config or Config.from_env())

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        state.installed = installed_voices(state.config)
        missing = [v for v in state.config.voice_ids() if v not in state.installed]
        if missing:
            state.status, state.detail = "error", f"voices not installed: {', '.join(missing)}"
            log.error("%s", state.detail)
            yield
            return
        if make_engine is not None:
            state.engine = make_engine(state.config)
            state.status = "ready"
            yield
            return
        async with _real_engine(state):
            yield

    app = FastAPI(title="moloko tts-piper", docs_url=None, redoc_url=None, lifespan=lifespan)

    @app.exception_handler(RequestValidationError)
    async def _invalid(_: Request, exc: RequestValidationError) -> JSONResponse:
        first = exc.errors()[0] if exc.errors() else {}
        where = ".".join(str(x) for x in first.get("loc", ())[1:])
        return _error(
            400, f"{where}: {first.get('msg', 'invalid request')}", "invalid_request_error"
        )

    @app.get("/health")
    async def health() -> JSONResponse:
        body: dict[str, Any] = {
            "status": state.status,
            "voices": state.config.voices,
            "default_gender": state.config.default_gender,
        }
        if state.detail:
            body["detail"] = state.detail
        return JSONResponse(body, status_code=200 if state.status == "ready" else 503)

    @app.get("/v1/audio/voices")
    async def voices() -> dict[str, Any]:
        return {"voices": sorted(state.installed), "languages": state.config.voices}

    @app.post("/v1/audio/speech")
    async def speech(body: SpeechIn) -> Response:
        config = state.config
        if state.status != "ready" or state.engine is None:
            return _error(503, f"the speech service is {state.status}", "server_error")
        if body.response_format not in MEDIA_TYPES:
            return _error(
                400,
                f"response_format {body.response_format} is not supported; use mp3, wav or pcm",
                "invalid_request_error",
            )
        if len(body.input) > config.max_chars:
            return _error(
                400, f"input is longer than {config.max_chars} characters", "invalid_request_error"
            )
        parts = segments(body.input, config.default_language)
        if not parts:
            return _error(400, "input has nothing to read", "invalid_request_error")
        speed = min(4.0, max(0.25, body.speed * config.speed))
        length_scale = None if speed == 1.0 else 1.0 / speed
        started = time.monotonic()
        pcm: list[bytes] = []
        rate = 0
        async with state.gate:
            try:
                for index, (lang, text) in enumerate(parts):
                    voice_id = pick(config, body.voice, lang, state.installed)
                    chunk, chunk_rate = await state.engine.synthesize(
                        text, voice_id, length_scale, config.sentence_silence
                    )
                    rate = rate or chunk_rate
                    if index:
                        pcm.append(silence(config.sentence_silence, rate))
                    pcm.append(resample(chunk, chunk_rate, rate))
            except EngineError as exc:
                log.warning("synthesis failed: %s", exc)
                return _error(502, "Piper did not answer", "server_error")
        audio = encode(b"".join(pcm), rate, body.response_format, config.mp3_kbps)
        took = time.monotonic() - started
        log.info(
            "spoke %d chars (%s) in %.2fs",
            len(body.input),
            "+".join(lang for lang, _ in parts),
            took,
        )
        return Response(
            content=audio,
            media_type=MEDIA_TYPES[body.response_format],
            headers={
                "X-Sample-Rate": str(rate),
                "X-Languages": ",".join(lang for lang, _ in parts),
                "X-Synthesis-Seconds": f"{took:.3f}",
                "Cache-Control": "no-store",
            },
        )

    return app
