"""The chess teacher (#127): the engine's verdict on the owner's moves, the teacher's reply,
hints and takebacks, the streamed words checked against the engine's lines, money, memory."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select

from app.api.v1.chess_coach import get_engine
from app.chess import coach
from app.models import Memory, UsageRecord
from app.providers import mock_provider
from app.providers.base import ChatRequest, ChatResult, Usage
from app.services.users import UserService
from tests.conftest import (
    OWNER_PASSWORD,
    OWNER_USERNAME,
    add_mock_model,
    csrf_headers,
    logged_in_client,
)

START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
AFTER_F3 = "rnbqkbnr/pppppppp/8/8/8/5P2/PPPPP1PP/RNBQKBNR b KQkq - 0 1"
AFTER_E5 = "rnbqkbnr/pppp1ppp/8/4p3/8/5P2/PPPPP1PP/RNBQKBNR w KQkq - 0 2"
AFTER_E4 = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"
AFTER_E4_E5 = "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2"


def line(
    cp: int | None, uci: str, san: str, pv: list[str], mate: int | None = None
) -> dict[str, Any]:
    return {"cp": cp, "mate": mate, "uci": uci, "san": san, "pv_uci": [uci], "pv_san": pv}


EVALS: dict[str, dict[str, Any]] = {
    START: {
        "lines": [
            line(30, "e2e4", "e4", ["e4", "e5", "Nf3"]),
            line(25, "d2d4", "d4", ["d4", "d5"]),
            line(20, "g1f3", "Nf3", ["Nf3", "d5"]),
        ]
    },
    AFTER_F3: {"lines": [line(-600, "d8h4", "Qh4+", ["Qh4+", "g3"])]},
    AFTER_E4: {"lines": [line(30, "e7e5", "e5", ["e5", "Nf3"])]},
    AFTER_E4_E5: {"lines": [line(30, "g1f3", "Nf3", ["Nf3", "Nc6"])]},
    AFTER_E5: {
        "lines": [
            line(-80, "e2e4", "e4", ["e4", "Nc6"]),
            line(-90, "g1h3", "Nh3", ["Nh3", "d5"]),
        ]
    },
}
MOVES: dict[tuple[str, str], dict[str, Any]] = {
    (START, "f2f3"): {"uci": "f2f3", "san": "f3", "fen_after": AFTER_F3, "tactics": []},
    (START, "e2e4"): {
        "uci": "e2e4",
        "san": "e4",
        "fen_after": AFTER_E4,
        "tactics": [{"kind": "fork", "from": "e4", "targets": ["d5", "f5"], "names": ["d5", "f5"]}],
    },
    (AFTER_E5, "e2e4"): {"uci": "e2e4", "san": "e4", "fen_after": "x", "tactics": []},
    (AFTER_E5, "g1h3"): {"uci": "g1h3", "san": "Nh3", "fen_after": "y", "tactics": []},
}


class FakeCoachEngine:
    """Recorded-style answers of the chess service for a few positions."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    async def parse(self, pgn: str) -> dict[str, Any]:
        self.calls.append("parse")
        return {"final_fen": AFTER_E5, "plies": [{"san": "f3"}, {"san": "e5"}]}

    async def evaluate(
        self,
        fens: list[str],
        *,
        multipv: int = 1,
        nodes: int | None = None,
        movetime_ms: int | None = None,
    ) -> list[dict[str, Any]]:
        self.calls.append(f"eval:{multipv}:{nodes}")
        return [
            {"fen": f, "over": None, "depth": 12, "lines": EVALS[f]["lines"][:multipv]}
            for f in fens
        ]

    async def facts(self, items: list[dict[str, str]]) -> list[dict[str, Any]]:
        self.calls.append("facts")
        out: list[dict[str, Any]] = []
        for item in items:
            if "uci" not in item:
                out.append(
                    {
                        "position": {
                            "fen": item["fen"],
                            "turn": "w",
                            "over": None,
                            "in_check": False,
                            "material": 0,
                            "hanging": {"w": [], "b": []},
                        }
                    }
                )
                continue
            move = MOVES.get((item["fen"], item["uci"]))
            if move is None:
                from app.chess.client import ChessInvalid

                raise ChessInvalid("illegal move")
            out.append({"move": {"over": None, "material": 0, **move}})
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
        self.calls.append(f"play:{nodes}:{skill}:{elo}:{maia}")
        if fen == AFTER_F3:
            return {"uci": "e7e5", "san": "e5", "fen_after": AFTER_E5, "over": None}
        if fen == START:
            return {"uci": "e2e4", "san": "e4", "fen_after": AFTER_E4, "over": None}
        if fen == AFTER_E4:
            return {"uci": "e7e5", "san": "e5", "fen_after": AFTER_E4_E5, "over": None}
        raise AssertionError(fen)


