"""Analysing imported games: the engine passes, the owner's mistakes, the review; and the
queries the API and the agent tools share.

One game at a time (the worker's tick holds a lock); a game left ``running`` by a restarted
worker goes back to ``queued``. Older games of a first import (priority 0) wait for the owner's
night hours (CHESS_NIGHT_HOURS in the owner's time zone) so the laptop is quiet in the day.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.chess import analysis, review
from app.chess.client import ChessInvalid, ChessUnavailable, Engine
from app.core.config import Settings
from app.core.errors import AppError, NotFound
from app.events import bus
from app.models.chess import ChessGame, ChessMistake
from app.models.provider import ModelConfig, Provider
from app.providers.base import ChatMessage, ChatRequest, ProviderError
from app.providers.gateway import ModelGateway, ModelTarget
from app.services import owner_settings

logger = logging.getLogger("moloko.chess")

FIRST_PASS_CHUNK = 40  # positions per request (each request stays well under its timeout)
DEEP_CHUNK = 6
STATUSES = ("queued", "running", "done", "failed", "skipped")


class AnalysisBusy(AppError):
    status_code = 409
    code = "chess_analysis_running"
    message = "This game is being analysed right now."


# --- time of day -------------------------------------------------------------------------------


def in_night(settings: Settings, local_hour: int) -> bool:
    start, end = (int(x) % 24 for x in settings.chess_night_hours.split("-"))
    return start <= local_hour < end if start <= end else local_hour >= start or local_hour < end


async def night_for(
    db: AsyncSession, user_id: uuid.UUID, settings: Settings, now: datetime
) -> bool:
    from app.outreach.settings import get_settings as outreach_settings
    from app.outreach.settings import local_now

    return in_night(settings, local_now(await outreach_settings(db, user_id), now).hour)


# --- queue -------------------------------------------------------------------------------------


async def _set_status(db: AsyncSession, game: ChessGame, status: str) -> None:
    game.analysis_status = status
    await bus.emit(
        db,
        user_id=game.user_id,
        type="chess.game.updated",
        payload={"game_id": str(game.id), "status": status},
    )


async def requeue_running(sessionmaker: async_sessionmaker[AsyncSession]) -> int:
    """Games left ``running`` by a stopped worker. Call only while holding the analysis lock."""
    async with sessionmaker() as db:
        games = list(
            (
                await db.execute(
                    select(ChessGame)
                    .where(ChessGame.analysis_status == "running")
                    .with_for_update()
                )
            ).scalars()
        )
        for game in games:
            await _set_status(db, game, "queued")
        await bus.commit(db)
    return len(games)


async def claim_next(
    sessionmaker: async_sessionmaker[AsyncSession], settings: Settings, now: datetime
) -> uuid.UUID | None:
    """The next game to analyse (newest first; older backfill only at night) → ``running``."""
    async with sessionmaker() as db:
        base = (
            select(ChessGame)
            .where(ChessGame.analysis_status == "queued")
            .order_by(ChessGame.played_at.desc())
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        game = (await db.execute(base.where(ChessGame.priority >= 1))).scalar_one_or_none()
        if game is None:
            users = (
                await db.execute(
                    select(ChessGame.user_id)
                    .where(ChessGame.analysis_status == "queued", ChessGame.priority < 1)
                    .distinct()
                )
            ).scalars()
            for user_id in list(users):
                if await night_for(db, user_id, settings, now):
                    game = (
                        await db.execute(base.where(ChessGame.user_id == user_id))
                    ).scalar_one_or_none()
                    if game is not None:
                        break
        if game is None:
            return None
        await _set_status(db, game, "running")
        game.analysis_error = None
        await bus.commit(db)
        return game.id


async def reanalyse(db: AsyncSession, user_id: uuid.UUID, game_id: uuid.UUID) -> ChessGame:
    game = await get_game(db, user_id, game_id, lock=True)
    if game.analysis_status == "running":
        raise AnalysisBusy()
    game.priority = 1
    await _set_status(db, game, "queued")
    await bus.commit(db)
    return game


# --- the engine passes -------------------------------------------------------------------------


@dataclass
class GameAnalysis:
    plies: list[dict[str, Any]]
    wins: list[float]  # White's Win% before each ply and after the last
    evals: list[dict[str, Any]]
    found: list[analysis.Found]
    accuracy: float | None
    counts: dict[str, int]


async def _first_pass(engine: Engine, fens: list[str], nodes: int) -> list[dict[str, Any]]:
    positions: list[dict[str, Any]] = []
    for i in range(0, len(fens), FIRST_PASS_CHUNK):
        positions += await engine.evaluate(fens[i : i + FIRST_PASS_CHUNK], nodes=nodes)
    return positions


async def analyse_pgn(
    engine: Engine,
    pgn: str,
    color: str,
    settings: Settings,
    *,
    known: list[dict[str, Any]] | None = None,
    time_control: str = "",
    deep: bool = True,
) -> GameAnalysis:
    """Evaluate every position, find ``color``'s mistakes and (``deep``) look at each again
    with MultiPV. ``known`` = evals after each ply the site already had (Lichess)."""
    parsed = await engine.parse(pgn)
    plies: list[dict[str, Any]] = parsed["plies"]
    fens = [p["fen_before"] for p in plies] + [parsed["final_fen"]]
    best: list[str] = [""] * len(fens)
    if known and len(known) == len(plies):
        start = await engine.evaluate([fens[0]], nodes=settings.chess_nodes_per_ply)
        wins = [analysis.position_win(start[0])] + [float(k["win"]) for k in known]
        scores = [(k.get("cp"), k.get("mate")) for k in known]
    else:
        positions = await _first_pass(engine, fens, settings.chess_nodes_per_ply)
        wins = [analysis.position_win(p) for p in positions]
        scores = []
        for i, p in enumerate(positions):
            top = (p.get("lines") or [{}])[0]
            best[i] = str(top.get("san") or "")
            if i:
                scores.append((top.get("cp"), top.get("mate")))
    evals = [
        {
            "ply": p["ply"],
            "san": p["san"],
            "cp": scores[i][0],
            "mate": scores[i][1],
            "win": round(wins[i + 1], 1),
            "best_san": best[i],
        }
        for i, p in enumerate(plies)
    ]
    found = analysis.find_mistakes(plies, wins, color)
    if deep and found:
        refined: list[analysis.Found] = []
        base_s = analysis.base_seconds(time_control)
        for i in range(0, len(found), DEEP_CHUNK):
            chunk = found[i : i + DEEP_CHUNK]
            deep_lines = await engine.evaluate(
                [f.fen for f in chunk], multipv=3, nodes=settings.chess_nodes_deep
            )
            replies = await engine.evaluate(
                [plies[f.ply - 1]["fen_after"] for f in chunk], nodes=settings.chess_nodes_per_ply
            )
            for f, d, r in zip(chunk, deep_lines, replies, strict=True):
                kept = analysis.refine(f, d, r, base_s=base_s)
                if kept is not None:
                    refined.append(kept)
        found = refined
    else:
        for f in found:
            f.best_san = best[f.ply - 1]
    counts = {
        level: sum(1 for f in found if f.severity == level)
        for level in ("blunder", "mistake", "inaccuracy")
    }
    return GameAnalysis(
        plies=plies,
        wins=wins,
        evals=evals,
        found=found,
        accuracy=analysis.game_accuracy(wins, color),
        counts=counts,
    )


# --- the review --------------------------------------------------------------------------------


async def review_target(
    db: AsyncSession, gateway: ModelGateway, settings: Settings, user_id: uuid.UUID
) -> ModelTarget:
    """CHESS_REVIEW_MODEL → CHAT_SUMMARY_MODEL → the owner's default model (by name)."""
    settings = await owner_settings.effective(db, user_id, settings)
    name = (settings.chess_review_model or settings.chat_summary_model).strip()
    return await model_by_name(db, gateway, user_id, name)


