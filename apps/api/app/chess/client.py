"""The backend's side of the `chess` service (apps/chess): chess.js rules and the Stockfish engine.
The backend itself knows no chess rules; positions and games travel as FEN / PGN text."""

from __future__ import annotations

from typing import Any, Protocol

import httpx2

from app.core.config import Settings
from app.core.errors import AppError


class ChessUnavailable(AppError):
    status_code = 503
    code = "chess_unavailable"
    message = "The chess service is not running (COMPOSE_PROFILES=chess and CHESS_URL in .env)."


class ChessInvalid(AppError):
    status_code = 422
    code = "chess_invalid"
    message = "That is not a legal chess position or game."


class Engine(Protocol):
    """What the analysis needs from the service (tests use a fake)."""

    async def parse(self, pgn: str) -> dict[str, Any]: ...

    async def evaluate(
        self,
        fens: list[str],
        *,
        multipv: int = 1,
        nodes: int | None = None,
        movetime_ms: int | None = None,
    ) -> list[dict[str, Any]]: ...


class CoachEngine(Engine, Protocol):
    """What the teacher needs in addition (tests use a fake)."""

    async def facts(self, items: list[dict[str, str]]) -> list[dict[str, Any]]: ...

    async def play(
        self,
        fen: str,
        *,
        nodes: int,
        skill: int | None = None,
        elo: int | None = None,
        maia: int | None = None,
    ) -> dict[str, Any]: ...


class ChessClient:
    def __init__(
        self, settings: Settings, transport: httpx2.AsyncBaseTransport | None = None
    ) -> None:
        self.url = settings.chess_url.rstrip("/") if settings.chess_url else None
        token = settings.chess_service_token
        self._headers = {"Authorization": f"Bearer {token.get_secret_value()}"} if token else {}
        self._timeout = settings.chess_request_timeout_seconds
        self._transport = transport

    @property
    def configured(self) -> bool:
        return self.url is not None

    async def _post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        if self.url is None:
            raise ChessUnavailable()
        try:
            async with httpx2.AsyncClient(
                base_url=self.url,
                headers=self._headers,
                timeout=httpx2.Timeout(self._timeout + 30, connect=5),
                transport=self._transport,
            ) as client:
                resp = await client.post(path, json=body)
        except httpx2.HTTPError:
            raise ChessUnavailable() from None
        if resp.status_code in (400, 422):
            detail = resp.json().get("error") if resp.content else None
            raise ChessInvalid(str(detail)[:300] if detail else None)
        if resp.status_code != 200:
            raise ChessUnavailable(f"The chess service answered {resp.status_code}.")
        data: dict[str, Any] = resp.json()
        return data

    async def parse(self, pgn: str) -> dict[str, Any]:
        return await self._post("/v1/pgn/parse", {"pgn": pgn})

    async def evaluate(
        self,
        fens: list[str],
        *,
        multipv: int = 1,
        nodes: int | None = None,
        movetime_ms: int | None = None,
    ) -> list[dict[str, Any]]:
        body: dict[str, Any] = {"fens": fens, "multipv": multipv}
        if nodes is not None:
            body["nodes"] = nodes
        if movetime_ms is not None:
            body["movetime_ms"] = movetime_ms
        data = await self._post("/v1/eval", body)
        positions: list[dict[str, Any]] = data["positions"]
        return positions

    async def facts(self, items: list[dict[str, str]]) -> list[dict[str, Any]]:
        """Tactical facts: ``{"fen", "uci"}`` → ``{"move": …}``; ``{"fen"}`` → ``{"position": …}``.
        An illegal move or a bad FEN is ``ChessInvalid``."""
        data = await self._post("/v1/facts", {"items": items})
        out: list[dict[str, Any]] = data["items"]
        return out

    async def play(
        self,
        fen: str,
        *,
        nodes: int,
        skill: int | None = None,
        elo: int | None = None,
        maia: int | None = None,
    ) -> dict[str, Any]:
        """The opponent's move: Maia of rating ``maia`` (human-like), else Stockfish at a chosen
        strength. ``{"uci", "san", "fen_after", "over"}``."""
        body: dict[str, Any] = {"fen": fen, "nodes": nodes}
        if maia is not None:
            body["maia"] = maia
        elif elo is not None:
            body["elo"] = elo
        elif skill is not None:
            body["skill"] = skill
        return await self._post("/v1/play", body)
