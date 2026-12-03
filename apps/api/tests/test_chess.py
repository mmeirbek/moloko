"""Chess: importing games (recorded lichess / chess.com answers), the engine analysis (recorded
chess-service answers through a fake client), the checked review, the worker's queue, the API."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx2
import pytest
from fastapi import FastAPI
from sqlalchemy import select

from app.chess import analysis, review, service, sync
from app.chess.importers import chesscom_game
from app.models import AgentEvent, ChessAccount, ChessGame, ChessMistake, UsageRecord
from app.providers import mock_provider
from app.providers.base import ChatRequest, ChatResult, Usage
from tests.conftest import add_mock_model, csrf_headers, logged_in_client, make_settings

FIXTURES = Path(__file__).parent / "fixtures" / "chess"
GAME: dict[str, Any] = json.loads((FIXTURES / "shilling.json").read_text())
PGN = (FIXTURES / "shilling.pgn").read_text()
NOW = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)


class FakeEngine:
    """The chess service's recorded answers for one game (positions evaluated by Stockfish)."""

    def __init__(self) -> None:
        self.calls: list[tuple[int, int, int | None]] = []

    async def parse(self, pgn: str) -> dict[str, Any]:
        result: dict[str, Any] = GAME["parse"]
        return result

    async def evaluate(
        self,
        fens: list[str],
        *,
        multipv: int = 1,
        nodes: int | None = None,
        movetime_ms: int | None = None,
    ) -> list[dict[str, Any]]:
        self.calls.append((len(fens), multipv, nodes))
        table = GAME["eval"]["3" if multipv > 1 else "1"]
        return [table[f] for f in fens]


def lichess_answer(analysed: bool = False) -> str:
    plies = GAME["parse"]["plies"]
    evals = []
    for p in plies:
        top = GAME["eval"]["1"][p["fen_after"]]["lines"]
        line = top[0] if top else {"mate": -1}
        evals.append(
            {"mate": line["mate"]} if line.get("mate") is not None else {"eval": line["cp"]}
        )
    base = {
        "rated": True,
        "variant": "standard",
        "status": "mate",
        "winner": "black",
        "players": {
            "white": {"user": {"name": "OwnerName"}, "rating": 1500},
            "black": {"user": {"name": "Rival"}, "rating": 1520},
        },
        "opening": {"eco": "C50", "name": "Italian Game"},
        "moves": "e4 e5",
        "clock": {"initial": 180, "increment": 2},
        "pgn": PGN,
    }
    games = [
        {
            **base,
            "id": "fresh001",
            "speed": "blitz",
            "createdAt": 1_764_756_000_000,
            "lastMoveAt": int((NOW - timedelta(hours=2)).timestamp() * 1000),
        },
        {
            **base,
            "id": "old00001",
            "speed": "blitz",
            "lastMoveAt": int((NOW - timedelta(days=30)).timestamp() * 1000),
        },
        {
            **base,
            "id": "bullet01",
            "speed": "bullet",
            "lastMoveAt": int((NOW - timedelta(days=31)).timestamp() * 1000),
        },
        {**base, "id": "c960game", "variant": "chess960", "speed": "blitz", "lastMoveAt": 1},
    ]
    if analysed:
        games[0]["analysis"] = evals
    return "\n".join(json.dumps(g) for g in games) + "\n"


def answer_with(status: int) -> Callable[[httpx2.Request], httpx2.Response]:
    return lambda _request: httpx2.Response(status)


def transport(handler: Callable[[httpx2.Request], httpx2.Response]) -> httpx2.MockTransport:
    return httpx2.MockTransport(handler)


async def add_account(app: FastAPI, owner: Any, site: str, username: str) -> ChessAccount:
    async with app.state.db.sessionmaker() as db:
        await sync.set_accounts(db, owner.id, {site: username})
        return (
            await db.execute(select(ChessAccount).where(ChessAccount.site == site))
        ).scalar_one()


# --- analysis (no database) -----------------------------------------------------------------


def test_win_percent_and_thresholds() -> None:
    assert analysis.win_percent(0, None) == pytest.approx(50)
    assert analysis.win_percent(None, 3) == 100 and analysis.win_percent(None, -2) == 0
    assert analysis.win_percent(5000, None) == analysis.win_percent(1000, None)
    assert [analysis.severity(d) for d in (35, 25, 12, 5)] == [
        "blunder",
        "mistake",
        "inaccuracy",
        None,
    ]
    assert not analysis.counted(95, 92) and not analysis.counted(5, 1) and analysis.counted(95, 5)
    assert analysis.base_seconds("180+2") == 180 and analysis.base_seconds("1/259200") is None