async def model_by_name(
    db: AsyncSession, gateway: ModelGateway, user_id: uuid.UUID, name: str
) -> ModelTarget:
    """One of the owner's enabled models by name; the default model when the name is empty or
    no enabled model has it."""
    default = await gateway.resolve(db, user_id, None)
    if not name or name == default.model:
        return default
    config = (
        await db.execute(
            select(ModelConfig)
            .join(Provider, ModelConfig.provider_id == Provider.id)
            .where(
                ModelConfig.user_id == user_id,
                ModelConfig.model == name,
                ModelConfig.enabled.is_(True),
                Provider.enabled.is_(True),
            )
            .order_by(ModelConfig.is_default.desc(), ModelConfig.created_at)
            .limit(1)
        )
    ).scalar_one_or_none()
    return gateway.target_for(config) if config is not None else default


async def write_review(
    sessionmaker: async_sessionmaker[AsyncSession],
    gateway: ModelGateway,
    settings: Settings,
    user_id: uuid.UUID,
    color: str,
    result: GameAnalysis,
) -> tuple[str, str, str | None]:
    """(text, kind, model). One model call per game, priced and within the monthly limit;
    the template when the review model is off, unusable, over the limit or made things up."""
    from app.services import usage as ledger
    from app.services.usage import ensure_within_budget

    moments = review.pick_moments(
        [
            review.Moment(
                ply=f.ply,
                played_san=f.played_san,
                best_san=f.best_san,
                severity=f.severity,
                phase=f.phase,
                win_before=f.win_before,
                win_after=f.win_after,
                tags=f.tags,
                lines=f.lines,
            )
            for f in result.found
        ]
    )
    template = review.template_review(result.accuracy, result.counts, moments)
    if not moments:
        return template, "template", None
    try:
        async with sessionmaker() as db:
            if not (await owner_settings.effective(db, user_id, settings)).chess_review_enabled:
                return template, "template", None
            target = await review_target(db, gateway, settings, user_id)
            await ensure_within_budget(db, user_id, target)
        answer = await gateway.complete(
            target,
            ChatRequest(
                model=target.model,
                system=review.INSTRUCTIONS,
                messages=(
                    ChatMessage(
                        role="user",
                        content=review.game_data(
                            color, result.accuracy, result.counts, moments, result.plies
                        ),
                    ),
                ),
                max_tokens=settings.chess_review_max_tokens,
            ),
        )
        async with sessionmaker() as db:
            await ledger.record(
                db, user_id=user_id, target=target, usage=answer.usage, source="chess"
            )
            await bus.commit(db)
    except (AppError, ProviderError) as exc:
        logger.info("chess_review_template", extra={"reason": type(exc).__name__})
        return template, "template", None
    text, kept, removed = review.verify(
        answer.text or "", review.allowed_moves(result.plies, moments)
    )
    if kept < 2 or removed > kept:
        logger.warning("chess_review_rejected", extra={"kept": kept, "removed": removed})
        return template, "template", None
    head = template.split("\n\n", 1)[0]
    return f"{head}\n\n{text}", "model_cut" if removed else "model", target.model


