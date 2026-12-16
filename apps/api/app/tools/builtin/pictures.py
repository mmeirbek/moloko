"""``view_image``: the agent looks at a picture in its workspace (a screenshot, a chart it
made, the owner's photo). The picture reaches the model as an image with this call's result
(``BaseTool.pictures``); a model that cannot see pictures is told so by its adapter."""

from __future__ import annotations

import asyncio
from typing import Any

from app.services.attachments import IMAGE, sniff
from app.services.images import image_size
from app.services.workspaces import workspace_dir
from app.tools.base import (
    BaseTool,
    ToolCategory,
    ToolContext,
    ToolFailed,
    ToolOutput,
    object_schema,
    string_prop,
)
from app.workspaces.paths import resolve

_HEAD = 1 << 16


class ViewImage(BaseTool):
    name = "view_image"
    title = "Look at a picture"
    description = (
        "Look at a picture (PNG, JPEG, WebP, GIF or an iPhone HEIC photo) in the task "
        "workspace: it is attached to the result as an image. To show a picture to the "
        "owner, put ![what it shows](path/in/workspace.png) in your answer."
    )
    group = "files"
    category = ToolCategory.READ
    input_schema = object_schema(
        {"path": string_prop("Picture file relative to the workspace root")}, ["path"]
    )

    async def check_scope(self, ctx: ToolContext, args: dict[str, Any]) -> None:
        ws = await ctx.workspace()
        resolve(workspace_dir(ctx.settings, ws.id), args["path"])

    def pictures(self, args: dict[str, Any], output: str) -> list[str]:
        return [str(args["path"])]

    async def run(self, ctx: ToolContext, args: dict[str, Any]) -> ToolOutput:
        ws = await ctx.workspace()
        path = resolve(workspace_dir(ctx.settings, ws.id), args["path"], must_exist=True)

        def head() -> bytes:
            if not path.is_file():
                raise ToolFailed("Not a file.")
            with path.open("rb") as f:
                return f.read(_HEAD)

        data = await asyncio.to_thread(head)
        sniffed = sniff(data)
        if not sniffed or sniffed[0] != IMAGE:
            raise ToolFailed("Not a picture (only PNG, JPEG, WebP, GIF and HEIC are shown).")
        size = image_size(data, sniffed[1])
        dims = f", {size[0]}x{size[1]}" if size else ""
        return ToolOutput(f"Picture {args['path']} ({sniffed[1]}{dims}) is attached.")


PICTURE_TOOLS: tuple[BaseTool, ...] = (ViewImage(),)
