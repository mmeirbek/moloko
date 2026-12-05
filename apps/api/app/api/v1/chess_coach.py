"""The chess teacher (#127): games with the teacher, hints, takebacks, the teacher's streamed
words, "what to do here?", lessons from the owner's games and lesson progress."""

from __future__ import annotations

import logging
import uuid
from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path

from app.api.deps import CurrentAuth, DbSession, GatewayDep, SettingsDep, get_database
from app.api.sse import sse_event, sse_response
from app.chess import coach, coach_explain, coach_lessons, coach_service
from app.chess.client import ChessClient, ChessUnavailable, CoachEngine
from app.core.config import Settings
from app.core.db import Database
from app.events import bus
from app.models.chess_coach import ChessCoachSession
from app.providers.gateway import ModelGateway
from app.schemas.chess_coach import (
    CoachAskIn,
    CoachCommentIn,
    CoachGameOut,
    CoachHintOut,
    CoachLevelOut,
    CoachMoveIn,
    CoachMoveOut,
    CoachOverviewOut,
    CoachPrefsIn,
    CoachPrefsOut,
    CoachStartIn,
    LessonProgressIn,
    LessonProgressOut,
    MistakeGroupOut,
    OpeningOut,
)

logger = logging.getLogger("moloko.chess")
router = APIRouter(prefix="/chess/coach", tags=["chess"])

SSE_DOC: dict[int | str, dict[str, Any]] = {
    200: {
        "description": "Server-Sent Events: facts (arrows, lines), delta (one checked "
        "sentence), done {kind: model | model_cut | template, removed} or error",
        "content": {"text/event-stream": {}},
    }
}


def get_engine(settings: SettingsDep) -> CoachEngine:
    return ChessClient(settings)


EngineDep = Annotated[CoachEngine, Depends(get_engine)]
DatabaseDep = Annotated[Database, Depends(get_database)]


def _engine_on(settings: Settings) -> None:
    if settings.chess_url is None:
        raise ChessUnavailable()


def game_out(game: ChessCoachSession) -> CoachGameOut:
    return CoachGameOut(
        id=game.id,
        level=game.level,
        my_color=game.my_color,
        start_fen=game.start_fen,
        fen=game.fen,
        status=game.status,
        result=game.result,
        moves=[CoachMoveOut.build(m) for m in game.moves],
        my_win=coach_service.my_win(game),
        hints=game.hints,
        takebacks=game.takebacks,
        created_at=game.created_at,
        finished_at=game.finished_at,
    )


@router.get("", response_model=CoachOverviewOut)
async def overview(
    ctx: CurrentAuth, db: DbSession, settings: SettingsDep, gateway: GatewayDep
) -> CoachOverviewOut:
    prefs = await coach_service.get_prefs(db, ctx.user.id)
    game = await coach_service.active_game(db, ctx.user.id)
    out = CoachOverviewOut(
        available=settings.chess_url is not None,
        model=await coach_explain.model_name(db, gateway, settings, ctx.user.id),
        levels=[CoachLevelOut(level=lv.level, elo=lv.elo, kind=lv.kind) for lv in coach.LEVELS],
        prefs=CoachPrefsOut.model_validate(prefs),
        game=game_out(game) if game else None,
    )
    await db.commit()  # the prefs row on the first visit
    return out


