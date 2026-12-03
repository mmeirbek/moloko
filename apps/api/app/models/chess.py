"""Chess (2026-12-03, docs/superpowers/specs/2026-12-03-chess-design.md): the owner's accounts on
lichess / chess.com, their imported games with the engine's analysis, and the owner's mistakes.
PGN and FEN are stored as text; the rules live in the `chess` service (chess.js)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPrimaryKey


class ChessAccount(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "chess_accounts"
    __table_args__ = (UniqueConstraint("user_id", "site", name="uq_chess_accounts_user_site"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    site: Mapped[str] = mapped_column(String(16))  # lichess | chesscom
    username: Mapped[str] = mapped_column(String(64))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    # Lichess: the newest game imported (next import asks for games after it).
    synced_until: Mapped[datetime | None] = mapped_column(default=None)
    # Chess.com: the ETag of the last monthly archive read (If-None-Match).
    etag: Mapped[str | None] = mapped_column(String(200), default=None)
    last_sync_at: Mapped[datetime | None] = mapped_column(default=None)
    last_error: Mapped[str | None] = mapped_column(Text, default=None)


class ChessGame(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "chess_games"
    __table_args__ = (
        UniqueConstraint("user_id", "site", "site_game_id", name="uq_chess_games_site_game"),
        Index("ix_chess_games_user_played", "user_id", "played_at"),
        Index("ix_chess_games_status", "analysis_status", "priority"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    site: Mapped[str] = mapped_column(String(16))
    site_game_id: Mapped[str] = mapped_column(String(64))
    url: Mapped[str] = mapped_column(String(300), default="", server_default="")
    played_at: Mapped[datetime]
    my_color: Mapped[str] = mapped_column(String(5))  # white | black
    white: Mapped[str] = mapped_column(String(64))
    black: Mapped[str] = mapped_column(String(64))
    white_rating: Mapped[int | None] = mapped_column(Integer, default=None)
    black_rating: Mapped[int | None] = mapped_column(Integer, default=None)
    result: Mapped[str] = mapped_column(String(8))  # 1-0 | 0-1 | 1/2-1/2 | *
    my_result: Mapped[str] = mapped_column(String(8))  # win | loss | draw | unknown
    speed: Mapped[str] = mapped_column(String(24), default="", server_default="")
    time_control: Mapped[str] = mapped_column(String(32), default="", server_default="")
    eco: Mapped[str] = mapped_column(String(8), default="", server_default="")
    opening: Mapped[str] = mapped_column(String(200), default="", server_default="")
    pgn: Mapped[str] = mapped_column(Text)
    # queued → running → done | failed; skipped = not analysed (speed, no moves)
    analysis_status: Mapped[str] = mapped_column(
        String(16), default="queued", server_default="queued"
    )
    # 1 = analyse now (new games, the owner asked); 0 = older games, analysed at night
    priority: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    # Per ply: {"ply", "san", "cp" | "mate" (White's view, after the move), "win" (White's
    # Win%), "best_san"} — the eval graph and the move list.
    evals: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB, default=None)
    accuracy: Mapped[float | None] = mapped_column(Float, default=None)
    blunders: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    mistakes: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    inaccuracies: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    review: Mapped[str | None] = mapped_column(Text, default=None)
    # model = written by a model and every move checked; model_cut = sentences naming moves
    # outside the engine's lines were removed; template = no model
    review_kind: Mapped[str | None] = mapped_column(String(16), default=None)
    review_model: Mapped[str | None] = mapped_column(String(200), default=None)
    analysis_error: Mapped[str | None] = mapped_column(Text, default=None)
    analysed_at: Mapped[datetime | None] = mapped_column(default=None)


class ChessMistake(UUIDPrimaryKey, Base):
    __tablename__ = "chess_mistakes"
    __table_args__ = (Index("ix_chess_mistakes_user_severity", "user_id", "severity"),)

    game_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("chess_games.id", ondelete="CASCADE"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    ply: Mapped[int] = mapped_column(Integer)
    fen: Mapped[str] = mapped_column(String(100))  # the position before the move
    played_san: Mapped[str] = mapped_column(String(16))
    best_san: Mapped[str] = mapped_column(String(16))
    # The engine's best lines here: [{"san": "Nf3", "pv_san": [...], "cp" | "mate", "win"}]
    lines: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    win_before: Mapped[float] = mapped_column(Float)  # the mover's Win%
    win_after: Mapped[float] = mapped_column(Float)
    win_drop: Mapped[float] = mapped_column(Float)
    severity: Mapped[str] = mapped_column(String(12))  # blunder | mistake | inaccuracy
    phase: Mapped[str] = mapped_column(String(12))  # opening | middlegame | endgame
    tags: Mapped[list[str]] = mapped_column(default=list)
    clock_ms: Mapped[int | None] = mapped_column(Integer, default=None)
