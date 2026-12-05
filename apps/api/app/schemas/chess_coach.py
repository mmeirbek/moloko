from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

MoveClass = Literal["best", "good", "inaccuracy", "mistake", "blunder"]
ArrowKind = Literal["good", "bad", "threat", "idea"]
CommentKind = Literal["model", "model_cut", "template"]
UCI = r"^[a-h][1-8][a-h][1-8][qrbn]?$"


class CoachArrow(BaseModel):
    from_square: str
    to_square: str
    kind: ArrowKind

    @classmethod
    def build(cls, arrow: dict[str, Any]) -> CoachArrow:
        return cls(from_square=arrow["from"], to_square=arrow["to"], kind=arrow["kind"])


class CoachTactic(BaseModel):
    """A board fact (fork, pin, skewer, discovered_attack, check, mate, capture, hangs…)."""

    kind: str
    from_square: str
    targets: list[str]
    names: list[str]

    @classmethod
    def build(cls, tactic: dict[str, Any]) -> CoachTactic:
        return cls(
            kind=tactic["kind"],
            from_square=tactic.get("from", ""),
            targets=list(tactic.get("targets") or []),
            names=list(tactic.get("names") or []),
        )


class CoachMoveOut(BaseModel):
    """One ply of a game with the teacher. The verdict fields are set on the owner's moves."""

    ply: int
    uci: str
    san: str
    by: Literal["me", "coach"]
    fen_after: str
    verdict: MoveClass | None = None
    win_before: float | None = None
    win_after: float | None = None
    best_san: str | None = None
    best_uci: str | None = None
    threat_san: str | None = None
    tactics: list[CoachTactic] = []
    arrows: list[CoachArrow] = []
    comment: str | None = None
    comment_kind: CommentKind | None = None

    @classmethod
    def build(cls, move: dict[str, Any]) -> CoachMoveOut:
        return cls(
            ply=move["ply"],
            uci=move["uci"],
            san=move["san"],
            by=move["by"],
            fen_after=move["fen_after"],
            verdict=move.get("class"),
            win_before=move.get("win_before"),
            win_after=move.get("win_after"),
            best_san=move.get("best_san"),
            best_uci=move.get("best_uci"),
            threat_san=move.get("threat_san") or None,
            tactics=[CoachTactic.build(t) for t in move.get("tactics") or []],
            arrows=[CoachArrow.build(a) for a in move.get("arrows") or []],
            comment=move.get("comment"),
            comment_kind=move.get("comment_kind"),
        )


class CoachGameOut(BaseModel):
    id: uuid.UUID
    level: int
    my_color: Literal["white", "black"]
    start_fen: str
    fen: str
    status: Literal["active", "finished", "resigned"]
    result: str | None
    moves: list[CoachMoveOut]
    my_win: float | None  # the owner's chances now (engine), for the bar next to the board
    hints: int
    takebacks: int
    created_at: datetime
    finished_at: datetime | None


class CoachLevelOut(BaseModel):
    level: int
    elo: int
    kind: Literal["human", "engine"]  # Maia (plays like a human of `elo`) or Stockfish


class CoachPrefsOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    level: int
    remember: bool


class CoachPrefsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    level: int | None = Field(default=None, ge=1, le=8)
    remember: bool | None = None


class CoachOverviewOut(BaseModel):
    available: bool  # the chess service is set up
    model: str | None  # the model that explains; null = template words only
    levels: list[CoachLevelOut]
    prefs: CoachPrefsOut
    game: CoachGameOut | None  # the unfinished game, if any


class CoachStartIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    level: int = Field(ge=1, le=8)
    color: Literal["white", "black"]


class CoachMoveIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    uci: str = Field(pattern=UCI)
    ply: int = Field(ge=1, le=2000, description="The ply this move is (resending gets 409)")


class CoachHintOut(BaseModel):
    uci: str
    san: str
    from_square: str
    to_square: str
    line: str
    win: float
    game: CoachGameOut


class CoachCommentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ply: int = Field(ge=1, le=2000)
    why: bool = False  # explain a good move too (otherwise it keeps its short template)


class CoachAskIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fen: str | None = Field(default=None, max_length=100)
    pgn: str | None = Field(default=None, max_length=20_000)
    question: str = Field(default="", max_length=500)


class MistakeLineOut(BaseModel):
    san: str
    pv_san: list[str]
    win: float | None


class MistakePositionOut(BaseModel):
    id: uuid.UUID
    game_id: uuid.UUID
    fen: str
    ply: int
    played_san: str
    best_san: str
    severity: str
    phase: str
    tags: list[str]
    win_before: float
    win_after: float
    lines: list[MistakeLineOut]
    opponent: str
    played_at: datetime


class MistakeGroupOut(BaseModel):
    key: str  # a mistake tag (hung_piece…) or phase_<phase>
    count: int
    positions: list[MistakePositionOut]


class OpeningOut(BaseModel):
    name: str
    my_color: Literal["white", "black"]
    games: int
    score: int  # percent of points
    moves: list[str]  # SAN from the start


class LessonProgressOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    lesson_id: str
    step: int
    completed_at: datetime | None
    updated_at: datetime


class LessonProgressIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    step: int = Field(ge=0, le=200)
    completed: bool = False
