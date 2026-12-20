"""The render job (ARQ ``render_video``): voice → word timing → stock clips → ffmpeg.

One render runs at a time on the server (the claim takes a lock and refuses while another is
``running``; a finished render starts the next queued one). Every step is recorded on the
render row with an event, so the page shows progress and recovers after a reload. A worker
restart puts a ``running`` render back to ``queued`` (``recover_renders``): each step reuses
what an earlier attempt saved (the voice, its word timing, downloaded clips), so repeating
one costs nothing twice. Failures are never masked: the render is ``failed`` with a reason
the owner can act on.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import UTC, datetime, timedelta
from time import monotonic
from typing import Any

from redis.asyncio import Redis
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.events import bus
from app.models.video import MediaAsset, VideoProject, VideoRender
from app.providers.gateway import ModelGateway
from app.schemas.videos import Scene
from app.services.stt import LocalStt, LocalSttFailed
from app.services.tts import TtsUnavailable, speak
from app.services.videos import save_stock_clip
from app.tasks.queue import TaskEnqueuer
from app.videos import edl as edls
from app.videos import script as scripts
from app.videos import state, stock, timing
from app.videos.render_client import RenderClient, RenderFailed
from app.videos.storage import MediaStore

logger = logging.getLogger("moloko.videos")

_CLAIM_LOCK = 72_015_068  # arbitrary, unique to video renders


class StepFailed(Exception):
    """A reason the owner can act on."""


class Cancelled(Exception):
    pass


async def claim(db: AsyncSession, render_id: uuid.UUID) -> VideoRender | None:
    """queued → running, unless another render is running. Serialized by a lock so two
    workers never both start one."""
    await db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _CLAIM_LOCK})
    render = await db.get(VideoRender, render_id, with_for_update=True)
    if render is None or render.status != "queued":
        await db.rollback()
        return None
    busy = (await db.execute(select(VideoRender.id).where(VideoRender.status == "running"))).first()
    if busy is not None:
        await db.rollback()
        return None
    await state.set_render(db, render, "running", step="voice")
    await bus.commit(db)
    return render


class Pipeline:
    def __init__(
        self,
        sessionmaker: async_sessionmaker[AsyncSession],
        gateway: ModelGateway,
        settings: Settings,
        *,
        render_client: RenderClient | None = None,
        stt: LocalStt | None = None,
        redis: Redis | None = None,
    ) -> None:
        self.sessionmaker = sessionmaker
        self.gateway = gateway
        self.settings = settings
        self.render = render_client or RenderClient(settings)
        self.stt = stt or LocalStt(settings)
        self.redis = redis
        self.store = MediaStore(settings)

    async def run(self, render_id: uuid.UUID, queue: TaskEnqueuer | None = None) -> str | None:
        """Run one render; returns its final status (None = not claimed)."""
        async with self.sessionmaker() as db:
            render = await claim(db, render_id)
            if render is None:
                return None
            project_id = render.project_id
        started = monotonic()
        try:
            result = await self._steps(render_id, project_id)
            status = await self._finish(render_id, "completed", None, result, started)
        except Cancelled:
            status = "cancelled"
        except StepFailed as exc:
            status = await self._finish(render_id, "failed", str(exc), None, started)
        except Exception as exc:
            logger.exception("video_render_crashed", extra={"render_id": str(render_id)})
            status = await self._finish(
                render_id, "failed", f"Internal error ({type(exc).__name__}).", None, started
            )
        await self._start_next(queue)
        return status

    # --- steps -------------------------------------------------------------------------

    async def _step(self, render_id: uuid.UUID, step: str) -> None:
        async with self.sessionmaker() as db:
            render = await db.get(VideoRender, render_id, with_for_update=True)
            if render is None or render.status != "running":
                raise Cancelled()
            await state.set_render(db, render, step=step)
            await bus.commit(db)

    async def _project(self, db: AsyncSession, project_id: uuid.UUID) -> VideoProject:
        project = await db.get(VideoProject, project_id)
        if project is None:
            raise StepFailed("The project was deleted.")
        return project

    async def _steps(self, render_id: uuid.UUID, project_id: uuid.UUID) -> dict[str, object]:
        async with self.sessionmaker() as db:
            project = await self._project(db, project_id)
            scenes = scripts.scenes_of(project.script)
            if not scenes:
                raise StepFailed("The script is empty.")
            hook = project.hook
        voice = await self._voice(project_id, scenes)
        await self._step(render_id, "words")
        approx = False
        if voice is None:
            line = timing.silent(scenes)
        else:
            heard = await self._words(voice, scenes)
            approx = heard is None
            line = timing.with_voice(scenes, heard, voice.duration_s or 0.0)
        await self._step(render_id, "stock")
        visuals = await self._visuals(project_id, scenes)
        await self._step(render_id, "render")
        edl = edls.build(scenes, line, visuals, self._prepared(voice), hook)
        out_id, poster_id = uuid.uuid4(), uuid.uuid4()
        out = self.store.new_relative(project_id, "renders", out_id, "mp4")
        poster = self.store.new_relative(project_id, "renders", poster_id, "jpg")
        await asyncio.to_thread(self.store.resolve(out).parent.mkdir, parents=True, exist_ok=True)
        try:
            done = await self._render(render_id, edl, out, poster)
        except RenderFailed as exc:
            raise StepFailed(str(exc)) from None  # a cancelled render stays cancelled (_finish)
        return {
            "edl": edl,
            "out": out,
            "poster": poster,
            "out_id": out_id,
            "poster_id": poster_id,
            "done": done,
            "approx": approx,
        }

    async def _render(
        self, render_id: uuid.UUID, edl: dict[str, Any], out: str, poster: str
    ) -> dict[str, Any]:
        """The ffmpeg request, with its progress put on the render row (whole percents only, so
        a long render writes at most a hundred events). Cancel kills it by the same job name."""
        job = str(render_id)
        request = asyncio.ensure_future(self.render.render(edl, out, poster, job=job))
        shown: int | None = None
        try:
            while not request.done():
                await asyncio.wait({request}, timeout=self.settings.render_progress_seconds)
                if request.done():
                    break
                try:
                    percent = int(await self.render.progress(job) * 100)
                except RenderFailed:
                    continue  # not started yet (waits for another render) or just finished
                if percent != shown:
                    shown = percent
                    await self._progress(render_id, percent)
            return request.result()
        finally:
            request.cancel()

    async def _progress(self, render_id: uuid.UUID, percent: int) -> None:
        async with self.sessionmaker() as db:
            render = await db.get(VideoRender, render_id, with_for_update=True)
            if render is None or render.status != "running":
                return  # cancelled: the render request ends with the service's 409
            await state.set_render(db, render, progress=percent)
            await bus.commit(db)

    def _prepared(self, voice: MediaAsset | None) -> str | None:
        return str(voice.meta.get("prepared")) if voice is not None else None

    async def _voice(self, project_id: uuid.UUID, scenes: list[Scene]) -> MediaAsset | None:
        """The project's voice, prepared for the render (silence at the ends cut, AAC). TTS
        mode synthesizes one first (priced, through the owner's provider) when there is none."""
        async with self.sessionmaker() as db:
            project = await self._project(db, project_id)
            if project.voice_mode == "none":
                return None
            voice = (
                await db.get(MediaAsset, project.voice_asset_id) if project.voice_asset_id else None
            )
            if voice is None and project.voice_mode == "own":
                raise StepFailed("There is no recording yet: record the voice or choose synthesis.")
            if voice is None:
                voice = await self._synthesize(db, project, scenes)
            if voice.meta.get("prepared") and await asyncio.to_thread(
                self.store.resolve(str(voice.meta["prepared"])).is_file
            ):
                return voice
            prepared = self.store.new_relative(project_id, "voice", uuid.uuid4(), "m4a")
            try:
                probe = await self.render.prepare_voice(voice.path, prepared)
            except RenderFailed as exc:
                raise StepFailed(f"The voice could not be prepared: {exc}") from None
            voice.meta = {**voice.meta, "prepared": prepared}
            voice.duration_s = probe.duration_s
            await db.commit()
            return voice

    async def _synthesize(
        self, db: AsyncSession, project: VideoProject, scenes: list[Scene]
    ) -> MediaAsset:
        text_ = scripts.spoken_text(scenes)
        if not text_:
            raise StepFailed("The scenes have nothing to say: write what to say or record it.")
        user_id, project_id = project.user_id, project.id
        try:
            speech = await speak(db, self.gateway, self.settings, user_id, text_)
        except TtsUnavailable as exc:
            raise StepFailed(f"Speech synthesis is not available: {exc.message}") from None
        asset_id = uuid.uuid4()
        relative = self.store.new_relative(project_id, "voice", asset_id, "mp3")
        path = self.store.resolve(relative)
        await asyncio.to_thread(path.parent.mkdir, parents=True, exist_ok=True)
        await asyncio.to_thread(path.write_bytes, speech.audio)
        voice = MediaAsset(
            id=asset_id,
            user_id=user_id,
            project_id=project_id,
            kind="voice",
            source="tts",
            filename="voice.mp3",
            content_type=speech.media_type,
            path=relative,
            bytes=len(speech.audio),
            meta={},
            attribution=f"synthesized ({speech.engine})",
        )
        db.add(voice)
        project = await self._project(db, project_id)
        project.voice_asset_id = asset_id
        await db.commit()
        return voice

    async def _words(self, voice: MediaAsset, scenes: list[Scene]) -> list[timing.Word] | None:
        """Whisper's word times for this voice, kept on the asset for later renders."""
        if voice.meta.get("words") is not None:
            return [timing.Word(w["w"], w["s"], w["e"]) for w in voice.meta["words"]]
        if not self.stt.configured:
            return None
        prepared = self.store.resolve(str(voice.meta["prepared"]))
        audio = await asyncio.to_thread(prepared.read_bytes)
        async with self.sessionmaker() as db:
            project = await self._project(db, voice.project_id)  # type: ignore[arg-type]
            language = project.language
        try:
            words, _ = await self.stt.words(
                audio, "voice.m4a", "audio/mp4", language, scripts.spoken_text(scenes)
            )
        except LocalSttFailed as exc:
            logger.warning("video_words_failed", extra={"error": str(exc)})
            return None  # captions are then spread over the voice; the video still renders
        heard = [timing.Word(w, s, e) for w, s, e in words]
        async with self.sessionmaker() as db:
            row = await db.get(MediaAsset, voice.id)
            if row is not None:
                row.meta = {**row.meta, "words": [vars(w) for w in heard]}
                await db.commit()
        return heard

    async def _visuals(
        self, project_id: uuid.UUID, scenes: list[Scene]
    ) -> list[edls.Visual | None]:
        """Each scene's picture: the owner's clip, else a stock clip for its query (when a key
        is set; found once and kept on the scene), else None (a colour background)."""
        async with self.sessionmaker() as db:
            ids = [s.asset_id for s in scenes if s.asset_id]
            assets = (
                {
                    a.id: a
                    for a in (
                        await db.execute(select(MediaAsset).where(MediaAsset.id.in_(ids)))
                    ).scalars()
                }
                if ids
                else {}
            )
        out: list[edls.Visual | None] = []
        used: set[str] = {
            f"{a.source}:{a.source_url}"
            for a in assets.values()
            if a.source in ("pexels", "pixabay")
        }
        for index, scene in enumerate(scenes):
            asset = assets.get(scene.asset_id) if scene.asset_id else None
            if asset is None and scene.visual_query.strip() and stock.providers(self.settings):
                asset = await self._stock(project_id, scene.visual_query, used)
                if asset is not None:
                    scene.asset_id = asset.id
                    await self._scene_found(project_id, index, asset.id)
            if asset is None:
                out.append(None)
                continue
            out.append(edls.Visual("image" if asset.kind == "image" else "video", asset.path))
        return out

    async def _scene_found(self, project_id: uuid.UUID, index: int, asset_id: uuid.UUID) -> None:
        """Each found clip is saved on its scene at once, with an event: the page fills that
        scene's card while the others are still searched. Only that scene's picture changes,
        so an edit the owner saved meanwhile is kept."""
        async with self.sessionmaker() as db:
            project = await db.get(VideoProject, project_id, with_for_update=True)
            if project is None:
                raise StepFailed("The project was deleted.")
            current = scripts.scenes_of(project.script)
            if index < len(current) and current[index].asset_id is None:
                current[index].asset_id = asset_id
                project.script = scripts.dump(current)
                await state.project_changed(db, project)
            await bus.commit(db)

    async def _stock(self, project_id: uuid.UUID, query: str, used: set[str]) -> MediaAsset | None:
        try:
            clips = await stock.search(self.settings, query, redis=self.redis)
        except stock.StockFailed as exc:
            logger.warning("video_stock_failed", extra={"error": str(exc)})
            return None
        clip = next((c for c in clips if f"{c.provider}:{c.page_url}" not in used), None)
        if clip is None:
            return None
        used.add(f"{clip.provider}:{clip.page_url}")
        async with self.sessionmaker() as db:
            project = await self._project(db, project_id)
            try:
                asset = await save_stock_clip(db, self.settings, project, clip)
            except (stock.StockFailed, OSError) as exc:
                logger.warning("video_stock_download_failed", extra={"error": str(exc)})
                return None
            await db.commit()
            return asset

    # --- the end -----------------------------------------------------------------------

    async def _finish(
        self,
        render_id: uuid.UUID,
        status: str,
        error: str | None,
        result: dict[str, object] | None,
        started: float,
    ) -> str:
        async with self.sessionmaker() as db:
            render = await db.get(VideoRender, render_id, with_for_update=True)
            if render is None:
                return "deleted"
            if render.status != "running":  # cancelled meanwhile: drop what was made
                if result is not None:
                    for key in ("out", "poster"):
                        path = self.store.resolve(str(result[key]))
                        await asyncio.to_thread(path.unlink, missing_ok=True)
                return render.status
            if result is not None:
                done = result["done"]
                assert isinstance(done, dict)
                for key, kind, ctype, ext in (
                    ("out", "render", "video/mp4", "mp4"),
                    ("poster", "poster", "image/jpeg", "jpg"),
                ):
                    asset_id = result[f"{key}_id"]
                    assert isinstance(asset_id, uuid.UUID)
                    db.add(
                        MediaAsset(
                            id=asset_id,
                            user_id=render.user_id,
                            project_id=render.project_id,
                            kind=kind,
                            source="render",
                            filename=f"moloko-{str(render.project_id)[:8]}.{ext}",
                            content_type=ctype,
                            path=str(result[key]),
                            bytes=int(done.get("bytes") or 0) if key == "out" else 0,
                            duration_s=done.get("duration_s") if key == "out" else None,
                            width=edls.SIZE[0],
                            height=edls.SIZE[1],
                            meta={},
                        )
                    )
                await db.flush()
                render.output_asset_id = result["out_id"]  # type: ignore[assignment]
                render.poster_asset_id = result["poster_id"]  # type: ignore[assignment]
                render.edl = result["edl"]  # type: ignore[assignment]
                render.timings = {
                    "seconds": round(monotonic() - started, 1),
                    "duration_s": done.get("duration_s"),
                    "captions_approx": bool(result.get("approx")),
                }
                project = await db.get(VideoProject, render.project_id)
                if project is not None and project.status in ("idea", "scripted"):
                    project.status = "ready"
                    await state.project_changed(db, project)
            await state.set_render(db, render, status, error=error)
            await bus.commit(db)
            return status

    async def _start_next(self, queue: TaskEnqueuer | None) -> None:
        if queue is None or not hasattr(queue, "enqueue_render"):
            return
        async with self.sessionmaker() as db:
            nxt = (
                await db.execute(
                    select(VideoRender.id)
                    .where(VideoRender.status == "queued")
                    .order_by(VideoRender.created_at)
                    .limit(1)
                )
            ).scalar_one_or_none()
        if nxt is not None:
            await queue.enqueue_render(nxt)


async def recover_renders(
    sessionmaker: async_sessionmaker[AsyncSession], queue: TaskEnqueuer | None
) -> int:
    """Worker start: renders left ``running`` by a stopped worker go back to ``queued``, and
    every queued render is enqueued again."""
    async with sessionmaker() as db:
        running = list(
            (
                await db.execute(
                    select(VideoRender).where(VideoRender.status == "running").with_for_update()
                )
            ).scalars()
        )
        for render in running:
            await state.set_render(db, render, "queued")
        await bus.commit(db)
    return await requeue_stale(sessionmaker, queue, 0)


async def requeue_stale(
    sessionmaker: async_sessionmaker[AsyncSession], queue: TaskEnqueuer | None, after_seconds: int
) -> int:
    """Queued renders whose job may have been lost (Valkey down, a restart) are enqueued again;
    a duplicate job is harmless — only one claim succeeds."""
    if queue is None or not hasattr(queue, "enqueue_render"):
        return 0
    cutoff = datetime.now(UTC) - timedelta(seconds=after_seconds)
    async with sessionmaker() as db:
        ids = list(
            (
                await db.execute(
                    select(VideoRender.id)
                    .where(VideoRender.status == "queued", VideoRender.updated_at <= cutoff)
                    .order_by(VideoRender.created_at)
                    .limit(1)
                )
            ).scalars()
        )
    for render_id in ids:
        await queue.enqueue_render(render_id)
    return len(ids)