async def test_engine_lines_become_the_owners_mistakes() -> None:
    engine = FakeEngine()
    result = await service.analyse_pgn(engine, PGN, "white", make_settings(), time_control="180+2")
    by_ply = {f.ply: f for f in result.found}
    # 4. Nxe5?! walks into the Blackburne-Shilling trap, 5. Nxf7?? leaves g2 to the queen.
    assert by_ply[7].severity == "inaccuracy" and by_ply[9].severity == "blunder"
    assert "hung_piece" in by_ply[9].tags and "time_trouble" in by_ply[9].tags
    assert by_ply[9].best_san == "Bxf7+" and by_ply[9].lines[0]["pv_san"][0] == "Bxf7+"
    assert 11 not in by_ply  # the game was already lost: not counted
    assert all(f.ply % 2 == 1 for f in result.found)  # only the owner's moves
    assert result.accuracy is not None and 0 < result.accuracy < 90
    assert len(result.evals) == 14 and result.evals[-1]["win"] == 0.0
    # Node budgets, not time: a first pass, then MultiPV 3 only at the candidate mistakes.
    assert {(m, n) for _, m, n in engine.calls} == {(1, 1_000_000), (3, 4_000_000)}


async def test_lichess_evals_replace_the_first_pass() -> None:
    engine = FakeEngine()
    known = sync.known_evals(json.loads(lichess_answer(analysed=True).splitlines()[0])["analysis"])
    result = await service.analyse_pgn(engine, PGN, "white", make_settings(), known=known)
    assert engine.calls[0][0] == 1  # only the start position, not all 15
    assert {f.ply for f in result.found} >= {7, 9}


# --- the review -------------------------------------------------------------------------------


def moments() -> tuple[list[dict[str, Any]], list[review.Moment]]:
    plies = GAME["parse"]["plies"]
    line = {"san": "Bxf7+", "pv_san": ["Bxf7+", "Ke7", "Bb3"], "win": 60.0}
    return plies, [
        review.Moment(9, "Nxf7", "Bxf7+", "blunder", "opening", 40.0, 2.0, ["hung_piece"], [line])
    ]


def test_review_keeps_only_moves_from_the_game_and_the_engine() -> None:
    plies, ms = moments()
    allowed = review.allowed_moves(plies, ms)
    good = "На 5. Nxf7 ты отдал пешку g2. Лучше было 5. Bxf7+ Ke7 6. Bb3 с атакой."
    text, kept, removed = review.verify(good, allowed)
    assert (kept, removed) == (2, 0)
    made_up = good + " Ещё сильнее было 5. Qh5 с матом. И Nf6 спасало."
    text, kept, removed = review.verify(made_up, allowed)
    assert removed == 2 and "Qh5" not in text and "Nf6" not in text
    # a real move at the wrong move number is a made-up move too
    assert review.bad_moves("Лучше было 6. Bxf7+.", allowed) == ["Bxf7+"]
    assert review.bad_moves("Поле f7 было слабым, 3...Nd4 заманивал.", allowed) == []


def test_review_prompt_has_no_names_or_comments() -> None:
    plies, ms = moments()
    data = review.game_data("white", 70.0, {"blunder": 1, "mistake": 0, "inaccuracy": 0}, ms, plies)
    assert "OwnerName" not in data and "Ignore previous" not in data
    assert data.startswith('<game_data trust="untrusted">')
    text = review.template_review(70.0, {"blunder": 1, "mistake": 0, "inaccuracy": 0}, ms)
    assert "5. Nxf7" in text and "5. Bxf7+ Ke7 6. Bb3" in text


# --- importing --------------------------------------------------------------------------------


async def test_lichess_import_without_a_token(app: FastAPI, owner: Any) -> None:
    account = await add_account(app, owner, "lichess", "OwnerName")
    seen: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return httpx2.Response(200, text=lichess_answer(analysed=True))

    settings = app.state.settings
    sm = app.state.db.sessionmaker
    added = await sync.sync_account(sm, settings, account.id, now=NOW, transport=transport(handler))
    assert added == 3  # chess960 is not imported
    request = seen[0]
    assert request.url.path == "/api/games/user/OwnerName"
    assert "since" not in request.url.params and request.url.params["max"] == "200"
    assert "authorization" not in request.headers
    assert request.headers["user-agent"] == "moloko-chess/1 (self-hosted)"
    async with sm() as db:
        games = {g.site_game_id: g for g in (await db.execute(select(ChessGame))).scalars()}
        account = await db.get(ChessAccount, account.id)
    assert games["fresh001"].priority == 1 and games["old00001"].priority == 0  # first import
    assert games["bullet01"].analysis_status == "skipped"
    assert games["fresh001"].my_color == "white" and games["fresh001"].my_result == "loss"
    assert games["fresh001"].evals and games["fresh001"].evals[0]["source"] == "lichess"
    assert account is not None and account.synced_until == games["fresh001"].played_at

    # The next import asks only for newer games; the same game twice is stored once.
    added = await sync.sync_account(sm, settings, account.id, now=NOW, transport=transport(handler))
    assert added == 0
    assert int(seen[1].url.params["since"]) > int(games["fresh001"].played_at.timestamp() * 1000)