async def analyse_game(
    sessionmaker: async_sessionmaker[AsyncSession],
    engine: Engine,
    gateway: ModelGateway,
    settings: Settings,
    game_id: uuid.UUID,
) -> str:
    """Analyse one claimed game and store the result. Returns the final status."""
    async with sessionmaker() as db:
        game = await db.get(ChessGame, game_id)
        if game is None:
            return "gone"
        user_id, pgn, color = game.user_id, game.pgn, game.my_color
        known, time_control = game.evals, game.time_control
    known_lichess = [e for e in known or [] if e.get("source") == "lichess"] or None
    try:
        result = await analyse_pgn(
            engine, pgn, color, settings, known=known_lichess, time_control=time_control
        )
        text, kind, model = await write_review(
            sessionmaker, gateway, settings, user_id, color, result
        )
    except ChessInvalid as exc:
        return await _finish_failed(sessionmaker, game_id, f"Unreadable game: {exc.message}")
    except ChessUnavailable:
        # The service is down: try again later rather than failing the game.
        async with sessionmaker() as db:
            game = await db.get(ChessGame, game_id, with_for_update=True)
            if game is not None:
                await _set_status(db, game, "queued")
                await bus.commit(db)
        raise
    except Exception:
        logger.exception("chess_analysis_failed", extra={"game_id": str(game_id)})
        return await _finish_failed(
            sessionmaker, game_id, "The analysis failed; the server log has the details."
        )
    async with sessionmaker() as db:
        game = await db.get(ChessGame, game_id, with_for_update=True)
        if game is None:
            return "gone"
        await db.execute(delete(ChessMistake).where(ChessMistake.game_id == game_id))
        for f in result.found:
            db.add(
                ChessMistake(
                    game_id=game_id,
                    user_id=user_id,
                    ply=f.ply,
                    fen=f.fen,
                    played_san=f.played_san,
                    best_san=f.best_san,
                    lines=f.lines,
                    win_before=f.win_before,
                    win_after=f.win_after,
                    win_drop=round(f.drop, 1),
                    severity=f.severity,
                    phase=f.phase,
                    tags=f.tags,
                    clock_ms=f.clock_ms,
                )
            )
        game.evals = result.evals
        game.accuracy = result.accuracy
        game.blunders = result.counts["blunder"]
        game.mistakes = result.counts["mistake"]
        game.inaccuracies = result.counts["inaccuracy"]
        game.review, game.review_kind, game.review_model = text, kind, model
        game.analysed_at = datetime.now(UTC)
        game.analysis_error = None
        await _set_status(db, game, "done")
        await bus.commit(db)
    return "done"


