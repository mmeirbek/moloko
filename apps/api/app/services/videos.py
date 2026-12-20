"""Video studio (#68): projects, their media, renders and posts.

One service for the web page, the agent tools and the worker, so each way in behaves the same.
Renders are only queued here; the worker runs them (``app/videos/pipeline.py``).
"""

from __future__ import annotations

import asyncio
import os
import uuid
from datetime import UTC, datetime
from pathlib import Path

from fastapi import Request
from redis.asyncio import Redis
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError, Conflict, NotFound
from app.events import bus
from app.models.video import MediaAsset, VideoPost, VideoProject, VideoRender
from app.schemas.videos import (
    AssetOut,
    PostCreate,
    PostOut,
    ProjectCreate,
    ProjectOut,
    ProjectSummary,
    ProjectUpdate,
    RenderOut,
    Scene,
    StockPick,
    StudioStatus,
    UploadKind,
)
from app.services.audit import AuditService
from app.services.files import FileStore, InvalidUpload, receive_upload
from app.services.stt import LocalStt
from app.tasks.queue import TaskQueue
from app.videos import script as scripts
from app.videos import state, stock
from app.videos.render_client import RenderClient, RenderFailed
from app.videos.storage import FOLDERS, MediaStore, extension_for


class RenderOff(AppError):
    status_code = 409
    code = "video_render_off"
    message = "Video rendering is not switched on on this server (docs/deployment.md)."


class RenderBusy(AppError):
    status_code = 409
    code = "video_render_busy"
    message = "This video is already being rendered."


class BadMedia(AppError):
    status_code = 422
    code = "video_bad_media"
    message = "This file cannot be used here."


_UPLOAD_TYPES: dict[str, tuple[str, ...]] = {
    "voice": ("audio/", "video/"),  # iOS records audio/mp4; a video's sound also works
    "clip": ("video/",),
    "image": ("image/",),
}


async def studio_status(settings: Settings) -> StudioStatus:
    providers = [
        name
        for name, key in (
            ("pexels", settings.pexels_api_key),
            ("pixabay", settings.pixabay_api_key),
        )
        if key is not None
    ]
    return StudioStatus(
        render=settings.render_url is not None,
        stock_providers=providers,
        word_timing=await LocalStt(settings).ready(),
        max_upload_bytes=settings.video_upload_max_bytes,
    )


def render_out(render: VideoRender) -> RenderOut:
    out = RenderOut.model_validate(render)
    out.duration_s = (render.timings or {}).get("duration_s")
    out.captions_approx = bool((render.timings or {}).get("captions_approx"))
    return out


