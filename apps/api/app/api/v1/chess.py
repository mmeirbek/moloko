"""Chess: the owner's lichess / chess.com accounts and their analysed games."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Query

from app.api.deps import CurrentAuth, DbSession, SettingsDep
from app.chess import service, sync
from app.schemas.chess import (
    ChessAccountOut,
    ChessAccountsIn,
    ChessGameDetail,
    ChessGameOut,
    ChessOverviewOut,
    ChessSyncOut,
)

router = APIRouter(prefix="/chess", tags=["chess"])


@router.get("", response_model=ChessOverviewOut)
async def overview(ctx: CurrentAuth, db: DbSession, settings: SettingsDep) -> ChessOverviewOut:
    return ChessOverviewOut(
        available=settings.chess_url is not None,
        accounts=[
            ChessAccountOut.model_validate(a) for a in await sync.list_accounts(db, ctx.user.id)
        ],
        statuses=await service.status_counts(db, ctx.user.id),
    )


@router.put("/accounts", response_model=list[ChessAccountOut])
async def put_accounts(
    body: ChessAccountsIn, ctx: CurrentAuth, db: DbSession
) -> list[ChessAccountOut]:
    accounts = await sync.set_accounts(db, ctx.user.id, body.model_dump(exclude_unset=True))
    return [ChessAccountOut.model_validate(a) for a in accounts]


@router.post("/sync", response_model=ChessSyncOut, status_code=202)
async def sync_now(ctx: CurrentAuth, db: DbSession) -> ChessSyncOut:
    """Import at the worker's next tick (within a minute)."""
    return ChessSyncOut(accounts=await sync.request_sync(db, ctx.user.id))


@router.get("/games", response_model=list[ChessGameOut])
async def list_games(
    ctx: CurrentAuth,
    db: DbSession,
    speed: str | None = Query(None, max_length=24),
    result: Literal["win", "loss", "draw"] | None = None,
    before: Annotated[datetime | None, Query(description="Only games played before this")] = None,
    limit: int = Query(50, ge=1, le=200),
) -> list[ChessGameOut]:
    games = await service.list_games(
        db, ctx.user.id, speed=speed, result=result, before=before, limit=limit
    )
    return [ChessGameOut.model_validate(g) for g in games]


@router.get("/games/{game_id}", response_model=ChessGameDetail)
async def get_game(game_id: uuid.UUID, ctx: CurrentAuth, db: DbSession) -> ChessGameDetail:
    game = await service.get_game(db, ctx.user.id, game_id)
    return ChessGameDetail.build(game, await service.game_mistakes(db, game.id))


@router.post("/games/{game_id}/reanalyse", response_model=ChessGameOut)
async def reanalyse(game_id: uuid.UUID, ctx: CurrentAuth, db: DbSession) -> ChessGameOut:
    return ChessGameOut.model_validate(await service.reanalyse(db, ctx.user.id, game_id))
