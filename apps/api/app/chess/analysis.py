"""From engine evaluations to mistakes, the way Lichess does it (no chess rules here: the
`chess` service already turned the game into FENs and facts).

* Win% = 50 + 50 · (2 / (1 + e^(−0.00368208 · cp)) − 1), from the mover's side.
* A move that drops the mover's Win% by ≥ 30 is a blunder, ≥ 20 a mistake, ≥ 10 an inaccuracy
  (https://lichess.org/page/accuracy). Moves made when the game was already decided (the mover's
  Win% above 90 or below 10 both before and after) are not counted.
* Game accuracy: the mean of a volatility-weighted mean and the harmonic mean of the move
  accuracies, as Lichess computes it.
"""

from __future__ import annotations

import math
import re
import statistics
from dataclasses import dataclass, field
from typing import Any

BLUNDER, MISTAKE, INACCURACY = 30.0, 20.0, 10.0
DECIDED = 90.0
_PIECES = re.compile(r"[nbrqNBRQ]")


def win_percent(cp: float | None, mate: int | None) -> float:
    """White's Win% from a White-side score (centipawns or moves to mate)."""
    if mate is not None:
        return 100.0 if mate > 0 else 0.0
    value = max(-1000.0, min(1000.0, float(cp or 0)))
    return 50 + 50 * (2 / (1 + math.exp(-0.00368208 * value)) - 1)


def position_win(position: dict[str, Any]) -> float:
    """White's Win% in one evaluated position of the chess service."""
    over = position.get("over")
    if over == "checkmate":
        return 0.0 if position["fen"].split()[1] == "w" else 100.0
    if over in ("stalemate", "draw"):
        return 50.0
    lines = position.get("lines") or []
    if not lines:
        return 50.0
    return win_percent(lines[0].get("cp"), lines[0].get("mate"))


def severity(drop: float) -> str | None:
    if drop >= BLUNDER:
        return "blunder"
    if drop >= MISTAKE:
        return "mistake"
    if drop >= INACCURACY:
        return "inaccuracy"
    return None


def counted(before: float, after: float) -> bool:
    return not (
        (before > DECIDED and after > DECIDED) or (before < 100 - DECIDED and after < 100 - DECIDED)
    )


def move_accuracy(before: float, after: float) -> float:
    if after >= before:
        return 100.0
    raw = 103.1668 * math.exp(-0.04354 * (before - after)) - 3.1669
    return max(0.0, min(100.0, raw + 1))  # +1: Lichess's uncertainty bonus


