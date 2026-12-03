"""HTTP API of the render service. Internal network only, no internet, no Docker socket; it
reads and writes only the media volume. One ffmpeg job at a time (the server has 12 threads
shared with Whisper and the rest of moloko). Never logs text or file names — only timings.

GET  /health
POST /v1/probe   {"path"}                → duration, size, which streams
POST /v1/voice   {"src", "dst"}          → the voice with silence at the ends cut (AAC)
POST /v1/render  {"edl", "out", "poster"} → MP4 1080x1920 + a JPEG poster
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from render_server import captions, ffmpeg
from render_server.config import Config
from render_server.edl import Edl

log = logging.getLogger("render")
_REL = r"^[A-Za-z0-9_\-./]{1,500}$"


class Failed(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


class ProbeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str = Field(pattern=_REL)


class VoiceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    src: str = Field(pattern=_REL)
    dst: str = Field(pattern=_REL)


class RenderIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    edl: dict[str, Any]
    out: str = Field(pattern=_REL)
    poster: str = Field(pattern=_REL)


def _error(status: int, message: str) -> JSONResponse:
    return JSONResponse({"error": {"message": message}}, status_code=status)


def summarize_probe(data: dict[str, Any]) -> dict[str, Any]:
    streams = [s for s in data.get("streams") or [] if isinstance(s, dict)]
    video = next(
        (
            s
            for s in streams
            if s.get("codec_type") == "video"
            and not (s.get("disposition") or {}).get("attached_pic")
        ),
        None,
    )
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    duration = (data.get("format") or {}).get("duration")
    width, height = (video or {}).get("width"), (video or {}).get("height")
    rotation = 0
    for side in (video or {}).get("side_data_list") or []:
        if isinstance(side, dict) and "rotation" in side:
            rotation = int(side["rotation"])
    if abs(rotation) in (90, 270) and width and height:  # iPhone portrait clips
        width, height = height, width
    return {
        "duration_s": round(float(duration), 3) if duration else None,
        "width": width,
        "height": height,
        "has_video": video is not None,
        "has_audio": audio is not None,
    }


def create_app(config: Config | None = None) -> FastAPI:
    cfg = config or Config.from_env()
    root = cfg.media_root.resolve()
    gate = asyncio.Semaphore(1)
    app = FastAPI(title="moloko render", docs_url=None, redoc_url=None)

    def resolve(relative: str) -> Path:
        path = (root / relative).resolve()
        if not path.is_relative_to(root) or ".." in Path(relative).parts:
            raise Failed(400, "The path is outside the media volume.")
        return path

    def existing(relative: str) -> Path:
        path = resolve(relative)
        if not path.is_file():
            raise Failed(422, "A media file is missing.")
        return path

    async def run(argv: list[str], limit: float) -> bytes:
        proc = await asyncio.create_subprocess_exec(
            *argv,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            out, err = await asyncio.wait_for(proc.communicate(), limit)
        except TimeoutError:
            proc.kill()
            await proc.wait()
            raise Failed(504, "ffmpeg took too long and was stopped.") from None
        if proc.returncode != 0:
            tail = err.decode("utf-8", "replace").strip().splitlines()[-3:]
            log.warning("%s failed: %s", argv[0], " | ".join(tail))
            raise Failed(500, f"{argv[0]} failed: {' '.join(tail)[:500]}")
        return out

    async def probe(path: Path) -> dict[str, Any]:
        out = await run(ffmpeg.probe_argv(path), 60)
        try:
            return summarize_probe(json.loads(out))
        except ValueError:
            raise Failed(422, "The file cannot be read.") from None

    def part(final: Path) -> Path:
        final.parent.mkdir(parents=True, exist_ok=True)
        return final.with_name(f".{uuid.uuid4().hex}.part{final.suffix}")

    @app.exception_handler(Failed)
    async def failed(_: Any, exc: Failed) -> JSONResponse:
        return _error(exc.status, exc.message)

    @app.get("/health")
    async def health() -> dict[str, Any]:
        return {"status": "ready", "busy": gate.locked()}

    @app.post("/v1/probe")
    async def probe_endpoint(body: ProbeIn) -> dict[str, Any]:
        try:
            return await probe(existing(body.path))
        except Failed as exc:
            if exc.status == 500:  # ffprobe could not read it
                raise Failed(
                    422, "The file is not audio, video or a picture we can read."
                ) from None
            raise

    @app.post("/v1/voice")
    async def voice(body: VoiceIn) -> dict[str, Any]:
        src, dst = existing(body.src), resolve(body.dst)
        async with gate:
            tmp = part(dst)
            try:
                await run(ffmpeg.voice_argv(src, tmp), cfg.timeout_seconds)
                os.replace(tmp, dst)
            finally:
                tmp.unlink(missing_ok=True)
        return await probe(dst)

    @app.post("/v1/render")
    async def render(body: RenderIn) -> dict[str, Any]:
        try:
            edl = Edl.model_validate(body.edl)
        except ValidationError as exc:
            first = exc.errors()[0]
            where = ".".join(str(p) for p in first["loc"])
            raise Failed(422, f"Bad edit list ({where}: {first['msg']}).") from None
        for scene in edl.scenes:
            if scene.visual.path:
                existing(scene.visual.path)
        if edl.voice is not None:
            existing(edl.voice.path)
        out, poster = resolve(body.out), resolve(body.poster)
        async with gate:
            started = time.monotonic()
            with tempfile.TemporaryDirectory(prefix="render-") as scratch:
                ass = Path(scratch) / "captions.ass"
                ass.write_text(captions.build(edl, cfg.font), encoding="utf-8")
                tmp = part(out)
                try:
                    argv = ffmpeg.render_argv(edl, existing, ass, cfg.fonts_dir, tmp, cfg.threads)
                    await run(argv, cfg.timeout_seconds)
                    os.replace(tmp, out)
                finally:
                    tmp.unlink(missing_ok=True)
            at = min(0.5, edl.duration / 2)
            tmp_poster = part(poster)
            try:
                await run(ffmpeg.poster_argv(out, at, tmp_poster), 60)
                os.replace(tmp_poster, poster)
            finally:
                tmp_poster.unlink(missing_ok=True)
            seconds = time.monotonic() - started
        info = await probe(out)
        log.info("rendered %.1fs of video in %.1fs", info["duration_s"] or 0, seconds)
        return {**info, "bytes": out.stat().st_size, "seconds": round(seconds, 1)}

    return app