@router.put("/prefs", response_model=CoachPrefsOut)
async def put_prefs(
    body: CoachPrefsIn, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> CoachPrefsOut:
    prefs = await coach_service.get_prefs(db, ctx.user.id)
    if body.level is not None:
        prefs.level = body.level
    if body.remember is not None and body.remember != prefs.remember:
        prefs.remember = body.remember
        if body.remember:
            await coach_lessons.remember_weaknesses(db, settings, ctx.user.id)
        else:
            await coach_lessons.forget_weaknesses(db, settings, ctx.user.id)
    await bus.commit(db)
    return CoachPrefsOut.model_validate(prefs)


@router.post("/play", response_model=CoachGameOut, status_code=201)
async def start(
    body: CoachStartIn, ctx: CurrentAuth, db: DbSession, settings: SettingsDep, engine: EngineDep
) -> CoachGameOut:
    """A new game with the teacher (an unfinished one is resigned). As Black, the teacher has
    already made the first move."""
    _engine_on(settings)
    game = await coach_service.start_game(
        db, engine, settings, ctx.user.id, level=body.level, color=body.color
    )
    return game_out(game)


@router.post("/play/{game_id}/move", response_model=CoachGameOut)
async def move(
    game_id: uuid.UUID,
    body: CoachMoveIn,
    ctx: CurrentAuth,
    db: DbSession,
    settings: SettingsDep,
    engine: EngineDep,
) -> CoachGameOut:
    """The owner's move: judged by the engine (class, arrows, a short comment), then the
    teacher's reply is already on the board."""
    _engine_on(settings)
    game = await coach_service.make_move(
        db, engine, settings, ctx.user.id, game_id, uci=body.uci, ply=body.ply
    )
    return game_out(game)


@router.post("/play/{game_id}/hint", response_model=CoachHintOut)
async def hint(game_id: uuid.UUID, ctx: CurrentAuth, db: DbSession) -> CoachHintOut:
    game, best = await coach_service.hint(db, ctx.user.id, game_id)
    return CoachHintOut(**best, game=game_out(game))


@router.post("/play/{game_id}/takeback", response_model=CoachGameOut)
async def takeback(
    game_id: uuid.UUID, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> CoachGameOut:
    return game_out(await coach_service.takeback(db, settings, ctx.user.id, game_id))


@router.post("/play/{game_id}/resign", response_model=CoachGameOut)
async def resign(
    game_id: uuid.UUID, ctx: CurrentAuth, db: DbSession, settings: SettingsDep
) -> CoachGameOut:
    return game_out(await coach_service.resign(db, settings, ctx.user.id, game_id))


def _stream(
    database: Database,
    gateway: ModelGateway,
    settings: Settings,
    user_id: uuid.UUID,
    prepared: coach_explain.Prepared,
) -> Any:
    async def body() -> AsyncIterator[str]:
        try:
            async for name, data in coach_explain.stream(
                database.sessionmaker, gateway, settings, user_id, prepared
            ):
                yield sse_event(name, data)
        except Exception:
            logger.exception("chess_coach_stream_failed")
            yield sse_event("error", {"message": "The teacher could not answer."})

    return sse_response(body())


@router.post("/play/{game_id}/comment", responses=SSE_DOC)
async def comment(
    game_id: uuid.UUID,
    body: CoachCommentIn,
    ctx: CurrentAuth,
    db: DbSession,
    database: DatabaseDep,
    settings: SettingsDep,
    gateway: GatewayDep,
) -> Any:
    """The teacher's words on the owner's move at ``ply``, streamed sentence by sentence and
    stored on the move (a second request replays them without a model call)."""
    game = await coach_service.get_game(db, ctx.user.id, game_id)
    prepared = coach_explain.prepare_comment(game, body.ply, body.why)
    return _stream(database, gateway, settings, ctx.user.id, prepared)


@router.post("/ask", responses=SSE_DOC)
async def ask(
    body: CoachAskIn,
    ctx: CurrentAuth,
    database: DatabaseDep,
    settings: SettingsDep,
    gateway: GatewayDep,
    engine: EngineDep,
) -> Any:
    """ "What to do here?" about a FEN or the final position of a PGN."""
    _engine_on(settings)
    prepared = await coach_explain.prepare_ask(
        engine, settings, fen=body.fen, pgn=body.pgn, question=body.question
    )
    return _stream(database, gateway, settings, ctx.user.id, prepared)


@router.get("/mistakes", response_model=list[MistakeGroupOut])
async def mistakes(ctx: CurrentAuth, db: DbSession) -> list[MistakeGroupOut]:
    groups = await coach_lessons.mistake_groups(db, ctx.user.id)
    return [MistakeGroupOut.model_validate(g) for g in groups]


@router.get("/openings", response_model=list[OpeningOut])
async def openings(ctx: CurrentAuth, db: DbSession, engine: EngineDep) -> list[OpeningOut]:
    return [
        OpeningOut.model_validate(o) for o in await coach_lessons.openings(db, engine, ctx.user.id)
    ]


@router.get("/lessons/progress", response_model=list[LessonProgressOut])
async def lesson_progress(ctx: CurrentAuth, db: DbSession) -> list[LessonProgressOut]:
    return [
        LessonProgressOut.model_validate(p) for p in await coach_lessons.progress(db, ctx.user.id)
    ]


@router.put("/lessons/{lesson_id}/progress", response_model=LessonProgressOut)
async def put_lesson_progress(
    body: LessonProgressIn,
    ctx: CurrentAuth,
    db: DbSession,
    lesson_id: str = Path(pattern=r"^[a-z0-9][a-z0-9_:-]{0,63}$"),
) -> LessonProgressOut:
    row = await coach_lessons.set_progress(
        db, ctx.user.id, lesson_id, step=body.step, completed=body.completed
    )
    return LessonProgressOut.model_validate(row)
