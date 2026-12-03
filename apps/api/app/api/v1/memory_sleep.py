"""The nightly memory tidy-up: its journal with undo, and the patterns it proposed."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Query

from app.api.deps import CurrentAuth, DbSession, SettingsDep
from app.schemas.memory_sleep import (
    ObservationOut,
    ObservationStatus,
    SleepJournalOut,
    SleepRunOut,
)
from app.services.memory_sleep import SleepService

router = APIRouter(tags=["memory"])


@router.get(
    "/memory-sleep",
    response_model=SleepJournalOut,
    summary="What the nightly tidy-ups changed, newest first",
)
async def journal(
    ctx: CurrentAuth,
    db: DbSession,
    settings: SettingsDep,
    limit: int = Query(10, ge=1, le=100),
) -> SleepJournalOut:
    return await SleepService(db, settings).journal(ctx.user.id, limit)


@router.post(
    "/memory-sleep/runs/{run_id}/items/{item_id}/undo",
    response_model=SleepRunOut,
    summary="Undo one change of a tidy-up",
)
async def undo_item(
    run_id: uuid.UUID, item_id: str, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> SleepRunOut:
    return await SleepService(db, settings).undo(ctx.user.id, run_id, item_id)


@router.post(
    "/memory-sleep/runs/{run_id}/items/{item_id}/accept",
    response_model=SleepRunOut,
    summary="Merge pinned facts as the tidy-up proposed",
)
async def accept_merge(
    run_id: uuid.UUID, item_id: str, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> SleepRunOut:
    return await SleepService(db, settings).decide_merge(ctx.user.id, run_id, item_id, True)


@router.post(
    "/memory-sleep/runs/{run_id}/items/{item_id}/reject",
    response_model=SleepRunOut,
    summary="Keep pinned facts apart (not proposed again)",
)
async def reject_merge(
    run_id: uuid.UUID, item_id: str, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> SleepRunOut:
    return await SleepService(db, settings).decide_merge(ctx.user.id, run_id, item_id, False)


@router.get("/observations", response_model=list[ObservationOut])
async def list_observations(
    ctx: CurrentAuth,
    db: DbSession,
    settings: SettingsDep,
    status: ObservationStatus | None = None,
) -> list[ObservationOut]:
    return await SleepService(db, settings).observations(ctx.user.id, status)


@router.post(
    "/observations/{observation_id}/accept",
    response_model=ObservationOut,
    summary="Accept a pattern: chats see it from now on",
)
async def accept_observation(
    observation_id: uuid.UUID, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> ObservationOut:
    return await SleepService(db, settings).decide_observation(ctx.user.id, observation_id, True)


@router.post(
    "/observations/{observation_id}/reject",
    response_model=ObservationOut,
    summary="Reject a pattern: never shown, never proposed again",
)
async def reject_observation(
    observation_id: uuid.UUID, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> ObservationOut:
    return await SleepService(db, settings).decide_observation(ctx.user.id, observation_id, False)
