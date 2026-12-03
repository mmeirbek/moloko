"""Video studio (#68): projects, script, media, renders, posts."""

from __future__ import annotations

import uuid
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Query, Request, Response, status
from fastapi.responses import FileResponse

from app.api.deps import CurrentAuth, DbSession, GatewayDep, QueueDep, RedisDep, SettingsDep
from app.schemas.videos import (
    AssetOut,
    PostCreate,
    PostOut,
    ProjectCreate,
    ProjectOut,
    ProjectSummary,
    ProjectUpdate,
    RenderOut,
    StockItem,
    StockPick,
    StudioStatus,
    UploadKind,
)
from app.services.videos import VideoService, render_out, studio_status
from app.videos import stock
from app.videos.writer import write_script

router = APIRouter(prefix="/videos", tags=["videos"])


@router.get("/status", response_model=StudioStatus)
async def get_status(ctx: CurrentAuth, settings: SettingsDep) -> StudioStatus:
    return studio_status(settings)


@router.get("/projects", response_model=list[ProjectSummary])
async def list_projects(
    ctx: CurrentAuth,
    db: DbSession,
    settings: SettingsDep,
    archived: bool = Query(False, description="Archived projects instead of the others"),
) -> list[ProjectSummary]:
    return await VideoService(db, settings).summaries(ctx.user.id, archived=archived)