def game_accuracy(wins_white: list[float], color: str) -> float | None:
    """The owner's accuracy over a game. ``wins_white`` = White's Win% before each ply and
    after the last one."""
    if len(wins_white) < 2:
        return None
    window = max(2, min(8, len(wins_white) // 10))
    weights: list[float] = []
    for i in range(1, len(wins_white)):
        chunk = wins_white[max(0, i - window) : i + 1]
        weights.append(max(0.5, min(12.0, statistics.pstdev(chunk))))
    acc: list[tuple[float, float]] = []
    for ply in range(1, len(wins_white)):
        mover = "white" if ply % 2 == 1 else "black"
        if mover != color:
            continue
        before, after = wins_white[ply - 1], wins_white[ply]
        if color == "black":
            before, after = 100 - before, 100 - after
        acc.append((move_accuracy(before, after), weights[ply - 1]))
    if not acc:
        return None
    weighted = sum(a * w for a, w in acc) / sum(w for _, w in acc)
    harmonic = len(acc) / sum(1 / max(a, 1e-3) for a, _ in acc)
    return round((weighted + harmonic) / 2, 1)


def phase(fen: str, ply: int) -> str:
    """Opening in the first ten moves, endgame with at most six pieces besides kings and pawns."""
    board = fen.split()[0]
    if len(_PIECES.findall(board)) <= 6:
        return "endgame"
    return "opening" if ply <= 20 else "middlegame"


def base_seconds(time_control: str) -> int | None:
    """Chess.com/Lichess "300+3" → 300; correspondence and unknown → None."""
    head = time_control.split("+")[0]
    return int(head) if head.isdigit() and "/" not in time_control else None


def move_number(ply: int) -> str:
    """Ply 45 → "23." (White), ply 46 → "23..." (Black)."""
    return f"{(ply + 1) // 2}." + ("" if ply % 2 == 1 else "..")


@dataclass
class Found:
    ply: int
    fen: str
    played_san: str
    win_before: float  # the mover's Win%
    win_after: float
    severity: str
    phase: str
    clock_ms: int | None
    hanging: list[str]
    lines: list[dict[str, Any]] = field(default_factory=list)
    best_san: str = ""
    tags: list[str] = field(default_factory=list)

    @property
    def drop(self) -> float:
        return self.win_before - self.win_after


def mover_win(white_win: float, ply: int) -> float:
    return white_win if ply % 2 == 1 else 100 - white_win


def find_mistakes(
    plies: list[dict[str, Any]], wins_white: list[float], color: str
) -> list[Found]:
    """The owner's inaccuracies, mistakes and blunders from the first engine pass."""
    out: list[Found] = []
    for p in plies:
        ply = int(p["ply"])
        if ("white" if ply % 2 == 1 else "black") != color:
            continue
        before = mover_win(wins_white[ply - 1], ply)
        after = mover_win(wins_white[ply], ply)
        level = severity(before - after)
        if level is None or not counted(before, after):
            continue
        out.append(
            Found(
                ply=ply,
                fen=p["fen_before"],
                played_san=p["san"],
                win_before=round(before, 1),
                win_after=round(after, 1),
                severity=level,
                phase=phase(p["fen_before"], ply),
                clock_ms=p.get("clock_ms"),
                hanging=list(p.get("hanging") or []),
            )
        )
    return out


def line_view(line: dict[str, Any], ply: int) -> dict[str, Any]:
    white = win_percent(line.get("cp"), line.get("mate"))
    return {
        "san": line.get("san", ""),
        "pv_san": list(line.get("pv_san") or [])[:10],
        "cp": line.get("cp"),
        "mate": line.get("mate"),
        "win": round(mover_win(white, ply), 1),
    }


def refine(
    found: Found,
    deep: dict[str, Any],
    reply: dict[str, Any] | None,
    *,
    base_s: int | None,
) -> Found | None:
    """Apply the deep MultiPV pass: best lines, a re-measured drop, tags. None = on a closer
    look the move was fine."""
    lines = [line_view(line, found.ply) for line in deep.get("lines") or []]
    if lines:
        found.win_before = max(found.win_before, lines[0]["win"])
        found.best_san = lines[0]["san"]
        if found.played_san in {line["san"] for line in lines} and (
            lines[0]["win"] - found.win_after < INACCURACY
        ):
            return None
    found.lines = lines
    level = severity(found.drop)
    if level is None:
        return None
    found.severity = level
    tags: list[str] = []
    reply_lines = (reply or {}).get("lines") or []
    reply_best = reply_lines[0] if reply_lines else {}
    reply_uci = str(reply_best.get("uci") or "")
    squares = {h[-2:] for h in found.hanging}
    if reply_uci[2:4] in squares:
        tags.append("hung_piece")
    if lines and lines[0].get("mate") is not None and lines[0]["win"] == 100.0:
        tags.append("missed_mate")
    elif "x" in found.best_san and "x" not in found.played_san:
        tags.append("missed_win_material")
    mate_against = reply_best.get("mate") is not None and (
        mover_win(win_percent(None, reply_best["mate"]), found.ply) == 0.0
    )
    if "hung_piece" not in tags and (
        mate_against
        or "x" in str(reply_best.get("san") or "")
        or "+" in str(reply_best.get("san") or "")
    ):
        tags.append("allowed_tactic")
    if found.clock_ms is not None and base_s and found.clock_ms < max(30_000, base_s * 100):
        tags.append("time_trouble")  # under 10 % of the starting time, or 30 seconds
    found.tags = tags
    return found