@pytest.fixture
async def chess_app(app_factory: Any) -> tuple[FastAPI, FakeCoachEngine]:
    app = await app_factory(chess_url="http://chess:8097", chess_service_token="t")
    async with app.state.db.sessionmaker() as session:
        await UserService(session).create_owner(OWNER_USERNAME, OWNER_PASSWORD, "Owner")
    engine = FakeCoachEngine()
    app.dependency_overrides[get_engine] = lambda: engine
    return app, engine


def events(text: str) -> list[tuple[str, dict[str, Any]]]:
    out = []
    for frame in text.split("\n\n"):
        name = data = None
        for row in frame.split("\n"):
            if row.startswith("event: "):
                name = row[7:]
            elif row.startswith("data: "):
                data = json.loads(row[6:])
        if name and data is not None:
            out.append((name, data))
    return out


def coach_handler(text: str) -> Callable[[ChatRequest], ChatResult | None]:
    def handler(req: ChatRequest) -> ChatResult | None:
        if req.system not in (coach.MOVE_INSTRUCTIONS, coach.ASK_INSTRUCTIONS):
            return None
        return ChatResult(
            text=text, usage=Usage(input_tokens=300, output_tokens=60), model=req.model
        )

    return handler


# --- pure logic ----------------------------------------------------------------------------


def test_verdicts_follow_the_engine() -> None:
    before = {"fen": START, "lines": EVALS[START]["lines"]}
    best = coach.judge(before, {"lines": EVALS[AFTER_E4]["lines"]}, "e2e4", 1)
    assert best.klass == "best" and best.drop == 0
    blunder = coach.judge(before, {"lines": EVALS[AFTER_F3]["lines"]}, "f2f3", 1)
    assert blunder.klass == "blunder" and blunder.best_san == "e4"
    # A move among the engine's own lines is judged by that line, not by a noisy second search.
    near = coach.judge(before, {"lines": [line(-200, "x", "x", [])]}, "d2d4", 1)
    assert near.klass == "good"
    # A lost position stays lost: no "blunder" for a move that changes nothing.
    lost = {"lines": [line(-1500, "e2e4", "e4", ["e4"])]}
    assert coach.judge(lost, {"lines": [line(-1800, "a", "a", [])]}, "a2a3", 1).klass == "good"


def test_the_gate_lets_through_only_checked_sentences() -> None:
    allowed = coach.allowed_from([(1, ["f3"]), (1, ["e4", "e5", "Nf3"]), (2, ["Qh4+", "g3"])])
    gate = coach.SentenceGate(allowed)
    text = (
        "Ход 1. f3 ослабил короля. После 1...Qh4+ ферзь бьёт по полю e1. "
        "Лучше 1. e4 и затем Nf3. А вот Bc4 тут ни при чём. Удачи!"
    )
    out: list[str] = []
    for i in range(0, len(text), 7):  # tokens arrive in small pieces
        out += gate.feed(text[i : i + 7])
    out += gate.flush()
    assert out == [
        "Ход 1. f3 ослабил короля.",
        "После 1...Qh4+ ферзь бьёт по полю e1.",
        "Лучше 1. e4 и затем Nf3.",
        "Удачи!",
    ]
    assert gate.removed == 1
    # A right move at the wrong ply is not allowed either.
    assert coach.SentenceGate(allowed).feed("Сыграй 1. Nf3 сразу. ") == []


