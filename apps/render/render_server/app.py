"""HTTP API of the render service. Internal network only, no internet, no Docker socket; it
reads and writes only the media volume. One ffmpeg job at a time (the server has 12 threads
shared with Whisper and the rest of moloko). Never logs text or file names — only timings.

GET  /health
POST /v1/probe   {"path"}                → duration, size, which streams
POST /v1/voice   {"src", "dst"}          → the voice with silence at the ends cut (AAC)
POST /v1/render  {"edl", "out", "poster", "job"?} → MP4 1080x1920 + a JPEG poster
GET  /v1/jobs/{job}         → {"progress": 0…1} of a render in flight
POST /v1/jobs/{job}/cancel  → kills its ffmpeg; the render answers 409 and leaves no files
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import tempfile
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any

from fastapi import FastAPI
from fastapi import Path as PathParam
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from render_server import captions, ffmpeg
from render_server.config import Config
from render_server.edl import Edl

log = logging.getLogger("render")
_REL = r"^[A-Za-z0-9_\-./]{1,500}$"
_JOB = r"^[A-Za-z0-9_-]{1,64}$"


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
    job: str | None = Field(default=None, pattern=_JOB)


@dataclass
class Job:
    """A render the backend can watch and stop. Known from the request until its answer."""

    progress: float = 0.0
    proc: asyncio.subprocess.Process | None = None
    cancelled: bool = False


CANCELLED = "The render was cancelled."
JobId = Annotated[str, PathParam(pattern=_JOB)]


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
    jobs: dict[str, Job] = {}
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

    async def run(
        argv: list[str], limit: float, job: Job | None = None, duration: float = 0.0
    ) -> bytes:
        proc = await asyncio.create_subprocess_exec(
            *argv,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        if job is not None:
            job.proc = proc
            if job.cancelled:
                proc.kill()

        async def stdout() -> bytes:
            assert proc.stdout is not None
            if job is None:
                return await proc.stdout.read()
            async for line in proc.stdout:  # -progress lines while it runs
                value = ffmpeg.progress_of(line, duration)
                if value is not None:
                    job.progress = value
            return b""

        async def finish() -> tuple[bytes, bytes]:
            assert proc.stderr is not None
            out, err = await asyncio.gather(stdout(), proc.stderr.read())
            await proc.wait()
            return out, err

        try:
            out, err = await asyncio.wait_for(finish(), limit)
        except TimeoutError:
            proc.kill()
            await proc.wait()
            raise Failed(504, "ffmpeg took too long and was stopped.") from None
        if job is not None and job.cancelled:
            raise Failed(409, CANCELLED)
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

    async def render_files(edl: Edl, out: Path, poster: Path, job: Job) -> None:
        """The video and its poster as .part files, renamed only when both are made: a
        cancel or a failure at any point leaves nothing behind."""
        with tempfile.TemporaryDirectory(prefix="render-") as scratch:
            ass = Path(scratch) / "captions.ass"
            ass.write_text(captions.build(edl, cfg.font), encoding="utf-8")
            tmp, tmp_poster = part(out), part(poster)
            try:
                argv = ffmpeg.render_argv(edl, existing, ass, cfg.fonts_dir, tmp, cfg.threads)
                await run(argv, cfg.timeout_seconds, job, edl.duration)
                at = min(0.5, edl.duration / 2)
                await run(ffmpeg.poster_argv(tmp, at, tmp_poster), 60, job)
                os.replace(tmp, out)
                os.replace(tmp_poster, poster)
            finally:
                tmp.unlink(missing_ok=True)
                tmp_poster.unlink(missing_ok=True)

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

    def known(job: str) -> Job:
        if job not in jobs:
            raise Failed(404, "No such render job.")
        return jobs[job]

    @app.get("/v1/jobs/{job}")
    async def job_progress(job: JobId) -> dict[str, Any]:
        return {"progress": round(known(job).progress, 3)}

    def stop(job: Job) -> None:
        job.cancelled = True
        if job.proc is not None and job.proc.returncode is None:
            job.proc.kill()

    @app.post("/v1/jobs/{job}/cancel")
    async def cancel(job: JobId) -> dict[str, Any]:
        stop(known(job))
        return {"cancelled": True}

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
        job = Job()
        if body.job is not None:
            if body.job in jobs:  # the worker restarted and asks again: the old run is orphaned
                stop(jobs[body.job])
            jobs[body.job] = job
        try:
            async with gate:
                if job.cancelled:
                    raise Failed(409, CANCELLED)
                started = time.monotonic()
                await render_files(edl, out, poster, job)
                seconds = time.monotonic() - started
        finally:
            if body.job is not None and jobs.get(body.job) is job:
                del jobs[body.job]
        info = await probe(out)
        log.info("rendered %.1fs of video in %.1fs", info["duration_s"] or 0, seconds)
        return {**info, "bytes": out.stat().st_size, "seconds": round(seconds, 1)}

    return app
