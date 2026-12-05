"""Games with the teacher (#127): start, the owner's move (judged by the engine), the teacher's
reply at the chosen strength, hints, takebacks and resigning. Every change of a game writes
``chess.coach.updated`` in the same transaction; after a reload ``GET /chess/coach`` returns the
game as stored. The teacher's words are in ``coach_explain``.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.chess import coach
from app.chess.client import CoachEngine
from app.core.config import Settings
from app.core.errors import AppError, NotFound
from app.events import bus
from app.models.chess_coach import ChessCoachPrefs, ChessCoachSession

START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
RECENT = 8  # moves of the game the model sees before the commented one


class CoachGameClosed(AppError):
    status_code = 409
    code = "chess_coach_game_closed"
    message = "This game is over. Start a new one."


class CoachNotYourTurn(AppError):
    status_code = 409
    code = "chess_coach_not_your_turn"
    message = "That move was already played (or it is not your turn). The board was refreshed."


class CoachNothingToTake(AppError):
    status_code = 409
    code = "chess_coach_nothing_to_take_back"
    message = "There is no move of yours to take back."


# --- prefs -------------------------------------------------------------------------------------


async def get_prefs(db: AsyncSession, user_id: uuid.UUID) -> ChessCoachPrefs:
    prefs = (
        await db.execute(select(ChessCoachPrefs).where(ChessCoachPrefs.user_id == user_id))
    ).scalar_one_or_none()
    if prefs is None:
        prefs = ChessCoachPrefs(user_id=user_id, level=3, remember=True)
        db.add(prefs)
        await db.flush()
    return prefs


# --- reading -----------------------------------------------------------------------------------


async def active_game(db: AsyncSession, user_id: uuid.UUID) -> ChessCoachSession | None:
    return (
        await db.execute(
            select(ChessCoachSession)
            .where(ChessCoachSession.user_id == user_id, ChessCoachSession.status == "active")
            .order_by(ChessCoachSession.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()


async def get_game(
    db: AsyncSession, user_id: uuid.UUID, game_id: uuid.UUID, *, lock: bool = False
) -> ChessCoachSession:
    query = select(ChessCoachSession).where(
        ChessCoachSession.id == game_id, ChessCoachSession.user_id == user_id
    )
    if lock:
        query = query.with_for_update()
    game = (await db.execute(query)).scalar_one_or_none()
    if game is None:
        raise NotFound("Game not found.")
    return game


def my_win(game: ChessCoachSession) -> float | None:
    """The owner's chances in the current position (the engine's stored eval)."""
    position = game.position_eval
    if position is None:
        last = game.moves[-1] if game.moves else None
        if game.result and last:
            mine = "1-0" if game.my_color == "white" else "0-1"
            return 100.0 if game.result == mine else 50.0 if game.result == "1/2-1/2" else 0.0
        return None
    from app.chess import analysis

    white = analysis.position_win(position)
    return round(white if game.my_color == "white" else 100 - white, 1)


# --- engine helpers ----------------------------------------------------------------------------


def _compact(position: dict[str, Any]) -> dict[str, Any]:
    return {
        "fen": position.get("fen"),
        "over": position.get("over"),
        "lines": [
            {
                "cp": line.get("cp"),
                "mate": line.get("mate"),
                "uci": line.get("uci"),
                "san": line.get("san"),
                "pv_uci": list(line.get("pv_uci") or [])[:10],
                "pv_san": list(line.get("pv_san") or [])[:10],
            }
            for line in (position.get("lines") or [])[:3]
        ],
    }


async def _evaluate(
    engine: CoachEngine, settings: Settings, fen: str, multipv: int = 3
) -> dict[str, Any]:
    positions = await engine.evaluate([fen], multipv=multipv, nodes=settings.chess_coach_nodes)
    return _compact(positions[0])


def _result(fen_after: str, over: str | None) -> str | None:
    if over == "checkmate":
        # The side to move in the final position is mated.
        return "0-1" if fen_after.split()[1] == "w" else "1-0"
    if over in ("stalemate", "draw"):
        return "1/2-1/2"
    return None


def _finish(game: ChessCoachSession, status: str, result: str | None) -> None:
    game.status = status
    game.result = result
    game.finished_at = datetime.now(UTC)
    game.position_eval = None


async def _coach_reply(engine: CoachEngine, settings: Settings, game: ChessCoachSession) -> None:
    level = coach.level_of(game.level)
    reply = await engine.play(
        game.fen,
        nodes=min(level.nodes, settings.chess_coach_nodes),
        skill=level.skill,
        elo=level.uci_elo,
        maia=level.maia,
    )
    game.moves = [
        *game.moves,
        {
            "ply": coach.next_ply(game.fen),
            "uci": reply["uci"],
            "san": reply["san"],
            "by": "coach",
            "fen_after": reply["fen_after"],
        },
    ]
    game.fen = reply["fen_after"]
    if reply.get("over"):
        _finish(game, "finished", _result(reply["fen_after"], reply["over"]))


async def _changed(db: AsyncSession, game: ChessCoachSession) -> None:
    await bus.emit(
        db,
        user_id=game.user_id,
        type="chess.coach.updated",
        payload={"game_id": str(game.id), "status": game.status, "plies": len(game.moves)},
    )


async def _after_game(db: AsyncSession, settings: Settings, game: ChessCoachSession) -> None:
    if game.status != "active":
        from app.chess.coach_lessons import remember_weaknesses

        await remember_weaknesses(db, settings, game.user_id)


# --- the game ----------------------------------------------------------------------------------


async def start_game(
    db: AsyncSession,
    engine: CoachEngine,
    settings: Settings,
    user_id: uuid.UUID,
    *,
    level: int,
    color: str,
) -> ChessCoachSession:
    """A new game; an unfinished one is resigned first (one game with the teacher at a time)."""
    old = await active_game(db, user_id)
    if old is not None:
        _finish(old, "resigned", "0-1" if old.my_color == "white" else "1-0")
        await _changed(db, old)
    game = ChessCoachSession(
        user_id=user_id,
        kind="play",
        level=coach.level_of(level).level,
        my_color=color,
        start_fen=START_FEN,
        fen=START_FEN,
        moves=[],
        status="active",
    )
    if color == "black":
        await _coach_reply(engine, settings, game)
    game.position_eval = await _evaluate(engine, settings, game.fen)
    prefs = await get_prefs(db, user_id)
    prefs.level = game.level
    db.add(game)
    await db.flush()
    await _changed(db, game)
    await bus.commit(db)
    return game


async def make_move(
    db: AsyncSession,
    engine: CoachEngine,
    settings: Settings,
    user_id: uuid.UUID,
    game_id: uuid.UUID,
    *,
    uci: str,
    ply: int,
) -> ChessCoachSession:
    """The owner's move at ``ply`` (a resent move gets 409, not a second move): the engine's
    verdict and a template comment are stored with it, then the teacher replies."""
    game = await get_game(db, user_id, game_id, lock=True)
    if game.status != "active":
        raise CoachGameClosed()
    fen_before = game.fen
    if coach.next_ply(fen_before) != ply or coach.turn_of(fen_before) != game.my_color:
        raise CoachNotYourTurn()
    played = (await engine.facts([{"fen": fen_before, "uci": uci}]))[0]["move"]
    if played.get("over"):
        after: dict[str, Any] = {"fen": played["fen_after"], "over": played["over"], "lines": []}
    else:
        after = await _evaluate(engine, settings, played["fen_after"], multipv=1)
    before = game.position_eval or await _evaluate(engine, settings, fen_before)
    verdict = coach.judge(before, after, played["uci"], ply)
    threat = (after.get("lines") or [{}])[0]
    threat_uci, threat_line = str(threat.get("uci") or ""), list(threat.get("pv_san") or [])
    extra = []
    if verdict.best_uci and verdict.best_uci != played["uci"]:
        extra.append({"fen": fen_before, "uci": verdict.best_uci})
    best_tactics: list[dict[str, Any]] = []
    if extra:
        best_tactics = (await engine.facts(extra))[0]["move"]["tactics"]
    bad = verdict.klass in ("inaccuracy", "mistake", "blunder")
    record = {
        "ply": ply,
        "uci": played["uci"],
        "san": played["san"],
        "by": "me",
        "fen_before": fen_before,
        "fen_after": played["fen_after"],
        "class": verdict.klass,
        "win_before": verdict.win_before,
        "win_after": verdict.win_after,
        "best_uci": verdict.best_uci,
        "best_san": verdict.best_san,
        "lines_before": verdict.lines[:3],
        "eval_before": before,
        "threat_uci": threat_uci if bad else "",
        "threat_san": (threat_line[0] if threat_line else "") if bad else "",
        "threat_line": threat_line[:5],
        "tactics": played["tactics"],
        "best_tactics": best_tactics,
        "material": played.get("material"),
        "arrows": coach.arrows_for(
            verdict,
            played["uci"],
            threat_uci,
            best_tactics if bad else played["tactics"],
        ),
        "comment": coach.template_comment(
            verdict,
            played["san"],
            played["tactics"],
            best_tactics,
            threat_line[0] if bad and threat_line else "",
        ),
        "comment_kind": "template",
    }
    game.moves = [*game.moves, record]
    game.fen = played["fen_after"]
    if played.get("over"):
        _finish(game, "finished", _result(played["fen_after"], played["over"]))
    else:
        await _coach_reply(engine, settings, game)
        if game.status == "active":
            game.position_eval = await _evaluate(engine, settings, game.fen)
    await _changed(db, game)
    await _after_game(db, settings, game)
    await bus.commit(db)
    return game


async def hint(
    db: AsyncSession, user_id: uuid.UUID, game_id: uuid.UUID
) -> tuple[ChessCoachSession, dict[str, Any]]:
    """The engine's best move in the current position (already evaluated: no engine call)."""
    game = await get_game(db, user_id, game_id, lock=True)
    if game.status != "active" or coach.turn_of(game.fen) != game.my_color:
        raise CoachNotYourTurn()
    ply = coach.next_ply(game.fen)
    lines = coach.lines_of(game.position_eval or {}, ply)
    if not lines:
        raise CoachGameClosed("The engine has no move here.")
    game.hints += 1
    await _changed(db, game)
    await bus.commit(db)
    best = lines[0]
    return game, {
        "uci": best["uci"],
        "san": best["san"],
        "from_square": best["uci"][:2],
        "to_square": best["uci"][2:4],
        "line": coach.line_text(ply, best["pv_san"][:6]),
        "win": best["win"],
    }


