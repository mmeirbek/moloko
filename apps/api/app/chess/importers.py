"""Games from lichess.org and chess.com by username, without tokens.

* Lichess: ``GET /api/games/user/{name}`` (NDJSON, newest first, ``since``), with the server's
  own evaluations when the game was analysed there. One request at a time.
* Chess.com PubAPI: the monthly archives; the newest month is re-read with ``If-None-Match``.
  Archive addresses come from chess.com's answer and are only followed on CHESS_CHESSCOM_URL.

Everything they return (names, PGN headers, comments) is untrusted data. A 429 stops the account
until the next run. The User-Agent names no person (privacy rule).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote

import httpx2

USER_AGENT = "moloko-chess/1 (self-hosted)"
USERNAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{1,29}$")
_TAG = re.compile(r'^\[(\w+)\s+"((?:[^"\\]|\\.)*)"\]\s*$', re.M)
CHESSCOM_SPEED = {"daily": "correspondence"}


class RateLimited(Exception):
    """The site asked us to slow down (HTTP 429)."""


class SiteError(Exception):
    """The site did not answer usefully; the message is safe to show."""


@dataclass
class ImportedGame:
    site: str
    site_game_id: str
    url: str
    played_at: datetime
    my_color: str
    white: str
    black: str
    white_rating: int | None
    black_rating: int | None
    result: str
    speed: str
    time_control: str
    eco: str
    opening: str
    pgn: str
    known_evals: list[dict[str, Any]] | None = None  # Lichess: eval after each ply


@dataclass
class Batch:
    games: list[ImportedGame] = field(default_factory=list)
    synced_until: datetime | None = None
    etag: str | None = None


def pgn_tags(pgn: str) -> dict[str, str]:
    return {m.group(1): m.group(2) for m in _TAG.finditer(pgn)}


def my_result(result: str, color: str) -> str:
    if result == "1/2-1/2":
        return "draw"
    if result in ("1-0", "0-1"):
        return "win" if (result == "1-0") == (color == "white") else "loss"
    return "unknown"


def _client(timeout: float, transport: httpx2.AsyncBaseTransport | None) -> httpx2.AsyncClient:
    return httpx2.AsyncClient(
        headers={"User-Agent": USER_AGENT},
        timeout=httpx2.Timeout(timeout, connect=10),
        follow_redirects=False,
        transport=transport,
    )


def _check(resp: httpx2.Response, site: str) -> None:
    if resp.status_code == 429:
        raise RateLimited(site)
    if resp.status_code == 404:
        raise SiteError(f"{site}: no such user")
    if resp.status_code >= 400:
        raise SiteError(f"{site} answered {resp.status_code}")


# --- Lichess -------------------------------------------------------------------------------


def lichess_game(data: dict[str, Any], username: str, base_url: str) -> ImportedGame | None:
    if data.get("variant") != "standard" or not data.get("pgn") or not data.get("moves"):
        return None
    players = data.get("players") or {}
    names = {
        side: str(((players.get(side) or {}).get("user") or {}).get("name") or "?")[:64]
        for side in ("white", "black")
    }
    if names["white"].lower() == username.lower():
        color = "white"
    elif names["black"].lower() == username.lower():
        color = "black"
    else:
        return None
    winner = data.get("winner")
    if winner in ("white", "black"):
        result = "1-0" if winner == "white" else "0-1"
    elif data.get("status") in ("draw", "stalemate", "outoftime", "insufficientMaterialClaim"):
        result = "1/2-1/2"
    else:
        result = pgn_tags(data["pgn"]).get("Result", "*")
    if result == "*":
        return None  # still being played, or aborted
    clock = data.get("clock") or {}
    time_control = (
        f"{clock['initial']}+{clock.get('increment', 0)}" if "initial" in clock else ""
    )
    opening = data.get("opening") or {}
    analysis = data.get("analysis")
    ms = int(data.get("lastMoveAt") or data.get("createdAt") or 0)
    return ImportedGame(
        site="lichess",
        site_game_id=str(data["id"])[:64],
        url=f"{base_url.rstrip('/')}/{data['id']}",
        played_at=datetime.fromtimestamp(ms / 1000, UTC),
        my_color=color,
        white=names["white"],
        black=names["black"],
        white_rating=(players.get("white") or {}).get("rating"),
        black_rating=(players.get("black") or {}).get("rating"),
        result=result,
        speed=str(data.get("speed") or "")[:24],
        time_control=time_control[:32],
        eco=str(opening.get("eco") or "")[:8],
        opening=str(opening.get("name") or "")[:200],
        pgn=data["pgn"],
        known_evals=analysis if isinstance(analysis, list) else None,
    )


async def fetch_lichess(
    username: str,
    *,
    base_url: str,
    since: datetime | None,
    max_games: int,
    transport: httpx2.AsyncBaseTransport | None = None,
) -> Batch:
    params: dict[str, str | int] = {
        "max": max_games,
        "pgnInJson": "true",
        "clocks": "true",
        "evals": "true",
        "opening": "true",
        "accuracy": "true",
    }
    if since is not None:
        params["since"] = int(since.timestamp() * 1000) + 1
    batch = Batch(synced_until=since)
    async with _client(120, transport) as client:
        resp = await client.get(
            f"{base_url.rstrip('/')}/api/games/user/{quote(username)}",
            params=params,
            headers={"Accept": "application/x-ndjson"},
        )
    _check(resp, "lichess")
    for raw in resp.text.splitlines():
        if not raw.strip():
            continue
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue
        game = lichess_game(data, username, base_url)
        if game is None:
            continue
        batch.games.append(game)
        if batch.synced_until is None or game.played_at > batch.synced_until:
            batch.synced_until = game.played_at
    return batch


# --- Chess.com -----------------------------------------------------------------------------


def chesscom_game(data: dict[str, Any], username: str) -> ImportedGame | None:
    if data.get("rules") != "chess" or not data.get("pgn"):
        return None
    white = data.get("white") or {}
    black = data.get("black") or {}
    if str(white.get("username", "")).lower() == username.lower():
        color = "white"
    elif str(black.get("username", "")).lower() == username.lower():
        color = "black"
    else:
        return None
    tags = pgn_tags(data["pgn"])
    result = tags.get("Result", "*")
    if result == "*":
        return None
    eco_url = str(data.get("eco") or tags.get("ECOUrl") or "")
    opening = eco_url.rstrip("/").rsplit("/", 1)[-1].replace("-", " ") if eco_url else ""
    game_url = str(data.get("url") or "")
    return ImportedGame(
        site="chesscom",
        site_game_id=(game_url.rstrip("/").rsplit("/", 1)[-1] or str(data.get("uuid")))[:64],
        url=game_url[:300],
        played_at=datetime.fromtimestamp(int(data.get("end_time") or 0), UTC),
        my_color=color,
        white=str(white.get("username") or "?")[:64],
        black=str(black.get("username") or "?")[:64],
        white_rating=white.get("rating"),
        black_rating=black.get("rating"),
        result=result,
        speed=CHESSCOM_SPEED.get(str(data.get("time_class")), str(data.get("time_class") or ""))[
            :24
        ],
        time_control=str(data.get("time_control") or "")[:32],
        eco=tags.get("ECO", "")[:8],
        opening=opening[:200],
        pgn=data["pgn"],
    )


async def fetch_chesscom(
    username: str,
    *,
    base_url: str,
    first_import: bool,
    etag: str | None,
    max_games: int,
    transport: httpx2.AsyncBaseTransport | None = None,
) -> Batch:
    """The first import walks the archives newest first up to ``max_games``; later imports read
    the current and the previous month (the current one only if its ETag changed)."""
    base = base_url.rstrip("/")
    batch = Batch(etag=etag)
    async with _client(60, transport) as client:
        resp = await client.get(f"{base}/pub/player/{quote(username.lower())}/games/archives")
        _check(resp, "chess.com")
        archives = [
            str(a) for a in (resp.json().get("archives") or []) if str(a).startswith(base + "/")
        ]
        archives.reverse()  # newest first
        if not first_import:
            archives = archives[:2]
        for index, url in enumerate(archives):
            headers = {"If-None-Match": etag} if index == 0 and etag and not first_import else {}
            month = await client.get(url, headers=headers)
            if month.status_code == 304:
                continue
            _check(month, "chess.com")
            if index == 0:
                batch.etag = month.headers.get("ETag")
            for data in reversed(month.json().get("games") or []):
                game = chesscom_game(data, username)
                if game is not None:
                    batch.games.append(game)
            if len(batch.games) >= max_games:
                break
    batch.games = batch.games[:max_games]
    return batch
