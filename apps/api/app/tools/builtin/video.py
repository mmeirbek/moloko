"""Video studio tools (#68) for the «Видеопродюсер» agent: plan and script videos, find stock
clips, queue a render. Voice and captions are pipeline steps, not tools — fewer ways for a
model to misuse them. Everything goes through ``VideoService`` like the web page.
"""

from __future__ import annotations

import functools
import json
import uuid
from collections.abc import Callable, Coroutine
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError
from app.memory.context import RECORDS_HEADER, fence_record
from app.schemas.videos import ProjectCreate, ProjectUpdate, Scene
from app.services.videos import VideoService
from app.tools.base import (
    BaseTool,
    OperationInfo,
    ScopeError,
    ToolCategory,
    ToolContext,
    ToolFailed,
    ToolOutput,
    object_schema,
    string_prop,
)
from app.videos import script as scripts
from app.videos import stock

ID = {"type": "string", "maxLength": 64}
SCENE = object_schema(
    {
        "say": string_prop("What the owner says in this scene", maxLength=4000),
        "on_screen": string_prop("Big text on screen, at most 6 words", maxLength=200),
        "visual_query": string_prop(
            "2-5 English words for a vertical stock clip; empty = the owner films it",
            maxLength=200,
        ),
    },
    ["say"],
)


Run = Callable[[Any, ToolContext, dict[str, Any]], Coroutine[Any, Any, ToolOutput]]


def _owner_errors(run: Run) -> Run:
    """The service's errors (not found, render off, already rendering…) are messages for the
    model, not crashes."""

    @functools.wraps(run)
    async def wrapper(self: Any, ctx: ToolContext, args: dict[str, Any]) -> ToolOutput:
        try:
            return await run(self, ctx, args)
        except AppError as exc:
            raise ToolFailed(exc.message) from None

    return wrapper