async def takeback(
    db: AsyncSession, settings: Settings, user_id: uuid.UUID, game_id: uuid.UUID
) -> ChessCoachSession:
    """Undo the owner's last move and the teacher's reply to it; a finished game resumes."""
    game = await get_game(db, user_id, game_id, lock=True)
    if game.status == "resigned":
        raise CoachGameClosed()
    moves = list(game.moves)
    while moves and moves[-1]["by"] != "me":
        moves.pop()
    if not moves:
        raise CoachNothingToTake()
    mine = moves.pop()
    game.moves = moves
    game.fen = mine["fen_before"]
    game.position_eval = mine.get("eval_before")
    game.status, game.result, game.finished_at = "active", None, None
    game.takebacks += 1
    await _changed(db, game)
    await bus.commit(db)
    return game


async def resign(
    db: AsyncSession, settings: Settings, user_id: uuid.UUID, game_id: uuid.UUID
) -> ChessCoachSession:
    game = await get_game(db, user_id, game_id, lock=True)
    if game.status != "active":
        raise CoachGameClosed()
    _finish(game, "resigned", "0-1" if game.my_color == "white" else "1-0")
    await _changed(db, game)
    await _after_game(db, settings, game)
    await bus.commit(db)
    return game


async def set_comment(
    db: AsyncSession,
    user_id: uuid.UUID,
    game_id: uuid.UUID,
    ply: int,
    uci: str,
    text: str,
    kind: str,
) -> None:
    """Store the teacher's words on a move (skipped when the move was taken back meanwhile)."""
    game = await get_game(db, user_id, game_id, lock=True)
    moves = list(game.moves)
    for i, move in enumerate(moves):
        if move["ply"] == ply and move["by"] == "me" and move["uci"] == uci:
            moves[i] = {**move, "comment": text, "comment_kind": kind}
            game.moves = moves
            await _changed(db, game)
            break
    await bus.commit(db)