@router.post("/projects", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
async def create_project(
    body: ProjectCreate, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> ProjectOut:
    service = VideoService(db, settings)
    return await service.out(await service.create(ctx.user.id, body))


@router.get("/projects/{project_id}", response_model=ProjectOut)
async def get_project(
    project_id: uuid.UUID, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> ProjectOut:
    service = VideoService(db, settings)
    return await service.out(await service.get(ctx.user.id, project_id))


@router.patch("/projects/{project_id}", response_model=ProjectOut)
async def update_project(
    project_id: uuid.UUID,
    body: ProjectUpdate,
    ctx: CurrentAuth,
    db: DbSession,
    settings: SettingsDep,
) -> ProjectOut:
    service = VideoService(db, settings)
    return await service.out(await service.update(ctx.user.id, project_id, body))


@router.delete("/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(
    project_id: uuid.UUID, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> Response:
    await VideoService(db, settings).delete(ctx.user.id, project_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/projects/{project_id}/script",
    response_model=ProjectOut,
    summary="moloko writes the hook and scenes from the idea (one priced model call)",
)
async def generate_script(
    project_id: uuid.UUID,
    ctx: CurrentAuth,
    db: DbSession,
    settings: SettingsDep,
    gateway: GatewayDep,
) -> ProjectOut:
    project = await write_script(db, gateway, settings, ctx.user.id, project_id)
    return await VideoService(db, settings).out(project)


@router.post(
    "/projects/{project_id}/assets",
    response_model=AssetOut,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a recording, clip or picture (multipart field “file”, streamed to disk)",
    openapi_extra={
        "requestBody": {
            "content": {
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "properties": {"file": {"type": "string", "format": "binary"}},
                        "required": ["file"],
                    }
                }
            }
        }
    },
)
async def upload_asset(
    project_id: uuid.UUID,
    request: Request,
    ctx: CurrentAuth,
    db: DbSession,
    settings: SettingsDep,
    kind: Annotated[UploadKind, Query(description="voice · clip · image")],
) -> AssetOut:
    asset = await VideoService(db, settings).receive(ctx.user.id, project_id, kind, request)
    return AssetOut.model_validate(asset)


@router.delete("/assets/{asset_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_asset(
    asset_id: uuid.UUID, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> Response:
    await VideoService(db, settings).delete_asset(ctx.user.id, asset_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/media/{asset_id}",
    response_class=Response,
    responses={200: {"content": {"video/mp4": {}, "audio/mp4": {}, "image/jpeg": {}}}},
    summary="A media file (HTTP Range for Safari's player; ?download=true to save it)",
)
async def media(
    asset_id: uuid.UUID,
    ctx: CurrentAuth,
    db: DbSession,
    settings: SettingsDep,
    download: bool = Query(False),
) -> Response:
    asset, path = await VideoService(db, settings).asset(ctx.user.id, asset_id)
    disposition = "attachment" if download else "inline"
    name = asset.filename or path.name
    # Only our own renders and the provider's/owner's media types; never HTML or scripts.
    media_type = (
        asset.content_type
        if asset.content_type.startswith(("video/", "audio/", "image/"))
        and "svg" not in asset.content_type
        else "application/octet-stream"
    )
    return FileResponse(
        path,
        media_type=media_type,
        headers={
            "Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(name)}",
            "Cache-Control": "private, max-age=86400",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; sandbox",
        },
    )


@router.post(
    "/projects/{project_id}/render",
    response_model=RenderOut,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Queue a render (409 video_render_off when the render service is not on)",
)
async def start_render(
    project_id: uuid.UUID,
    ctx: CurrentAuth,
    db: DbSession,
    settings: SettingsDep,
    queue: QueueDep,
) -> RenderOut:
    render = await VideoService(db, settings).request_render(ctx.user.id, project_id, queue)
    return render_out(render)


@router.get("/renders/{render_id}", response_model=RenderOut)
async def get_render(
    render_id: uuid.UUID, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> RenderOut:
    return render_out(await VideoService(db, settings).get_render(ctx.user.id, render_id))


@router.post("/renders/{render_id}/cancel", response_model=RenderOut)
async def cancel_render(
    render_id: uuid.UUID, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> RenderOut:
    return render_out(await VideoService(db, settings).cancel_render(ctx.user.id, render_id))


@router.post(
    "/projects/{project_id}/posts", response_model=PostOut, status_code=status.HTTP_201_CREATED
)
async def add_post(
    project_id: uuid.UUID,
    body: PostCreate,
    ctx: CurrentAuth,
    db: DbSession,
    settings: SettingsDep,
) -> PostOut:
    post = await VideoService(db, settings).add_post(ctx.user.id, project_id, body)
    return PostOut.model_validate(post)


@router.delete("/posts/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_post(
    post_id: uuid.UUID, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> Response:
    await VideoService(db, settings).delete_post(ctx.user.id, post_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/projects/{project_id}/stock",
    response_model=AssetOut,
    status_code=status.HTTP_201_CREATED,
    summary="Download a stock clip from the search into the project (and onto a scene)",
)
async def add_stock(
    project_id: uuid.UUID,
    body: StockPick,
    ctx: CurrentAuth,
    db: DbSession,
    settings: SettingsDep,
    redis: RedisDep,
) -> AssetOut:
    asset = await VideoService(db, settings).add_stock(ctx.user.id, project_id, body, redis)
    return AssetOut.model_validate(asset)


@router.get(
    "/stock/search",
    response_model=list[StockItem],
    summary="Stock clips from Pexels / Pixabay (only with the owner's keys; cached 24 h)",
)
async def stock_search(
    ctx: CurrentAuth,
    settings: SettingsDep,
    redis: RedisDep,
    q: str = Query(min_length=1, max_length=100),
) -> list[StockItem]:
    clips = await _search(settings, q, redis)
    return [
        StockItem(
            provider=c.provider,
            id=c.id,
            preview_url=c.preview_url,
            page_url=c.page_url,
            author=c.author,
            width=c.width,
            height=c.height,
            duration_s=c.duration_s,
        )
        for c in clips
    ]


async def _search(settings: SettingsDep, q: str, redis: RedisDep) -> list[stock.StockClip]:
    from app.core.errors import AppError

    try:
        return await stock.search(settings, q, redis=redis)
    except stock.StockFailed as exc:
        raise AppError(str(exc), code="video_stock_failed", status_code=502) from None
