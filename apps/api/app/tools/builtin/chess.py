"""Chess for agents (group ``chess``): the owner's imported games, their reviews, the engine.

* ``chess_games`` (read) — recent games with result, accuracy and mistakes.
* ``chess_game_review`` (read) — one game: the owner's mistakes with the engine's lines, the review.
* ``chess_analyse`` (read) — a FEN or a PGN → the engine's evaluation and lines. Moves and
  evaluations always come from Stockfish, never from the model.
* ``chess_weaknesses`` (read) — tags and phases of the owner's recent mistakes.
* ``chess_import_games`` (write) — import new games now (calls lichess / chess.com).

All need CHESS_URL (the `chess` service); their output is fenced as untrusted data (player names
and PGN text come from other sites).
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.chess import analysis, service, sync
from app.chess.client import ChessClient, ChessInvalid, ChessUnavailable
from app.core.config import Settings
from app.core.errors import NotFound
from app.memory.context import RECORDS_HEADER, fence_record
from app.tools.base import (
    BaseTool,
    OperationInfo,
    ScopeError,
    ToolCategory,
    ToolContext,
    ToolFailed,
    ToolOutput,
    object_schema,
    string_prop,
)

GROUP = "chess"


class _ChessTool(BaseTool):
    group = GROUP
    category = ToolCategory.READ

    async def available(self, db: AsyncSession, user_id: uuid.UUID, settings: Settings) -> bool:
        return settings.chess_url is not None


def _game_line(g: Any) -> str:
    acc = f"{g.accuracy:.0f}%" if g.accuracy is not None else "—"
    return (
        f"{g.played_at:%Y-%m-%d} {g.site} {g.speed} {g.white} ({g.white_rating or '?'}) - "
        f"{g.black} ({g.black_rating or '?'}) {g.result}; owner: {g.my_color}, {g.my_result}; "
        f"opening: {g.eco} {g.opening}; analysis: {g.analysis_status}, accuracy {acc}, "
        f"blunders {g.blunders}, mistakes {g.mistakes}, inaccuracies {g.inaccuracies}"
    )


class ChessGames(_ChessTool):
    name = "chess_games"
    title = "Chess games"
    description = (
        "The owner's recent chess games imported from lichess and chess.com, newest first: "
        "result, opening, accuracy and the number of blunders / mistakes / inaccuracies. Use "
        "chess_game_review with a game id for the details."
    )
    input_schema = object_schema(
        {
            "speed": string_prop("Only this speed: bullet, blitz, rapid, classical…", maxLength=24),
            "result": {"type": "string", "enum": ["win", "loss", "draw"]},
            "limit": {"type": "integer", "minimum": 1, "maximum": 50},
        },
        [],
    )

    def describe(self, args: dict[str, Any]) -> OperationInfo:
        return OperationInfo(summary="List chess games", resources=["chess games"])

    async def run(self, ctx: ToolContext, args: dict[str, Any]) -> ToolOutput:
        async with ctx.sessionmaker() as db:
            games = await service.list_games(
                db,
                ctx.user_id,
                speed=args.get("speed") or None,
                result=args.get("result"),
                limit=args.get("limit", 20),
            )
        if not games:
            return ToolOutput("No chess games yet (usernames are set on the Chess page).")
        body = "\n".join(f"- id {g.id}: {_game_line(g)}" for g in games)
        return ToolOutput(f"{RECORDS_HEADER}\n\n{fence_record('chess_games', {}, body)}")


class ChessGameReview(_ChessTool):
    name = "chess_game_review"
    title = "Chess game review"
    description = (
        "One of the owner's chess games: the moves (PGN), the owner's mistakes with the "
        "engine's best lines and chances, and the written review."
    )
    input_schema = object_schema(
        {"game_id": string_prop("The game's id", maxLength=64)}, ["game_id"]
    )

    async def check_scope(self, ctx: ToolContext, args: dict[str, Any]) -> None:
        try:
            uuid.UUID(args["game_id"])
        except ValueError:
            raise ScopeError("game_id must be a game id from chess_games") from None

    def describe(self, args: dict[str, Any]) -> OperationInfo:
        return OperationInfo(summary="Read a chess game review", resources=["chess games"])

    async def run(self, ctx: ToolContext, args: dict[str, Any]) -> ToolOutput:
        async with ctx.sessionmaker() as db:
            try:
                game = await service.get_game(db, ctx.user_id, uuid.UUID(args["game_id"]))
            except NotFound:
                raise ToolFailed("There is no such game.") from None
            mistakes = await service.game_mistakes(db, game.id)
        rows = [_game_line(game), "", "Owner's mistakes (engine):"]
        for m in mistakes:
            lines = "; ".join(
                f"{' '.join(line['pv_san'][:8])} ({line['win']:.0f}%)" for line in m.lines[:3]
            )
            rows.append(
                f"- {analysis.move_number(m.ply)} {m.played_san}: {m.severity}, {m.phase}, "
                f"chances {m.win_before:.0f}% → {m.win_after:.0f}%, best {m.best_san}"
                + (f", tags {', '.join(m.tags)}" if m.tags else "")
                + (f"; lines: {lines}" if lines else "")
            )
        if not mistakes:
            rows.append("- none found" if game.analysis_status == "done" else "- not analysed yet")
        rows += ["", f"Review: {game.review or '—'}", "", "PGN:", game.pgn[:6000]]
        body = "\n".join(rows)
        return ToolOutput(
            f"{RECORDS_HEADER}\n\n{fence_record('chess_game', {'id': game.id}, body)}"
        )


class ChessAnalyse(_ChessTool):
    name = "chess_analyse"
    title = "Analyse a chess position"
    description = (
        "Ask the Stockfish engine. Give a FEN to get the best moves with their lines and "
        "chances, or a PGN to get every side's mistakes with the engine's better move. Never "
        "state a chess move or evaluation of your own: use what this tool returns."
    )
    input_schema = object_schema(
        {
            "fen": string_prop("A position in FEN", maxLength=100),
            "pgn": string_prop("A whole game in PGN", maxLength=50_000),
        },
        [],
    )
    timeout_seconds = 600

    async def check_scope(self, ctx: ToolContext, args: dict[str, Any]) -> None:
        if bool(args.get("fen", "").strip()) == bool(args.get("pgn", "").strip()):
            raise ScopeError("give either fen or pgn")

    def describe(self, args: dict[str, Any]) -> OperationInfo:
        return OperationInfo(summary="Analyse with the chess engine", consequences="Read-only.")

    async def run(self, ctx: ToolContext, args: dict[str, Any]) -> ToolOutput:
        engine = ChessClient(ctx.settings)
        try:
            if args.get("fen", "").strip():
                text = await self._position(engine, args["fen"].strip(), ctx.settings)
            else:
                text = await self._game(engine, args["pgn"], ctx.settings)
        except ChessInvalid as exc:
            raise ToolFailed(exc.message) from None
        except ChessUnavailable as exc:
            raise ToolFailed(exc.message) from None
        return ToolOutput(f"{RECORDS_HEADER}\n\n{fence_record('chess_engine', {}, text)}")

    @staticmethod
    async def _position(engine: ChessClient, fen: str, settings: Settings) -> str:
        [pos] = await engine.evaluate([fen], multipv=3, movetime_ms=settings.chess_eval_movetime_ms)
        if pos.get("over"):
            return f"The game is over in this position: {pos['over']}."
        rows = [f"Position: {pos['fen']} (depth {pos.get('depth')})"]
        for line in pos.get("lines") or []:
            score = f"mate {line['mate']}" if line.get("mate") is not None else f"{line['cp']} cp"
            white = analysis.win_percent(line.get("cp"), line.get("mate"))
            rows.append(
                f"{line['rank']}. {' '.join(line['pv_san'])} — {score} (White's view), "
                f"White's chances {white:.0f}%"
            )
        return "\n".join(rows)

    @staticmethod
    async def _game(engine: ChessClient, pgn: str, settings: Settings) -> str:
        result = await service.analyse_pgn(engine, pgn, "white", settings, deep=False)
        rows: list[str] = []
        for color in ("white", "black"):
            found = analysis.find_mistakes(result.plies, result.wins, color)
            accuracy = analysis.game_accuracy(result.wins, color)
            rows.append(f"{color}: accuracy {f'{accuracy:.0f}%' if accuracy is not None else '—'}")
            for f in found:
                best = result.evals[f.ply - 1]["best_san"]
                rows.append(
                    f"- {analysis.move_number(f.ply)} {f.played_san}: {f.severity}, chances "
                    f"{f.win_before:.0f}% → {f.win_after:.0f}%, engine preferred {best}"
                )
        return "\n".join(rows)


def _counts(d: dict[str, int]) -> str:
    return ", ".join(f"{k} {v}" for k, v in sorted(d.items(), key=lambda x: -x[1])) or "none"


class ChessWeaknesses(_ChessTool):
    name = "chess_weaknesses"
    title = "Chess weaknesses"
    description = (
        "What goes wrong in the owner's recent analysed chess games: how many blunders / "
        "mistakes / inaccuracies, in which phase, and with which motif (hung piece, missed "
        "mate, missed win of material, allowed tactic, time trouble)."
    )
    input_schema = object_schema({"games": {"type": "integer", "minimum": 5, "maximum": 500}}, [])

    def describe(self, args: dict[str, Any]) -> OperationInfo:
        return OperationInfo(summary="Summarise chess weaknesses", resources=["chess games"])

    async def run(self, ctx: ToolContext, args: dict[str, Any]) -> ToolOutput:
        async with ctx.sessionmaker() as db:
            data = await service.weaknesses(db, ctx.user_id, games=args.get("games", 50))
        if not data["games"]:
            return ToolOutput("No analysed chess games yet.")
        return ToolOutput(
            f"Last {data['games']} analysed games. Mistakes by severity: "
            f"{_counts(data['severities'])}. Mistakes and blunders by phase: "
            f"{_counts(data['phases'])}. Motifs: {_counts(data['tags'])}."
        )


class ChessImportGames(_ChessTool):
    name = "chess_import_games"
    title = "Import chess games"
    description = (
        "Import the owner's new games from lichess and chess.com now (they are also imported "
        "every few minutes on their own). New games are analysed in the background."
    )
    category = ToolCategory.WRITE
    input_schema = object_schema({}, [])
    timeout_seconds = 300

    def describe(self, args: dict[str, Any]) -> OperationInfo:
        return OperationInfo(
            summary="Import chess games from lichess and chess.com",
            resources=["lichess.org", "api.chess.com", "chess games"],
            consequences="Reads the owner's public games from those sites and stores new ones.",
        )

    async def run(self, ctx: ToolContext, args: dict[str, Any]) -> ToolOutput:
        added = await sync.sync_due(ctx.sessionmaker, ctx.settings, user_id=ctx.user_id)
        async with ctx.sessionmaker() as db:
            accounts = await sync.list_accounts(db, ctx.user_id)
        if not accounts:
            return ToolOutput(
                "No chess accounts yet: the owner enters usernames on the Chess page."
            )
        errors = [f"{a.site}: {a.last_error}" for a in accounts if a.last_error]
        return ToolOutput(
            f"Imported {added} new game(s)."
            + (f" Problems: {'; '.join(errors)}." if errors else "")
        )


CHESS_TOOLS: tuple[BaseTool, ...] = (
    ChessGames(),
    ChessGameReview(),
    ChessAnalyse(),
    ChessWeaknesses(),
    ChessImportGames(),
)
