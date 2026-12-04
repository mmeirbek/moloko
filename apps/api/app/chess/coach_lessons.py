"""Lessons from the owner's own games (#127): mistakes grouped by what went wrong, the openings
the owner plays, lesson progress, and the "weak spots" note in the project «шахматы».

The built-in lessons are static data in the web app (checked move by move with chess.js in a
test); the backend only stores progress by lesson id.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.chess import service
from app.chess.client import ChessInvalid, ChessUnavailable, Engine
from app.chess.review import PHASE_RU, TAG_RU
from app.core.config import Settings
from app.models.chess import ChessGame, ChessMistake
from app.models.chess_coach import ChessCoachSession, ChessLessonProgress

PROJECT = "шахматы"
NOTE_TITLE = "Шахматы: мои слабые места"
GROUPS = 5
PER_GROUP = 6
OPENINGS = 4
OPENING_PLIES = 12


# --- own mistakes ------------------------------------------------------------------------------


async def mistake_groups(db: AsyncSession, user_id: uuid.UUID) -> list[dict[str, Any]]:
    """The owner's blunders and mistakes from analysed games, grouped by their first tag (or the
    phase when untagged), biggest group first; the newest positions of each."""
    rows = (
        await db.execute(
            select(ChessMistake, ChessGame)
            .join(ChessGame, ChessMistake.game_id == ChessGame.id)
            .where(
                ChessMistake.user_id == user_id,
                ChessMistake.severity.in_(("blunder", "mistake")),
                ChessMistake.best_san != "",
            )
            .order_by(ChessGame.played_at.desc(), ChessMistake.ply)
            .limit(300)
        )
    ).all()
    groups: dict[str, dict[str, Any]] = {}
    for mistake, game in rows:
        key = mistake.tags[0] if mistake.tags else f"phase_{mistake.phase}"
        group = groups.setdefault(key, {"key": key, "count": 0, "positions": []})
        group["count"] += 1
        if len(group["positions"]) < PER_GROUP:
            group["positions"].append(
                {
                    "id": str(mistake.id),
                    "game_id": str(game.id),
                    "fen": mistake.fen,
                    "ply": mistake.ply,
                    "played_san": mistake.played_san,
                    "best_san": mistake.best_san,
                    "severity": mistake.severity,
                    "phase": mistake.phase,
                    "tags": list(mistake.tags or []),
                    "win_before": mistake.win_before,
                    "win_after": mistake.win_after,
                    "lines": [
                        {
                            "san": ln.get("san", ""),
                            "pv_san": list(ln.get("pv_san") or [])[:8],
                            "win": ln.get("win"),
                        }
                        for ln in (mistake.lines or [])[:3]
                    ],
                    "opponent": game.black if game.my_color == "white" else game.white,
                    "played_at": game.played_at,
                }
            )
    return sorted(groups.values(), key=lambda g: -int(g["count"]))[:GROUPS]


# --- the owner's openings ----------------------------------------------------------------------


async def openings(db: AsyncSession, engine: Engine, user_id: uuid.UUID) -> list[dict[str, Any]]:
    """The owner's most played openings by colour, with the first moves of the latest game."""
    rows = (
        await db.execute(
            select(
                ChessGame.my_color,
                ChessGame.opening,
                func.count(),
                func.count().filter(ChessGame.my_result == "win"),
                func.count().filter(ChessGame.my_result == "draw"),
                func.max(ChessGame.played_at),
            )
            .where(ChessGame.user_id == user_id, ChessGame.opening != "")
            .group_by(ChessGame.my_color, ChessGame.opening)
            .order_by(func.count().desc(), func.max(ChessGame.played_at).desc())
            .limit(OPENINGS)
        )
    ).all()
    out: list[dict[str, Any]] = []
    for color, name, games, wins, draws, _latest in rows:
        game = (
            await db.execute(
                select(ChessGame)
                .where(
                    ChessGame.user_id == user_id,
                    ChessGame.my_color == color,
                    ChessGame.opening == name,
                )
                .order_by(ChessGame.played_at.desc())
                .limit(1)
            )
        ).scalar_one()
        moves = [str(e["san"]) for e in (game.evals or [])][:OPENING_PLIES]
        if not moves:
            try:
                parsed = await engine.parse(game.pgn)
                moves = [str(p["san"]) for p in parsed["plies"]][:OPENING_PLIES]
            except (ChessUnavailable, ChessInvalid):
                moves = []
        out.append(
            {
                "name": name,
                "my_color": color,
                "games": int(games),
                "score": round(100 * (int(wins or 0) + 0.5 * int(draws or 0)) / int(games)),
                "moves": moves,
            }
        )
    return out


