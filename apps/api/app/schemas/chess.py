from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

ChessSite = Literal["lichess", "chesscom"]
AnalysisStatus = Literal["queued", "running", "done", "failed", "skipped"]


class ChessAccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    site: ChessSite
    username: str
    enabled: bool
    last_sync_at: datetime | None
    last_error: str | None


class ChessAccountsIn(BaseModel):
    """A username per site; empty or null removes that account (its games stay)."""

    model_config = ConfigDict(extra="forbid")

    lichess: str | None = Field(default=None, max_length=30)
    chesscom: str | None = Field(default=None, max_length=30)


class ChessOverviewOut(BaseModel):
    available: bool  # the chess service is set up (CHESS_URL)
    accounts: list[ChessAccountOut]
    statuses: dict[str, int]  # games per analysis status


class ChessSyncOut(BaseModel):
    accounts: int  # accounts that will be imported at the next worker tick


class ChessGameOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    site: ChessSite
    url: str
    played_at: datetime
    my_color: Literal["white", "black"]
    white: str
    black: str
    white_rating: int | None
    black_rating: int | None
    result: str
    my_result: Literal["win", "loss", "draw", "unknown"]
    speed: str
    time_control: str
    eco: str
    opening: str
    analysis_status: AnalysisStatus
    accuracy: float | None
    blunders: int
    mistakes: int
    inaccuracies: int


class ChessLineOut(BaseModel):
    san: str
    pv_san: list[str]
    cp: int | None = None
    mate: int | None = None
    win: float  # the mover's Win%


class ChessMistakeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    ply: int
    fen: str
    played_san: str
    best_san: str
    lines: list[ChessLineOut]
    win_before: float
    win_after: float
    win_drop: float
    severity: Literal["blunder", "mistake", "inaccuracy"]
    phase: Literal["opening", "middlegame", "endgame"]
    tags: list[str]
    clock_ms: int | None


class ChessPlyEval(BaseModel):
    ply: int
    san: str = ""
    cp: int | None = None
    mate: int | None = None
    win: float  # White's Win% after the move
    best_san: str = ""


class ChessGameDetail(ChessGameOut):
    pgn: str
    evals: list[ChessPlyEval]
    mistakes_list: list[ChessMistakeOut]
    review: str | None
    review_kind: Literal["model", "model_cut", "template"] | None
    review_model: str | None
    analysis_error: str | None
    analysed_at: datetime | None

    @classmethod
    def build(cls, game: Any, mistakes: list[Any]) -> ChessGameDetail:
        base = ChessGameOut.model_validate(game).model_dump()
        return cls(
            **base,
            pgn=game.pgn,
            evals=[ChessPlyEval.model_validate(e) for e in game.evals or []],
            mistakes_list=[ChessMistakeOut.model_validate(m) for m in mistakes],
            review=game.review,
            review_kind=game.review_kind,
            review_model=game.review_model,
            analysis_error=game.analysis_error,
            analysed_at=game.analysed_at,
        )