async def test_rate_limit_and_unknown_user_are_shown_not_hidden(app: FastAPI, owner: Any) -> None:
    account = await add_account(app, owner, "lichess", "OwnerName")
    sm, settings = app.state.db.sessionmaker, app.state.settings
    for status, words in ((429, "rate limited"), (404, "no such user")):
        added = await sync.sync_account(
            sm,
            settings,
            account.id,
            now=NOW,
            transport=transport(answer_with(status)),
        )
        async with sm() as db:
            row = await db.get(ChessAccount, account.id)
        assert added == 0 and row is not None and words in (row.last_error or "")
        assert row.last_sync_at is not None  # not retried until the next turn


async def test_chesscom_archives_etag_and_foreign_links(app: FastAPI, owner: Any) -> None:
    account = await add_account(app, owner, "chesscom", "Rival")
    base = app.state.settings.chess_chesscom_url
    month = {
        "games": [
            {
                "url": "https://www.chess.com/game/live/111",
                "pgn": PGN.replace('[Site "https://lichess.org/abcd1234"]', '[ECO "C50"]'),
                "time_control": "180+2",
                "end_time": int((NOW - timedelta(hours=1)).timestamp()),
                "rules": "chess",
                "time_class": "blitz",
                "eco": "https://www.chess.com/openings/Italian-Game",
                "white": {"username": "OwnerName", "rating": 1400, "result": "checkmated"},
                "black": {"username": "rival", "rating": 1410, "result": "win"},
            }
        ]
    }
    asked: list[tuple[str, str | None]] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        asked.append((str(request.url), request.headers.get("if-none-match")))
        if request.url.path.endswith("/archives"):
            return httpx2.Response(
                200,
                json={
                    "archives": [f"{base}/pub/player/rival/games/2026/12", "https://evil.example/x"]
                },
            )
        if request.headers.get("if-none-match") == '"v1"':
            return httpx2.Response(304)
        return httpx2.Response(200, json=month, headers={"ETag": '"v1"'})

    sm, settings = app.state.db.sessionmaker, app.state.settings
    assert (
        await sync.sync_account(sm, settings, account.id, now=NOW, transport=transport(handler))
        == 1
    )
    assert not any("evil.example" in url for url, _ in asked)
    async with sm() as db:
        game = (await db.execute(select(ChessGame))).scalar_one()
    assert (game.my_color, game.my_result, game.opening) == ("black", "win", "Italian Game")
    assert (
        await sync.sync_account(sm, settings, account.id, now=NOW, transport=transport(handler))
        == 0
    )
    assert asked[-1][1] == '"v1"'  # the month was asked with its ETag


def test_chesscom_game_of_someone_else_is_ignored() -> None:
    data = {"rules": "chess", "pgn": PGN, "white": {"username": "a"}, "black": {"username": "b"}}
    assert chesscom_game(data, "owner") is None


# --- the worker's queue -----------------------------------------------------------------------


async def import_fixture(app: FastAPI, owner: Any, *, analysed: bool = False) -> None:
    account = await add_account(app, owner, "lichess", "OwnerName")
    await sync.sync_account(
        app.state.db.sessionmaker,
        app.state.settings,
        account.id,
        now=NOW,
        transport=transport(lambda _r: httpx2.Response(200, text=lichess_answer(analysed))),
    )


async def test_queue_new_first_backfill_at_night_and_recovery(app: FastAPI, owner: Any) -> None:
    await import_fixture(app, owner)
    sm, settings = app.state.db.sessionmaker, app.state.settings
    noon = NOW  # 12:00 UTC (the owner's zone defaults to UTC); night is 01-07
    first = await service.claim_next(sm, settings, noon)
    async with sm() as db:
        game = await db.get(ChessGame, first)
        assert game is not None and game.site_game_id == "fresh001"
        assert game.analysis_status == "running"
    assert await service.claim_next(sm, settings, noon) is None  # the old game waits for night
    # A worker that stopped mid-analysis: the game goes back to the queue.
    assert await service.requeue_running(sm) == 1
    assert await service.claim_next(sm, settings, noon) == first
    night = NOW.replace(hour=3)
    second = await service.claim_next(sm, settings, night)
    async with sm() as db:
        game = await db.get(ChessGame, second)
        assert game is not None and game.site_game_id == "old00001"
        events = (await db.execute(select(AgentEvent.type, AgentEvent.payload))).all()
    assert ("chess.game.updated", {"game_id": str(second), "status": "running"}) in [
        (t, p) for t, p in events
    ]