class VideoService:
    def __init__(self, db: AsyncSession, settings: Settings) -> None:
        self.db = db
        self.settings = settings
        self.store = MediaStore(settings)

    # --- projects ----------------------------------------------------------------------

    async def get(self, user_id: uuid.UUID, project_id: uuid.UUID) -> VideoProject:
        project = await self.db.get(VideoProject, project_id)
        if project is None or project.user_id != user_id:
            raise NotFound("Video project not found.")
        return project

    async def summaries(
        self, user_id: uuid.UUID, *, archived: bool = False
    ) -> list[ProjectSummary]:
        query = select(VideoProject).where(VideoProject.user_id == user_id)
        query = query.where(
            VideoProject.status == "archived" if archived else VideoProject.status != "archived"
        )
        projects = list(
            (await self.db.execute(query.order_by(VideoProject.updated_at.desc()))).scalars()
        )
        latest = await self._latest_renders([p.id for p in projects])
        poster = await self._latest_posters([p.id for p in projects])
        return [
            ProjectSummary(
                id=p.id,
                title=p.title,
                status=p.status,
                hook=p.hook,
                planned_for=p.planned_for,
                updated_at=p.updated_at,
                poster_asset_id=poster.get(p.id),
                render_status=latest[p.id].status if p.id in latest else None,
            )
            for p in projects
        ]

    async def _latest_renders(self, ids: list[uuid.UUID]) -> dict[uuid.UUID, VideoRender]:
        """The newest render of each project (one owner, a handful of renders per project)."""
        if not ids:
            return {}
        rows = await self.db.execute(
            select(VideoRender)
            .where(VideoRender.project_id.in_(ids))
            .order_by(VideoRender.created_at.desc())
        )
        latest: dict[uuid.UUID, VideoRender] = {}
        for render in rows.scalars():
            latest.setdefault(render.project_id, render)
        return latest

    async def _latest_posters(self, ids: list[uuid.UUID]) -> dict[uuid.UUID, uuid.UUID]:
        if not ids:
            return {}
        rows = await self.db.execute(
            select(VideoRender.project_id, VideoRender.poster_asset_id)
            .where(
                VideoRender.project_id.in_(ids),
                VideoRender.status == "completed",
                VideoRender.poster_asset_id.is_not(None),
            )
            .order_by(VideoRender.created_at.desc())
        )
        posters: dict[uuid.UUID, uuid.UUID] = {}
        for project_id, asset_id in rows.all():
            if asset_id is not None:
                posters.setdefault(project_id, asset_id)
        return posters

    async def out(self, project: VideoProject) -> ProjectOut:
        assets = list(
            (
                await self.db.execute(
                    select(MediaAsset)
                    .where(MediaAsset.project_id == project.id)
                    .order_by(MediaAsset.created_at.desc())
                )
            ).scalars()
        )
        voice = next((a for a in assets if a.id == project.voice_asset_id), None)
        latest = (await self._latest_renders([project.id])).get(project.id)
        posts = list(
            (
                await self.db.execute(
                    select(VideoPost)
                    .where(VideoPost.project_id == project.id)
                    .order_by(VideoPost.posted_at.desc())
                )
            ).scalars()
        )
        scenes = scripts.scenes_of(project.script)
        return ProjectOut(
            id=project.id,
            title=project.title,
            status=project.status,
            language=project.language,
            idea=project.idea,
            hook=project.hook,
            scenes=scenes,
            voice_mode=project.voice_mode,
            voice=AssetOut.model_validate(voice) if voice else None,
            planned_for=project.planned_for,
            notes=project.notes,
            created_at=project.created_at,
            updated_at=project.updated_at,
            latest_render=render_out(latest) if latest else None,
            assets=[
                AssetOut.model_validate(a) for a in assets if a.kind not in ("render", "poster")
            ],
            posts=[PostOut.model_validate(p) for p in posts],
            estimated_seconds=scripts.estimate_seconds(scenes),
        )

    async def create(self, user_id: uuid.UUID, data: ProjectCreate) -> VideoProject:
        project = VideoProject(
            user_id=user_id,
            title=data.title.strip(),
            idea=data.idea.strip(),
            language=data.language,
            planned_for=data.planned_for,
            script=[],
        )
        self.db.add(project)
        await self.db.flush()
        await state.project_changed(self.db, project)
        await bus.commit(self.db)
        return project

    async def update(
        self, user_id: uuid.UUID, project_id: uuid.UUID, data: ProjectUpdate
    ) -> VideoProject:
        project = await self.get(user_id, project_id)
        fields = data.model_dump(exclude_unset=True)
        for name in ("title", "idea", "hook", "notes", "voice_mode", "status"):
            if name in fields and fields[name] is not None:
                setattr(
                    project,
                    name,
                    fields[name].strip() if name in ("title", "hook") else fields[name],
                )
        if data.planned_for is not None:
            project.planned_for = data.planned_for
        elif data.clear_planned_for:
            project.planned_for = None
        if data.scenes is not None:
            await self.set_scenes(project, data.scenes)
        await state.project_changed(self.db, project)
        await bus.commit(self.db)
        return project

    async def set_scenes(self, project: VideoProject, scenes: list[Scene]) -> None:
        """Replace the script. A synthesized voice reads the old text, so it is dropped (the
        next render makes a new one); the owner's own recording stays — they decide."""
        if len(scenes) > self.settings.video_max_scenes:
            raise BadMedia(
                f"At most {self.settings.video_max_scenes} scenes.", code="video_too_many_scenes"
            )
        limit = self.settings.video_scene_max_chars
        if any(len(s.say) > limit for s in scenes):
            raise BadMedia(
                f"A scene's text is longer than {limit} characters.", code="video_scene_too_long"
            )
        ids = {s.asset_id for s in scenes if s.asset_id is not None}
        if ids:
            found = set(
                (
                    await self.db.execute(
                        select(MediaAsset.id).where(
                            MediaAsset.id.in_(ids),
                            MediaAsset.project_id == project.id,
                            MediaAsset.kind.in_(("clip", "image")),
                        )
                    )
                ).scalars()
            )
            if found != ids:
                raise BadMedia("A scene points to a file that is not a clip of this project.")
        old = scripts.text_hash(scripts.scenes_of(project.script))
        project.script = scripts.dump(scenes)
        if scripts.text_hash(scenes) != old and project.voice_asset_id is not None:
            voice = await self.db.get(MediaAsset, project.voice_asset_id)
            if voice is not None and voice.source == "tts":
                project.voice_asset_id = None
        if scenes and project.status == "idea":
            project.status = "scripted"

    async def delete(self, user_id: uuid.UUID, project_id: uuid.UUID) -> None:
        project = await self.get(user_id, project_id)
        await self.db.delete(project)  # assets, renders and posts go with it (FK cascade)
        await AuditService(self.db).record(
            "video.project_deleted",
            "success",
            actor_type="user",
            actor_id=user_id,
            user_id=user_id,
            resource_type="video_project",
            resource_id=str(project_id),
        )
        await bus.emit(
            self.db,
            user_id=user_id,
            type="video.project_updated",
            payload={"project_id": str(project_id), "status": "deleted"},
        )
        await bus.commit(self.db)
        await asyncio.to_thread(self.store.remove_project, project_id)

    # --- media -------------------------------------------------------------------------

    async def receive(
        self, user_id: uuid.UUID, project_id: uuid.UUID, kind: UploadKind, request: Request
    ) -> MediaAsset:
        """Stream an upload into the project's folder (never into memory), probe it with the
        render service when it is on, and keep it as an asset. A voice becomes the project's
        voice."""
        project = await self.get(user_id, project_id)
        await self.db.commit()  # give the connection back: a clip may take minutes to arrive
        folder = self.store.project_dir(project.id) / FOLDERS[kind]
        limits = self.settings.model_copy(
            update={"chat_attachment_max_bytes": self.settings.video_upload_max_bytes}
        )
        received = await receive_upload(
            request, FileStore(limits, root=self.store.root), limits, folder
        )
        content_type = received.content_type.split(";")[0].strip().lower()
        if not content_type.startswith(_UPLOAD_TYPES[kind]):
            received.path.unlink(missing_ok=True)
            raise InvalidUpload(f"A {kind} upload must be {' or '.join(_UPLOAD_TYPES[kind])}*.")
        asset_id = uuid.uuid4()
        relative = self.store.new_relative(
            project.id, FOLDERS[kind], asset_id, extension_for(content_type, received.filename)
        )
        await asyncio.to_thread(os.replace, received.path, self.store.resolve(relative))
        asset = MediaAsset(
            id=asset_id,
            user_id=user_id,
            project_id=project.id,
            kind=kind,
            source="own",
            filename=received.filename,
            content_type=content_type,
            path=relative,
            sha256=received.sha256,
            bytes=received.size,
            meta={},
        )
        client = RenderClient(self.settings)
        if client.configured:
            try:
                probe = await client.probe(relative)
            except RenderFailed as exc:
                await asyncio.to_thread(self.store.resolve(relative).unlink, missing_ok=True)
                raise BadMedia(str(exc)) from None
            wanted = probe.has_audio if kind == "voice" else probe.has_video
            if not wanted:
                await asyncio.to_thread(self.store.resolve(relative).unlink, missing_ok=True)
                raise BadMedia("There is no sound in this file." if kind == "voice" else None)
            asset.duration_s, asset.width, asset.height = (
                probe.duration_s,
                probe.width,
                probe.height,
            )
        project = await self.get(user_id, project_id)
        self.db.add(asset)
        if kind == "voice":
            project.voice_asset_id = asset.id
            project.voice_mode = "own"
        await AuditService(self.db).record(
            "video.media_uploaded",
            "success",
            actor_type="user",
            actor_id=user_id,
            user_id=user_id,
            resource_type="video_project",
            resource_id=str(project.id),
            details={"kind": kind, "bytes": received.size},
        )
        await state.project_changed(self.db, project)
        await bus.commit(self.db)
        return asset

    async def asset(self, user_id: uuid.UUID, asset_id: uuid.UUID) -> tuple[MediaAsset, Path]:
        asset = await self.db.get(MediaAsset, asset_id)
        if asset is None or asset.user_id != user_id:
            raise NotFound("File not found.")
        path = self.store.resolve(asset.path)
        if not await asyncio.to_thread(path.is_file):
            raise NotFound("The file is gone from the media volume.")
        return asset, path

    async def delete_asset(self, user_id: uuid.UUID, asset_id: uuid.UUID) -> None:
        asset, path = await self.asset(user_id, asset_id)
        if asset.project_id is not None:
            project = await self.get(user_id, asset.project_id)
            if project.voice_asset_id == asset.id:
                project.voice_asset_id = None
            scenes = scripts.scenes_of(project.script)
            if any(s.asset_id == asset.id for s in scenes):
                for s in scenes:
                    if s.asset_id == asset.id:
                        s.asset_id = None
                project.script = scripts.dump(scenes)
            await state.project_changed(self.db, project)
        await self.db.delete(asset)
        await bus.commit(self.db)
        await asyncio.to_thread(path.unlink, missing_ok=True)

    async def add_stock(
        self, user_id: uuid.UUID, project_id: uuid.UUID, pick: StockPick, redis: Redis | None
    ) -> MediaAsset:
        """The owner picked a stock clip (the search is repeated, never a URL from the client)
        and, with ``scene``, put it on that scene."""
        project = await self.get(user_id, project_id)
        try:
            clips = await stock.search(self.settings, pick.query, redis=redis)
        except stock.StockFailed as exc:
            raise BadMedia(str(exc), code="video_stock_failed") from None
        clip = next(
            (c for c in clips if c.provider == pick.provider and c.id == pick.clip_id), None
        )
        if clip is None:
            raise NotFound("That stock clip is no longer in the search results.")
        await self.db.commit()
        try:
            asset = await save_stock_clip(self.db, self.settings, project, clip)
        except (stock.StockFailed, OSError) as exc:
            raise BadMedia(str(exc), code="video_stock_failed") from None
        project = await self.get(user_id, project_id)
        scenes = scripts.scenes_of(project.script)
        if pick.scene is not None and 0 <= pick.scene < len(scenes):
            scenes[pick.scene].asset_id = asset.id
            project.script = scripts.dump(scenes)
        await state.project_changed(self.db, project)
        await bus.commit(self.db)
        return asset

    # --- renders -----------------------------------------------------------------------

    async def request_render(
        self, user_id: uuid.UUID, project_id: uuid.UUID, queue: TaskQueue | None
    ) -> VideoRender:
        if self.settings.render_url is None:
            raise RenderOff()
        project = await self.get(user_id, project_id)
        if not scripts.scenes_of(project.script):
            raise Conflict("Write the script first.", code="video_no_script")
        active = (
            await self.db.execute(
                select(VideoRender.id).where(
                    VideoRender.project_id == project.id, VideoRender.status.in_(state.ACTIVE)
                )
            )
        ).first()
        if active is not None:
            raise RenderBusy()
        render = VideoRender(user_id=user_id, project_id=project.id, edl={}, timings={})
        self.db.add(render)
        await self.db.flush()
        await state.set_render(self.db, render)
        await bus.commit(self.db)
        if queue is not None:
            await queue.enqueue_render(render.id)
        return render

    async def get_render(self, user_id: uuid.UUID, render_id: uuid.UUID) -> VideoRender:
        render = await self.db.get(VideoRender, render_id)
        if render is None or render.user_id != user_id:
            raise NotFound("Render not found.")
        return render

    async def cancel_render(self, user_id: uuid.UUID, render_id: uuid.UUID) -> VideoRender:
        """Queued: never starts. Running: the worker stops before its next step, and a running
        ffmpeg is killed; whatever it already made is thrown away."""
        render = await self.get_render(user_id, render_id)
        if render.status not in state.ACTIVE:
            raise Conflict("This render has already finished.", code="video_render_finished")
        running = render.status == "running"
        await state.set_render(self.db, render, "cancelled")
        await bus.commit(self.db)
        client = RenderClient(self.settings)
        if running and client.configured:
            await client.cancel(str(render.id))
        return render

    # --- posts -------------------------------------------------------------------------

    async def add_post(
        self, user_id: uuid.UUID, project_id: uuid.UUID, data: PostCreate
    ) -> VideoPost:
        project = await self.get(user_id, project_id)
        if data.render_id is not None:
            render = await self.get_render(user_id, data.render_id)
            if render.project_id != project.id:
                raise NotFound("Render not found.")
        post = VideoPost(
            user_id=user_id,
            project_id=project.id,
            render_id=data.render_id,
            platform=data.platform,
            url=data.url.strip(),
            posted_at=datetime.now(UTC),
        )
        self.db.add(post)
        project.status = "posted"
        await state.project_changed(self.db, project)
        await bus.commit(self.db)
        return post

    async def delete_post(self, user_id: uuid.UUID, post_id: uuid.UUID) -> None:
        post = await self.db.get(VideoPost, post_id)
        if post is None or post.user_id != user_id:
            raise NotFound("Post not found.")
        project = await self.get(user_id, post.project_id)
        await self.db.delete(post)
        await self.db.flush()
        left = (
            await self.db.execute(select(VideoPost.id).where(VideoPost.project_id == project.id))
        ).first()
        if left is None and project.status == "posted":
            project.status = "ready"
        await state.project_changed(self.db, project)
        await bus.commit(self.db)