# --- progress ----------------------------------------------------------------------------------


async def progress(db: AsyncSession, user_id: uuid.UUID) -> list[ChessLessonProgress]:
    rows = await db.execute(
        select(ChessLessonProgress)
        .where(ChessLessonProgress.user_id == user_id)
        .order_by(ChessLessonProgress.updated_at.desc())
    )
    return list(rows.scalars())


async def set_progress(
    db: AsyncSession, user_id: uuid.UUID, lesson_id: str, *, step: int, completed: bool
) -> ChessLessonProgress:
    row = (
        await db.execute(
            select(ChessLessonProgress)
            .where(
                ChessLessonProgress.user_id == user_id, ChessLessonProgress.lesson_id == lesson_id
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if row is None:
        row = ChessLessonProgress(user_id=user_id, lesson_id=lesson_id, step=0)
        db.add(row)
    row.step = step
    if completed and row.completed_at is None:
        row.completed_at = datetime.now(UTC)
    elif not completed and step == 0:
        row.completed_at = None  # "start again"
    row.updated_at = datetime.now(UTC)
    await db.commit()
    return row


# --- memory: the weak spots note ----------------------------------------------------------------


async def weakness_text(db: AsyncSession, user_id: uuid.UUID) -> str | None:
    """A short Russian summary from the engine's analyses (imported games and games with the
    teacher in the last 30 days). None when there is nothing to say yet."""
    parts: list[str] = []
    found = await service.weaknesses(db, user_id)
    if found["games"]:
        tags = sorted(found["tags"].items(), key=lambda kv: -kv[1])[:3]
        if tags:
            parts.append(
                f"По разборам движка ({found['games']} партий): чаще всего — "
                + ", ".join(f"{TAG_RU.get(t, t)} ({n})" for t, n in tags)
                + "."
            )
        if found["phases"]:
            worst = max(found["phases"].items(), key=lambda kv: kv[1])[0]
            parts.append(f"Больше всего ошибок в фазе «{PHASE_RU.get(worst, worst)}».")
    since = datetime.now(UTC) - timedelta(days=30)
    games = (
        await db.execute(
            select(ChessCoachSession.moves).where(
                ChessCoachSession.user_id == user_id, ChessCoachSession.created_at >= since
            )
        )
    ).scalars()
    counts: dict[str, int] = {}
    missed: dict[str, int] = {}
    played = 0
    for moves in games:
        for move in moves or []:
            if move.get("by") != "me":
                continue
            played += 1
            klass = str(move.get("class"))
            counts[klass] = counts.get(klass, 0) + 1
            if klass in ("mistake", "blunder"):
                for t in move.get("best_tactics") or []:
                    if t.get("kind") in ("fork", "pin", "skewer", "discovered_attack", "mate"):
                        missed[t["kind"]] = missed.get(t["kind"], 0) + 1
    if played:
        from app.chess.coach import TACTIC_RU

        text = (
            f"С учителем за 30 дней: {played} ходов, зевков {counts.get('blunder', 0)}, "
            f"ошибок {counts.get('mistake', 0)}, неточностей {counts.get('inaccuracy', 0)}."
        )
        if missed:
            top = sorted(missed.items(), key=lambda kv: -kv[1])[:3]
            text += " Пропущено: " + ", ".join(f"{TACTIC_RU[k]} ({n})" for k, n in top) + "."
        parts.append(text)
    return " ".join(parts) or None


async def remember_weaknesses(db: AsyncSession, settings: Settings, user_id: uuid.UUID) -> None:
    """Refresh the note when the owner keeps it on (in the caller's transaction)."""
    from app.chess.coach_service import get_prefs
    from app.services.memories import MemoryService

    if not (await get_prefs(db, user_id)).remember:
        return
    text = await weakness_text(db, user_id)
    if text:
        await MemoryService(db, settings).keep_note(
            user_id, project=PROJECT, title=NOTE_TITLE, content=text
        )


async def forget_weaknesses(db: AsyncSession, settings: Settings, user_id: uuid.UUID) -> None:
    from app.services.memories import MemoryService

    await MemoryService(db, settings).keep_note(
        user_id, project=PROJECT, title=NOTE_TITLE, content=None
    )