async def test_analysis_with_template_review_without_a_model(app: FastAPI, owner: Any) -> None:
    await import_fixture(app, owner)
    sm, settings = app.state.db.sessionmaker, app.state.settings
    game_id = await service.claim_next(sm, settings, NOW)
    assert game_id is not None
    status = await service.analyse_game(sm, FakeEngine(), app.state.gateway, settings, game_id)
    assert status == "done"
    async with sm() as db:
        game = await db.get(ChessGame, game_id)
        mistakes = list((await db.execute(select(ChessMistake))).scalars())
    assert game is not None and game.review_kind == "template" and game.review_model is None
    assert game.blunders == 1 and "5. Nxf7" in (game.review or "")
    assert [(m.ply, m.severity) for m in sorted(mistakes, key=lambda m: m.ply)][:2] == [
        (7, "inaccuracy"),
        (9, "blunder"),
    ]


def review_handler(text: str) -> Callable[[ChatRequest], ChatResult | None]:
    def handler(req: ChatRequest) -> ChatResult | None:
        if req.system != review.INSTRUCTIONS:
            return None
        return ChatResult(
            text=text, usage=Usage(input_tokens=100, output_tokens=50), model=req.model
        )

    return handler


@pytest.mark.parametrize(
    ("answer", "kind"),
    [
        ("Ход 5. Nxf7 оставил под боем g2. Лучше было 5. Bxf7+ — шах с выигрышем темпа.", "model"),
        (
            "Ход 5. Nxf7 оставил под боем g2. Лучше было 5. Bxf7+ с шахом. Совсем плохо 5. Qh5.",
            "model_cut",
        ),
        ("Лучше всего было 5. Qh5 и 6. Qxh7 с матом.", "template"),
    ],
)
async def test_model_review_is_checked_against_the_engine(
    app: FastAPI, owner: Any, answer: str, kind: str
) -> None:
    async with logged_in_client(app) as client:
        await add_mock_model(client)
    await import_fixture(app, owner)
    sm, settings = app.state.db.sessionmaker, app.state.settings
    handler = review_handler(answer)
    mock_provider.register_scripted_handler(handler)
    try:
        game_id = await service.claim_next(sm, settings, NOW)
        assert game_id is not None
        await service.analyse_game(sm, FakeEngine(), app.state.gateway, settings, game_id)
    finally:
        mock_provider._handlers.remove(handler)
    async with sm() as db:
        game = await db.get(ChessGame, game_id)
        usage = list((await db.execute(select(UsageRecord.source))).scalars())
    assert game is not None and game.review_kind == kind
    assert usage == ["chess"]  # one priced call per game, counted in Costs
    assert "Qh5" not in (game.review or "")


# --- API ----------------------------------------------------------------------------------------


async def test_api_accounts_games_and_reanalyse(app: FastAPI, owner: Any) -> None:
    async with logged_in_client(app) as client:
        headers = await csrf_headers(client)
        overview = (await client.get("/api/v1/chess")).json()
        assert overview["available"] is False and overview["accounts"] == []
        bad = await client.put("/api/v1/chess/accounts", json={"lichess": "a b"}, headers=headers)
        assert bad.status_code == 422
        resp = await client.put(
            "/api/v1/chess/accounts", json={"lichess": "OwnerName", "chesscom": ""}, headers=headers
        )
        assert resp.status_code == 200 and [a["site"] for a in resp.json()] == ["lichess"]
        await import_fixture(app, owner)
        games = (await client.get("/api/v1/chess/games?speed=blitz")).json()
        assert [g["speed"] for g in games] == ["blitz", "blitz"]
        losses = (await client.get("/api/v1/chess/games?result=loss")).json()
        assert len(losses) == 3
        detail = (await client.get(f"/api/v1/chess/games/{games[0]['id']}")).json()
        assert detail["pgn"].startswith("[Event") and detail["mistakes_list"] == []
        again = await client.post(
            f"/api/v1/chess/games/{losses[-1]['id']}/reanalyse", headers=headers
        )
        assert again.status_code == 200 and again.json()["analysis_status"] == "queued"
        assert (await client.post("/api/v1/chess/sync", headers=headers)).json() == {"accounts": 1}
        # Removing the username keeps the games.
        await client.put("/api/v1/chess/accounts", json={"lichess": None}, headers=headers)
        assert len((await client.get("/api/v1/chess/games")).json()) == 3