async def save_stock_clip(
    db: AsyncSession, settings: Settings, project: VideoProject, clip: stock.StockClip
) -> MediaAsset:
    """Download a stock clip into the project and keep it as an asset with its author, page
    and licence (added to the session, not committed)."""
    store = MediaStore(settings)
    asset_id = uuid.uuid4()
    relative = store.new_relative(project.id, FOLDERS["stock"], asset_id, "mp4")
    size = await stock.download(settings, clip, store.resolve(relative))
    asset = MediaAsset(
        id=asset_id,
        user_id=project.user_id,
        project_id=project.id,
        kind="clip",
        source=clip.provider,
        source_url=clip.page_url,
        author=clip.author[:200],
        licence=stock.LICENCES[clip.provider],
        attribution=f"{clip.author} / {clip.provider.capitalize()}"[:500],
        filename=f"{clip.provider}-{clip.id}.mp4"[:200],
        content_type="video/mp4",
        path=relative,
        bytes=size,
        duration_s=clip.duration_s,
        width=clip.width,
        height=clip.height,
        meta={},
    )
    db.add(asset)
    await db.flush()
    return asset


async def clean_old_media(db: AsyncSession, settings: Settings) -> int:
    """Housekeeping: stock clips of projects posted more than VIDEO_CLEANUP_DAYS ago are
    deleted (they can be downloaded again); the final MP4s and the owner's own files stay."""
    if not settings.video_cleanup_days:
        return 0
    cutoff = datetime.now(UTC).timestamp() - settings.video_cleanup_days * 86_400
    rows = (
        await db.execute(
            select(MediaAsset)
            .join(VideoProject, MediaAsset.project_id == VideoProject.id)
            .where(
                VideoProject.status.in_(("posted", "archived")),
                VideoProject.updated_at < datetime.fromtimestamp(cutoff, UTC),
                MediaAsset.source.in_(("pexels", "pixabay")),
            )
        )
    ).scalars()
    store = MediaStore(settings)
    gone = list(rows)
    for asset in gone:
        await asyncio.to_thread(store.resolve(asset.path).unlink, missing_ok=True)
    if gone:
        await db.execute(delete(MediaAsset).where(MediaAsset.id.in_([a.id for a in gone])))
    return len(gone)