def test_levels_and_plies() -> None:
    assert coach.level_of(0).level == 1 and coach.level_of(99).level == 8
    # Levels 1-6: Maia, a human of that rating; 7-8: Stockfish.
    assert [lv.maia for lv in coach.LEVELS[:6]] == [1100, 1300, 1400, 1500, 1700, 1900]
    assert all(lv.kind == "human" and lv.elo == lv.maia for lv in coach.LEVELS[:6])
    assert coach.level_of(7).kind == "engine" and coach.level_of(7).uci_elo == 2200
    assert coach.level_of(8).kind == "engine" and coach.level_of(8).uci_elo is None
    assert coach.next_ply(START) == 1 and coach.next_ply(AFTER_E5) == 3
    assert coach.line_text(2, ["e5", "Nf3", "Nc6"]) == "1...e5 2. Nf3 Nc6"


# --- a game with the teacher ---------------------------------------------------------------


async def test_a_game_with_the_teacher(chess_app: tuple[FastAPI, FakeCoachEngine]) -> None:
    app, engine = chess_app
    async with logged_in_client(app) as client:
        headers = await csrf_headers(client)
        overview = (await client.get("/api/v1/chess/coach")).json()
        assert overview["available"] is True and overview["model"] is None
        assert overview["game"] is None and len(overview["levels"]) == 8
        assert overview["levels"][0] == {"level": 1, "elo": 1100, "kind": "human"}
        assert overview["levels"][6]["kind"] == "engine"

        game = (
            await client.post(
                "/api/v1/chess/coach/play", json={"level": 4, "color": "white"}, headers=headers
            )
        ).json()
        assert game["fen"] == START and game["moves"] == [] and game["my_win"] is not None
        gid = game["id"]

        played = await client.post(
            f"/api/v1/chess/coach/play/{gid}/move", json={"uci": "f2f3", "ply": 1}, headers=headers
        )
        assert played.status_code == 200, played.text
        game = played.json()
        mine, reply = game["moves"]
        assert mine["verdict"] == "blunder" and mine["best_san"] == "e4"
        assert mine["threat_san"] == "Qh4+"
        kinds = {(a["from_square"], a["to_square"], a["kind"]) for a in mine["arrows"]}
        assert {("f2", "f3", "bad"), ("e2", "e4", "good"), ("d8", "h4", "threat")} <= kinds
        assert mine["comment_kind"] == "template" and mine["comment"].startswith("Зевок")
        assert reply["by"] == "coach" and reply["san"] == "e5" and game["fen"] == AFTER_E5
        # The opponent played at level 4: Maia 1500, one node.
        assert "play:1:None:None:1500" in engine.calls

        # Resending the same move (a double tap, a retry) does not play it twice.
        again = await client.post(
            f"/api/v1/chess/coach/play/{gid}/move", json={"uci": "f2f3", "ply": 1}, headers=headers
        )
        assert again.status_code == 409
        illegal = await client.post(
            f"/api/v1/chess/coach/play/{gid}/move", json={"uci": "a1a8", "ply": 3}, headers=headers
        )
        assert illegal.status_code == 422

        # A reload shows the same game.
        assert (await client.get("/api/v1/chess/coach")).json()["game"]["id"] == gid

        hint = (await client.post(f"/api/v1/chess/coach/play/{gid}/hint", headers=headers)).json()
        assert hint["san"] == "e4" and hint["from_square"] == "e2" and hint["line"] == "2. e4 Nc6"
        assert hint["game"]["hints"] == 1

        back = (
            await client.post(f"/api/v1/chess/coach/play/{gid}/takeback", headers=headers)
        ).json()
        assert back["moves"] == [] and back["fen"] == START and back["takebacks"] == 1
        evals_before = len([c for c in engine.calls if c.startswith("eval")])
        good = (
            await client.post(
                f"/api/v1/chess/coach/play/{gid}/move",
                json={"uci": "e2e4", "ply": 1},
                headers=headers,
            )
        ).json()
        # The position before the move was restored by the takeback: not evaluated again.
        assert len([c for c in engine.calls if c.startswith("eval")]) == evals_before + 2
        assert good["moves"][0]["verdict"] == "best"
        assert good["moves"][0]["tactics"][0]["kind"] == "fork"
        assert good["moves"][1]["san"] == "e5" and good["fen"] == AFTER_E4_E5


