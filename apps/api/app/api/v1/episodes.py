from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, Query, Response, status

from app.api.deps import CurrentAuth, DbSession, SettingsDep
from app.schemas.episodes import EpisodeOut, EpisodeUpdate
from app.services.episodes import EpisodeService

router = APIRouter(prefix="/episodes", tags=["memory"])


@router.get(
    "",
    response_model=list[EpisodeOut],
    summary="Episodes: what happened in your life, when, what you felt, how it ended",
)
async def list_episodes(
    ctx: CurrentAuth,
    db: DbSession,
    settings: SettingsDep,
    status_: Literal["open", "closed"] | None = Query(None, alias="status"),
    limit: int = Query(200, ge=1, le=500),
) -> list[EpisodeOut]:
    service = EpisodeService(db, settings)
    rows = await service.list_episodes(ctx.user.id, status=status_, limit=limit)
    return [EpisodeOut.model_validate(e) for e in rows]


@router.patch("/{episode_id}", response_model=EpisodeOut, summary="Edit or close an episode")
async def update_episode(
    episode_id: uuid.UUID,
    body: EpisodeUpdate,
    ctx: CurrentAuth,
    db: DbSession,
    settings: SettingsDep,
) -> EpisodeOut:
    episode = await EpisodeService(db, settings).update(ctx.user.id, episode_id, body)
    return EpisodeOut.model_validate(episode)


@router.delete("/{episode_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Forget an episode")
async def delete_episode(
    episode_id: uuid.UUID, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> Response:
    await EpisodeService(db, settings).delete(ctx.user.id, episode_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
