"""The owner's day planner (#126): the day's blocks, routines, habits, notes and the morning /
evening messages. Scheduled agent tasks stay under ``/schedules``."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime

from fastapi import APIRouter, Query, Request, Response, status

from app.api.deps import CurrentAuth, DbSession, SettingsDep
from app.core.errors import AppError
from app.outreach.rituals import Kind, blocked, get_rituals, ritual, save_rituals
from app.outreach.settings import get_settings, local_now
from app.schemas.planner import (
    BlockCreate,
    BlockOut,
    BlockUpdate,
    DaysOut,
    HabitCheckIn,
    HabitCreate,
    HabitDay,
    HabitOut,
    HabitUpdate,
    NoteIn,
    NoteOut,
    RitualRunOut,
    Rituals,
    RitualsOut,
    RoutineCreate,
    RoutineOut,
    RoutineUpdate,
)
from app.services.planner import MAX_DAYS, PlannerService, habit_out

router = APIRouter(prefix="/planner", tags=["planner"])


class RitualBlocked(AppError):
    status_code = 409
    code = "ritual_blocked"
    message = "moloko writing first is off or paused, so it cannot write now."


@router.get("/days", response_model=DaysOut, summary="Days of the planner (today by default)")
async def get_days(
    ctx: CurrentAuth,
    db: DbSession,
    start: date | None = None,
    count: int = Query(default=1, ge=1, le=MAX_DAYS),
) -> DaysOut:
    return await PlannerService(db).days(ctx.user.id, start, count)


@router.post("/blocks", response_model=BlockOut, status_code=status.HTTP_201_CREATED)
async def create_block(body: BlockCreate, ctx: CurrentAuth, db: DbSession) -> BlockOut:
    return BlockOut.model_validate(await PlannerService(db).create_block(ctx.user.id, body))


@router.patch("/blocks/{block_id}", response_model=BlockOut)
async def update_block(
    block_id: uuid.UUID, body: BlockUpdate, ctx: CurrentAuth, db: DbSession
) -> BlockOut:
    return BlockOut.model_validate(
        await PlannerService(db).update_block(ctx.user.id, block_id, body)
    )


@router.delete(
    "/blocks/{block_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a block (a routine's copy is marked skipped instead)",
)
async def delete_block(block_id: uuid.UUID, ctx: CurrentAuth, db: DbSession) -> Response:
    await PlannerService(db).delete_block(ctx.user.id, block_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/routines", response_model=list[RoutineOut])
async def list_routines(ctx: CurrentAuth, db: DbSession) -> list[RoutineOut]:
    return await PlannerService(db).routines(ctx.user.id)


@router.post("/routines", response_model=RoutineOut, status_code=status.HTTP_201_CREATED)
async def create_routine(body: RoutineCreate, ctx: CurrentAuth, db: DbSession) -> RoutineOut:
    return RoutineOut.model_validate(await PlannerService(db).create_routine(ctx.user.id, body))


@router.patch("/routines/{routine_id}", response_model=RoutineOut)
async def update_routine(
    routine_id: uuid.UUID, body: RoutineUpdate, ctx: CurrentAuth, db: DbSession
) -> RoutineOut:
    return RoutineOut.model_validate(
        await PlannerService(db).update_routine(ctx.user.id, routine_id, body)
    )


@router.delete(
    "/routines/{routine_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Stop a routine (its untouched copies from today on go too)",
)
async def delete_routine(routine_id: uuid.UUID, ctx: CurrentAuth, db: DbSession) -> Response:
    await PlannerService(db).delete_routine(ctx.user.id, routine_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/habits", response_model=list[HabitOut], summary="Habits, archived ones too")
async def list_habits(ctx: CurrentAuth, db: DbSession) -> list[HabitOut]:
    return [habit_out(h) for h in await PlannerService(db).habits(ctx.user.id, archived=True)]


@router.post("/habits", response_model=HabitOut, status_code=status.HTTP_201_CREATED)
async def create_habit(body: HabitCreate, ctx: CurrentAuth, db: DbSession) -> HabitOut:
    return habit_out(await PlannerService(db).create_habit(ctx.user.id, body))


@router.patch("/habits/{habit_id}", response_model=HabitOut)
async def update_habit(
    habit_id: uuid.UUID, body: HabitUpdate, ctx: CurrentAuth, db: DbSession
) -> HabitOut:
    return habit_out(await PlannerService(db).update_habit(ctx.user.id, habit_id, body))


@router.delete(
    "/habits/{habit_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a habit with its history (archive keeps it)",
)
async def delete_habit(habit_id: uuid.UUID, ctx: CurrentAuth, db: DbSession) -> Response:
    await PlannerService(db).delete_habit(ctx.user.id, habit_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put(
    "/habits/{habit_id}/days/{day}",
    response_model=HabitDay,
    summary="Set a habit's count for a day (0 clears it)",
)
async def check_habit(
    habit_id: uuid.UUID, day: date, body: HabitCheckIn, ctx: CurrentAuth, db: DbSession
) -> HabitDay:
    return await PlannerService(db).check_habit(ctx.user.id, habit_id, day, body.count)


@router.put("/notes/{day}", response_model=NoteOut, summary="The day's plan, review, check-in")
async def put_note(day: date, body: NoteIn, ctx: CurrentAuth, db: DbSession) -> NoteOut:
    return await PlannerService(db).put_note(ctx.user.id, day, body)


async def _rituals_out(db: DbSession, user_id: uuid.UUID, settings: SettingsDep) -> RitualsOut:
    s = await get_settings(db, user_id)
    return RitualsOut(
        rituals=await get_rituals(db, user_id),
        blocked=blocked(settings, s, local_now(s, datetime.now(UTC)).date()),
    )


@router.get("/rituals", response_model=RitualsOut, summary="Morning plan and evening review")
async def get_rituals_route(ctx: CurrentAuth, db: DbSession, settings: SettingsDep) -> RitualsOut:
    out = await _rituals_out(db, ctx.user.id, settings)
    await db.commit()
    return out


@router.put("/rituals", response_model=RitualsOut)
async def put_rituals(
    body: Rituals, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> RitualsOut:
    await save_rituals(db, ctx.user.id, body)
    await db.commit()
    return await _rituals_out(db, ctx.user.id, settings)


@router.post(
    "/rituals/{kind}/now",
    response_model=RitualRunOut,
    summary="Send the morning or evening message now (a model call)",
)
async def ritual_now(
    kind: Kind, request: Request, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> RitualRunOut:
    reason = (await _rituals_out(db, ctx.user.id, settings)).blocked
    await db.commit()
    if reason is not None:
        raise RitualBlocked(details={"reason": reason})
    state = request.app.state
    text = await ritual(
        state.db.sessionmaker, state.gateway, settings, ctx.user.id, kind, force=True
    )
    return RitualRunOut(sent=text is not None, message=text)