async def test_the_teacher_moves_first_as_white(chess_app: tuple[FastAPI, FakeCoachEngine]) -> None:
    app, _ = chess_app
    async with logged_in_client(app) as client:
        headers = await csrf_headers(client)
        game = (
            await client.post(
                "/api/v1/chess/coach/play", json={"level": 1, "color": "black"}, headers=headers
            )
        ).json()
        assert [m["san"] for m in game["moves"]] == ["e4"] and game["fen"] == AFTER_E4
        # A new game resigns the unfinished one.
        await client.post(
            "/api/v1/chess/coach/play", json={"level": 2, "color": "white"}, headers=headers
        )
        overview = (await client.get("/api/v1/chess/coach")).json()
        assert overview["game"]["my_color"] == "white" and overview["prefs"]["level"] == 2


async def _blunder(client: httpx.AsyncClient, headers: dict[str, str]) -> str:
    game = (
        await client.post(
            "/api/v1/chess/coach/play", json={"level": 3, "color": "white"}, headers=headers
        )
    ).json()
    await client.post(
        f"/api/v1/chess/coach/play/{game['id']}/move",
        json={"uci": "f2f3", "ply": 1},
        headers=headers,
    )
    return str(game["id"])


async def test_without_a_model_the_teacher_uses_the_template(
    chess_app: tuple[FastAPI, FakeCoachEngine],
) -> None:
    app, _ = chess_app
    async with logged_in_client(app) as client:
        headers = await csrf_headers(client)
        gid = await _blunder(client, headers)
        resp = await client.post(
            f"/api/v1/chess/coach/play/{gid}/comment", json={"ply": 1}, headers=headers
        )
        assert resp.status_code == 200 and resp.headers["content-type"].startswith(
            "text/event-stream"
        )
        got = events(resp.text)
        assert got[0][0] == "facts" and got[0][1]["class"] == "blunder"
        assert got[-1][0] == "done" and got[-1][1]["kind"] == "template"
        assert "Лучше было e4" in " ".join(d["text"] for n, d in got if n == "delta")


async def test_model_words_are_checked_counted_and_stored(
    chess_app: tuple[FastAPI, FakeCoachEngine],
) -> None:
    app, _ = chess_app
    handler = coach_handler(
        "Ой, 1. f3 открыл короля. Теперь 1...Qh4+ даёт шах по диагонали. "
        "Например, 2. Qh5 ловит ферзя. Лучше было 1. e4 и занять центр."
    )
    mock_provider.register_scripted_handler(handler)
    try:
        async with logged_in_client(app) as client:
            await add_mock_model(client)
            headers = await csrf_headers(client)
            gid = await _blunder(client, headers)
            resp = await client.post(
                f"/api/v1/chess/coach/play/{gid}/comment", json={"ply": 1}, headers=headers
            )
            got = events(resp.text)
            said = " ".join(d["text"] for n, d in got if n == "delta")
            assert "Qh5" not in said and "1...Qh4+" in said and "1. e4" in said
            assert got[-1][1]["kind"] == "model_cut" and got[-1][1]["removed"] == 1
            game = (await client.get("/api/v1/chess/coach")).json()["game"]
            assert game["moves"][0]["comment_kind"] == "model_cut"
            # Asking again replays the stored words: no second model call.
            again = events(
                (
                    await client.post(
                        f"/api/v1/chess/coach/play/{gid}/comment", json={"ply": 1}, headers=headers
                    )
                ).text
            )
            assert again[-1][1]["kind"] == "model_cut"
        async with app.state.db.sessionmaker() as db:
            usage = list((await db.execute(select(UsageRecord.source))).scalars())
        assert usage == ["chess"]
    finally:
        mock_provider._handlers.remove(handler)