def _uuid(value: str, what: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except ValueError:
        raise ScopeError(f"{what} must be an id from video_list") from None


class VideoList(BaseTool):
    name = "video_list"
    title = "List videos"
    description = (
        "The owner's video projects (title, status, planned date, last render), or one project "
        "in full with project_id: hook, scenes, voice, renders, where it was posted."
    )
    group = "video"
    category = ToolCategory.READ
    input_schema = object_schema(
        {"project_id": ID, "archived": {"type": "boolean"}},
        [],
    )

    def describe(self, args: dict[str, Any]) -> OperationInfo:
        return OperationInfo(summary="List video projects", consequences="Read-only.")

    @_owner_errors
    async def run(self, ctx: ToolContext, args: dict[str, Any]) -> ToolOutput:
        async with ctx.sessionmaker() as db:
            service = VideoService(db, ctx.settings)
            if args.get("project_id"):
                project = await service.get(ctx.user_id, _uuid(args["project_id"], "project_id"))
                out = await service.out(project)
                body = out.model_dump_json(exclude={"assets"}, indent=1)
                return ToolOutput(
                    "\n".join([RECORDS_HEADER, fence_record("video", {"id": str(out.id)}, body)])
                )
            rows = await service.summaries(ctx.user_id, archived=bool(args.get("archived")))
        if not rows:
            return ToolOutput("There are no video projects yet.")
        lines = [
            f"- {r.id} · {r.status} · {r.title}"
            + (f" · planned {r.planned_for:%Y-%m-%d %H:%M}" if r.planned_for else "")
            + (f" · render {r.render_status}" if r.render_status else "")
            for r in rows
        ]
        return ToolOutput("\n".join([RECORDS_HEADER, fence_record("videos", {}, "\n".join(lines))]))


class VideoProjectSave(BaseTool):
    name = "video_project_save"
    title = "Save a video project"
    description = (
        "Create a video project (no project_id) or change one: title, idea, hook, scenes (the "
        "whole script; a scene's clip stays when its visual_query is unchanged), planned_for "
        "(ISO date-time, the publishing calendar), voice_mode (own = the owner records it, "
        "the default; tts = synthesized draft; none = silent draft)."
    )
    group = "video"
    category = ToolCategory.WRITE
    input_schema = object_schema(
        {
            "project_id": ID,
            "title": string_prop("Short title", maxLength=200),
            "idea": string_prop("What the video is about", maxLength=4000),
            "hook": string_prop("The first words, at most 8", maxLength=200),
            "scenes": {"type": "array", "items": SCENE, "maxItems": 40},
            "planned_for": string_prop("When to publish, ISO 8601", maxLength=40),
            "voice_mode": {"type": "string", "enum": ["own", "tts", "none"]},
        },
        [],
    )

    async def check_scope(self, ctx: ToolContext, args: dict[str, Any]) -> None:
        if not args.get("project_id") and not (args.get("title") or "").strip():
            raise ScopeError("a new project needs a title")
        if args.get("project_id"):
            _uuid(args["project_id"], "project_id")
        if len(args.get("scenes") or []) > ctx.settings.video_max_scenes:
            raise ScopeError(f"at most {ctx.settings.video_max_scenes} scenes")
        if args.get("planned_for"):
            try:
                datetime.fromisoformat(args["planned_for"])
            except ValueError:
                raise ScopeError("planned_for must be an ISO date-time") from None

    def describe(self, args: dict[str, Any]) -> OperationInfo:
        what = args.get("title") or args.get("project_id") or "video"
        return OperationInfo(
            summary=f"Save video project: {str(what)[:80]}",
            resources=["video projects"],
            consequences="Creates or changes a video project's script and plan.",
        )

    @_owner_errors
    async def run(self, ctx: ToolContext, args: dict[str, Any]) -> ToolOutput:
        planned = datetime.fromisoformat(args["planned_for"]) if args.get("planned_for") else None
        async with ctx.sessionmaker() as db:
            service = VideoService(db, ctx.settings)
            if args.get("project_id"):
                project = await service.get(ctx.user_id, uuid.UUID(args["project_id"]))
            else:
                project = await service.create(
                    ctx.user_id,
                    ProjectCreate(title=args["title"].strip(), idea=args.get("idea") or ""),
                )
            update = ProjectUpdate(
                title=args.get("title") or None,
                idea=args.get("idea"),
                hook=args.get("hook"),
                voice_mode=args.get("voice_mode"),
                planned_for=planned,
                scenes=_merge(project.script, args["scenes"]) if "scenes" in args else None,
            )
            project = await service.update(ctx.user_id, project.id, update)
        return ToolOutput(
            f"Saved video project {project.id} ({project.status}). The owner can open it at "
            f"/videos/{project.id}."
        )


def _merge(old: list[dict[str, Any]], new: list[dict[str, Any]]) -> list[Scene]:
    """New scenes from the model; a scene keeps its clip when its visual_query did not change."""
    before = scripts.scenes_of(old)
    out: list[Scene] = []
    for i, item in enumerate(new):
        scene = Scene(
            say=str(item.get("say") or "").strip(),
            on_screen=str(item.get("on_screen") or "").strip(),
            visual_query=str(item.get("visual_query") or "").strip(),
        )
        if i < len(before) and before[i].visual_query == scene.visual_query:
            scene.asset_id = before[i].asset_id
        out.append(scene)
    return out


class StockSearch(BaseTool):
    name = "stock_search"
    title = "Search stock clips"
    description = (
        "Search free stock video clips (Pexels, Pixabay; vertical first) for a scene. Returns "
        "provider, id, author, size, length and page. Use stock clips as inserts only: the "
        "owner's own footage and voice keep a video original."
    )
    group = "video"
    category = ToolCategory.READ
    input_schema = object_schema({"query": string_prop("English words", maxLength=100)}, ["query"])

    async def available(self, db: AsyncSession, user_id: uuid.UUID, settings: Settings) -> bool:
        return bool(stock.providers(settings))

    def describe(self, args: dict[str, Any]) -> OperationInfo:
        return OperationInfo(summary=f"Search stock clips: {args['query'][:80]}")

    @_owner_errors
    async def run(self, ctx: ToolContext, args: dict[str, Any]) -> ToolOutput:
        try:
            clips = await stock.search(ctx.settings, args["query"])
        except stock.StockFailed as exc:
            raise ToolFailed(str(exc)) from None
        if not clips:
            return ToolOutput("No clips found.")
        rows = [
            {
                "provider": c.provider,
                "id": c.id,
                "author": c.author,
                "size": f"{c.width}x{c.height}",
                "seconds": c.duration_s,
                "page": c.page_url,
            }
            for c in clips[:8]
        ]
        body = json.dumps(rows, ensure_ascii=False, indent=1)
        return ToolOutput("\n".join([RECORDS_HEADER, fence_record("stock", {}, body)]))


class VideoRenderTool(BaseTool):
    name = "video_render"
    title = "Render a video"
    description = (
        "Queue a render of a project: voice (the owner's recording, or synthesis in tts mode), "
        "captions, clips → a 1080x1920 MP4. Returns at once with the render id; it takes a few "
        "minutes and the owner sees it on the project page."
    )
    group = "video"
    category = ToolCategory.WRITE
    input_schema = object_schema({"project_id": ID}, ["project_id"])

    async def available(self, db: AsyncSession, user_id: uuid.UUID, settings: Settings) -> bool:
        return settings.render_url is not None

    async def check_scope(self, ctx: ToolContext, args: dict[str, Any]) -> None:
        _uuid(args["project_id"], "project_id")

    def describe(self, args: dict[str, Any]) -> OperationInfo:
        return OperationInfo(
            summary=f"Render video {args['project_id']}",
            resources=["video projects", "render service"],
            consequences=(
                "Runs the render (a few minutes of CPU); in tts mode the voice is synthesized "
                "through the owner's provider, which costs money."
            ),
        )

    @_owner_errors
    async def run(self, ctx: ToolContext, args: dict[str, Any]) -> ToolOutput:
        from app.tasks.queue import TaskQueue

        queue = TaskQueue(ctx.settings.redis_url)
        try:
            async with ctx.sessionmaker() as db:
                render = await VideoService(db, ctx.settings).request_render(
                    ctx.user_id, uuid.UUID(args["project_id"]), queue
                )
        finally:
            await queue.close()
        return ToolOutput(f"Render {render.id} queued.")


VIDEO_TOOLS: tuple[BaseTool, ...] = (
    VideoList(),
    VideoProjectSave(),
    StockSearch(),
    VideoRenderTool(),
)
