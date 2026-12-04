"""The chess teacher (#127, docs/superpowers/specs/2026-12-04-chess-teacher-design.md): games
with the teacher, lesson progress and the owner's teacher settings. Positions are FEN strings;
the rules live in the `chess` service."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPrimaryKey


class ChessCoachSession(UUIDPrimaryKey, Timestamps, Base):
    """A game against the teacher. ``moves`` is the whole game: per ply {"ply", "uci", "san",
    "by" (me | coach), "fen_after"}, and for the owner's moves also the engine's verdict
    ({"class", "win_before", "win_after", "best_uci", "best_san", "lines_before", "threat",
    "tactics", "comment", "comment_kind"}). ``position_eval`` = the engine's 3 lines in the
    current position (the hint is instant, the next move is judged against it)."""

    __tablename__ = "chess_coach_sessions"
    __table_args__ = (Index("ix_chess_coach_sessions_user_status", "user_id", "status"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(12), default="play", server_default="play")
    level: Mapped[int] = mapped_column(Integer)
    my_color: Mapped[str] = mapped_column(String(5))  # white | black
    start_fen: Mapped[str] = mapped_column(String(100))
    fen: Mapped[str] = mapped_column(String(100))  # the current position
    moves: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    position_eval: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)
    # active → finished (the game ended on the board) | resigned (the owner stopped)
    status: Mapped[str] = mapped_column(String(12), default="active", server_default="active")
    result: Mapped[str | None] = mapped_column(String(8), default=None)  # 1-0 | 0-1 | 1/2-1/2
    hints: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    takebacks: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    finished_at: Mapped[datetime | None] = mapped_column(default=None)


class ChessLessonProgress(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "chess_lesson_progress"
    __table_args__ = (
        UniqueConstraint("user_id", "lesson_id", name="uq_chess_lesson_progress_user_lesson"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # A built-in lesson ("tactics-fork") or one built from the owner's games ("mine-hung_piece").
    lesson_id: Mapped[str] = mapped_column(String(64))
    step: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    completed_at: Mapped[datetime | None] = mapped_column(default=None)


class ChessCoachPrefs(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "chess_coach_prefs"
    __table_args__ = (UniqueConstraint("user_id", name="uq_chess_coach_prefs_user_id"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    level: Mapped[int] = mapped_column(Integer, default=3, server_default="3")
    # Keep the "Шахматы: мои слабые места" note of the project «шахматы» up to date.
    remember: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