async def test_ask_about_a_position(chess_app: tuple[FastAPI, FakeCoachEngine]) -> None:
    app, engine = chess_app
    handler = coach_handler("Здесь главное — центр. Играй 2. e4, а после 2...Nc6 развивай фигуры.")
    mock_provider.register_scripted_handler(handler)
    try:
        async with logged_in_client(app) as client:
            await add_mock_model(client)
            headers = await csrf_headers(client)
            resp = await client.post(
                "/api/v1/chess/coach/ask",
                json={"pgn": "1. f3 e5", "question": "что здесь делать?"},
                headers=headers,
            )
            got = events(resp.text)
            facts = got[0][1]
            assert facts["fen"] == AFTER_E5 and facts["lines"][0]["san"] == "e4"
            assert facts["arrows"][0] == {"from": "e2", "to": "e4", "kind": "good"}
            assert got[-1][1]["kind"] == "model"
            assert f"eval:3:{app.state.settings.chess_coach_ask_nodes}" in engine.calls
            bad = await client.post("/api/v1/chess/coach/ask", json={}, headers=headers)
            assert bad.status_code == 422
    finally:
        mock_provider._handlers.remove(handler)


async def test_weak_spots_are_remembered_in_the_chess_project(
    chess_app: tuple[FastAPI, FakeCoachEngine],
) -> None:
    app, _ = chess_app
    async with logged_in_client(app) as client:
        headers = await csrf_headers(client)
        gid = await _blunder(client, headers)
        resigned = await client.post(f"/api/v1/chess/coach/play/{gid}/resign", headers=headers)
        assert resigned.json()["status"] == "resigned" and resigned.json()["result"] == "0-1"
        async with app.state.db.sessionmaker() as db:
            note = (await db.execute(select(Memory))).scalar_one()
        assert note.project == "шахматы" and note.memory_type == "project"
        assert note.created_by == "system" and "зевков 1" in note.content
        # Turning it off closes the note (it stays in history); turning it on writes it again.
        off = await client.put(
            "/api/v1/chess/coach/prefs", json={"remember": False}, headers=headers
        )
        assert off.json() == {"level": 3, "remember": False}
        async with app.state.db.sessionmaker() as db:
            assert (await db.execute(select(Memory.valid_to))).scalar_one() is not None
        await client.put("/api/v1/chess/coach/prefs", json={"remember": True}, headers=headers)
        async with app.state.db.sessionmaker() as db:
            current = (
                (await db.execute(select(Memory).where(Memory.valid_to.is_(None)))).scalars().all()
            )
        assert len(current) == 1


async def test_lesson_progress(chess_app: tuple[FastAPI, FakeCoachEngine]) -> None:
    app, _ = chess_app
    async with logged_in_client(app) as client:
        headers = await csrf_headers(client)
        url = "/api/v1/chess/coach/lessons/tactics-fork/progress"
        assert (await client.put(url, json={"step": 3}, headers=headers)).json()["step"] == 3
        done = (await client.put(url, json={"step": 7, "completed": True}, headers=headers)).json()
        assert done["completed_at"] is not None
        rows = (await client.get("/api/v1/chess/coach/lessons/progress")).json()
        assert [r["lesson_id"] for r in rows] == ["tactics-fork"]
        bad = await client.put(
            "/api/v1/chess/coach/lessons/Bad%20Id/progress", json={"step": 1}, headers=headers
        )
        assert bad.status_code == 422
        assert (await client.get("/api/v1/chess/coach/mistakes")).json() == []
        assert (await client.get("/api/v1/chess/coach/openings")).json() == []


async def test_the_teacher_is_off_without_the_chess_service(app: FastAPI, owner: Any) -> None:
    async with logged_in_client(app) as client:
        headers = await csrf_headers(client)
        assert (await client.get("/api/v1/chess/coach")).json()["available"] is False
        resp = await client.post(
            "/api/v1/chess/coach/play", json={"level": 3, "color": "white"}, headers=headers
        )
        assert resp.status_code == 503