async def _finish_failed(
    sessionmaker: async_sessionmaker[AsyncSession], game_id: uuid.UUID, error: str
) -> str:
    async with sessionmaker() as db:
        game = await db.get(ChessGame, game_id, with_for_update=True)
        if game is None:
            return "gone"
        game.analysis_error = error[:500]
        await _set_status(db, game, "failed")
        await bus.commit(db)
    return "failed"


# --- queries -----------------------------------------------------------------------------------


async def get_game(
    db: AsyncSession, user_id: uuid.UUID, game_id: uuid.UUID, *, lock: bool = False
) -> ChessGame:
    query = select(ChessGame).where(ChessGame.id == game_id, ChessGame.user_id == user_id)
    if lock:
        query = query.with_for_update()
    game = (await db.execute(query)).scalar_one_or_none()
    if game is None:
        raise NotFound("Game not found.")
    return game


async def list_games(
    db: AsyncSession,
    user_id: uuid.UUID,
    *,
    speed: str | None = None,
    result: str | None = None,
    before: datetime | None = None,
    limit: int = 50,
) -> list[ChessGame]:
    query = select(ChessGame).where(ChessGame.user_id == user_id)
    if speed:
        query = query.where(ChessGame.speed == speed)
    if result:
        query = query.where(ChessGame.my_result == result)
    if before is not None:
        query = query.where(ChessGame.played_at < before)
    rows = await db.execute(query.order_by(ChessGame.played_at.desc()).limit(limit))
    return list(rows.scalars())


async def game_mistakes(db: AsyncSession, game_id: uuid.UUID) -> list[ChessMistake]:
    rows = await db.execute(
        select(ChessMistake).where(ChessMistake.game_id == game_id).order_by(ChessMistake.ply)
    )
    return list(rows.scalars())


async def status_counts(db: AsyncSession, user_id: uuid.UUID) -> dict[str, int]:
    rows = await db.execute(
        select(ChessGame.analysis_status, func.count())
        .where(ChessGame.user_id == user_id)
        .group_by(ChessGame.analysis_status)
    )
    counts = dict.fromkeys(STATUSES, 0)
    counts.update({status: int(n) for status, n in rows.all()})
    return counts


async def weaknesses(db: AsyncSession, user_id: uuid.UUID, *, games: int = 50) -> dict[str, Any]:
    """Tags and phases of the owner's mistakes in the last ``games`` analysed games."""
    recent = (
        select(ChessGame.id)
        .where(ChessGame.user_id == user_id, ChessGame.analysis_status == "done")
        .order_by(ChessGame.played_at.desc())
        .limit(games)
        .subquery()
    )
    rows = (
        await db.execute(
            select(ChessMistake.severity, ChessMistake.phase, ChessMistake.tags).where(
                ChessMistake.game_id.in_(select(recent.c.id))
            )
        )
    ).all()
    analysed = (await db.execute(select(func.count()).select_from(recent))).scalar() or 0
    tags: dict[str, int] = {}
    phases: dict[str, int] = {}
    severities: dict[str, int] = {}
    for sev, phase, tag_list in rows:
        severities[sev] = severities.get(sev, 0) + 1
        if sev != "inaccuracy":
            phases[phase] = phases.get(phase, 0) + 1
        for tag in tag_list or []:
            tags[tag] = tags.get(tag, 0) + 1
    return {"games": int(analysed), "severities": severities, "phases": phases, "tags": tags}
