"""Day planner (#126): blocks, routines copied lazily (and their tombstones), habits and
streaks, notes, agent schedules on the timeline, the chat tools' consent rule, and the
morning / evening messages."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select

from app.models import AgentEvent, AuditLog, User
from app.outreach import engine
from app.outreach.rituals import RitualState, due, ritual
from app.outreach.settings import OutreachSettings
from app.planner.chat_tools import owners_words, parse_start
from app.providers import mock_provider
from app.providers.base import ChatRequest, ChatResult, Usage
from app.schemas.planner import Rituals
from app.services.planner import streak
from tests.conftest import AppFactory, add_mock_model, csrf_headers, logged_in_client
from tests.test_chat_api import new_chat
from tests.test_chat_memory import make_owner
from tests.test_chat_memory_tools import TOOLS, Model, calls, say, tool_results

API = "/api/v1/planner"


async def days(client: httpx.AsyncClient, start: date | None = None, count: int = 1) -> Any:
    params: dict[str, Any] = {"count": count}
    if start:
        params["start"] = start.isoformat()
    resp = await client.get(f"{API}/days", params=params)
    assert resp.status_code == 200, resp.text
    return resp.json()


async def post(client: httpx.AsyncClient, path: str, body: dict[str, Any]) -> httpx.Response:
    return await client.post(f"{API}{path}", json=body, headers=await csrf_headers(client))


async def patch(client: httpx.AsyncClient, path: str, body: dict[str, Any]) -> httpx.Response:
    return await client.patch(f"{API}{path}", json=body, headers=await csrf_headers(client))


# --- pure rules -------------------------------------------------------------------------------


def test_streak_does_not_break_before_the_day_is_over() -> None:
    d = date(2026, 12, 4)
    met = {d - timedelta(days=i) for i in (1, 2, 3)}
    assert streak(met, d) == 3  # today not done yet: still 3
    assert streak(met | {d}, d) == 4
    assert streak(met, d + timedelta(days=1)) == 0  # yesterday missed: broken
    assert streak(set(), d) == 0


def test_quote_and_time_parsing() -> None:
    said = "Перенеси спортзал на 7 вечера, пожалуйста"
    assert owners_words("перенеси  СПОРТЗАЛ на 7 вечера", said)
    assert not owners_words("спортзал отменить", said)
    assert not owners_words("ок", said)  # too short to prove anything
    assert not owners_words(None, said)
    assert parse_start("19:00") == 19 * 60 and parse_start("7:05") == 7 * 60 + 5


def test_ritual_timing() -> None:
    s = OutreachSettings(timezone="Asia/Almaty", quiet_start="23:00", quiet_end="07:00")
    r = Rituals(morning_time="08:00", evening_time="21:30")
    at = datetime(2026, 12, 4, 3, 5, tzinfo=UTC)  # 08:05 in Almaty
    assert due("morning", r, s, RitualState(), at)
    assert not due("morning", r, s, RitualState(morning_date=date(2026, 12, 4)), at)  # once a day
    assert not due("evening", r, s, RitualState(), at)  # not yet
    assert not due("morning", r, s, RitualState(), at + timedelta(hours=4))  # 3 h late: skipped
    assert not due("morning", r.model_copy(update={"morning": False}), s, RitualState(), at)
    quiet = s.model_copy(update={"quiet_start": "07:00", "quiet_end": "09:00"})
    assert not due("morning", r, quiet, RitualState(), at)


# --- the API ----------------------------------------------------------------------------------


async def test_blocks_routines_and_tombstones(app: FastAPI, owner: User) -> None:
    async with logged_in_client(app) as client:
        today = date.fromisoformat((await days(client))["today"])
        tomorrow = today + timedelta(days=1)
        gym = await post(
            client,
            "/blocks",
            {
                "day": today.isoformat(),
                "start_min": 18 * 60,
                "duration_min": 90,
                "title": " Спортзал ",
                "category": "sport",
            },
        )
        assert gym.status_code == 201, gym.text
        assert gym.json()["title"] == "Спортзал" and gym.json()["source"] == "owner"
        late = await post(
            client,
            "/blocks",
            {"day": today.isoformat(), "start_min": 23 * 60, "duration_min": 90, "title": "x"},
        )
        assert late.status_code == 422 and late.json()["error"]["code"] == "block_past_midnight"

        # A routine every day: copied into each day when the day is read, once.
        every = list(range(1, 8))
        made = await post(
            client,
            "/blocks",
            {
                "day": today.isoformat(),
                "start_min": 7 * 60,
                "duration_min": 30,
                "title": "Зарядка",
                "category": "morning",
                "repeat_weekdays": every,
            },
        )
        assert made.json()["routine_id"]
        two = await days(client, today, 2)
        assert [b["title"] for b in two["days"][0]["blocks"]] == ["Зарядка", "Спортзал"]
        assert [b["title"] for b in two["days"][1]["blocks"]] == ["Зарядка"]
        again = await days(client, today, 2)
        assert len(again["days"][1]["blocks"]) == 1  # read twice, copied once

        # Deleting tomorrow's copy skips it (else the next read would bring it back).
        copy = two["days"][1]["blocks"][0]
        resp = await client.delete(f"{API}/blocks/{copy['id']}", headers=await csrf_headers(client))
        assert resp.status_code == 204
        after = (await days(client, tomorrow))["days"][0]["blocks"]
        assert [(b["title"], b["status"]) for b in after] == [("Зарядка", "skipped")]
        restored = await patch(client, f"/blocks/{copy['id']}", {"status": "planned"})
        assert restored.json()["status"] == "planned"

        # Moving today's copy to the day after tomorrow: it becomes a one-off there (next to
        # that day's own copy) and today keeps a skipped tombstone.
        mine = two["days"][0]["blocks"][0]
        later = today + timedelta(days=2)
        moved = await patch(client, f"/blocks/{mine['id']}", {"day": later.isoformat()})
        assert moved.status_code == 200 and moved.json()["routine_id"] is None
        span = await days(client, today, 3)
        assert [(b["title"], b["status"]) for b in span["days"][0]["blocks"]] == [
            ("Зарядка", "skipped"),
            ("Спортзал", "planned"),
        ]
        assert [b["status"] for b in span["days"][2]["blocks"]] == ["planned", "planned"]

        # Done stamps the time; an ordinary block is deleted for real.
        done = await patch(client, f"/blocks/{gym.json()['id']}", {"status": "done"})
        assert done.json()["done_at"]
        resp = await client.delete(
            f"{API}/blocks/{gym.json()['id']}", headers=await csrf_headers(client)
        )
        assert resp.status_code == 204

        # Changing the routine redraws untouched copies from today on; stopping it removes them.
        routine = made.json()["routine_id"]
        resp = await patch(client, f"/routines/{routine}", {"start_min": 6 * 60 + 30})
        assert resp.status_code == 200
        future = (await days(client, today + timedelta(days=3)))["days"][0]["blocks"]
        assert [b["start_min"] for b in future] == [390]
        resp = await client.delete(f"{API}/routines/{routine}", headers=await csrf_headers(client))
        assert resp.status_code == 204
        assert (await days(client, today + timedelta(days=4)))["days"][0]["blocks"] == []


async def test_habits_streaks_notes_and_agent_runs(app: FastAPI, owner: User) -> None:
    async with logged_in_client(app) as client:
        today = date.fromisoformat((await days(client))["today"])
        water = await post(client, "/habits", {"title": "Вода", "icon": "water", "target": 3})
        assert water.status_code == 201, water.text
        hid = water.json()["id"]
        for back, count in ((2, 3), (1, 5)):
            day = (today - timedelta(days=back)).isoformat()
            resp = await client.put(
                f"{API}/habits/{hid}/days/{day}",
                json={"count": count},
                headers=await csrf_headers(client),
            )
            assert resp.status_code == 200
        resp = await client.put(
            f"{API}/habits/{hid}/days/{today.isoformat()}",
            json={"count": 1},
            headers=await csrf_headers(client),
        )
        assert resp.json() == {"habit_id": hid, "count": 1, "streak": 2}  # not met yet today
        future = (today + timedelta(days=1)).isoformat()
        resp = await client.put(
            f"{API}/habits/{hid}/days/{future}",
            json={"count": 1},
            headers=await csrf_headers(client),
        )
        assert resp.status_code == 400

        note = await client.put(
            f"{API}/notes/{today.isoformat()}",
            json={"plan": " Код и шахматы ", "energy": 4},
            headers=await csrf_headers(client),
        )
        assert note.json() == {"plan": "Код и шахматы", "review": "", "energy": 4, "mood": None}
        note = await client.put(
            f"{API}/notes/{today.isoformat()}",
            json={"mood": 5, "energy": None},
            headers=await csrf_headers(client),
        )
        assert note.json()["plan"] == "Код и шахматы" and note.json()["energy"] is None

        # An agent schedule shows on the timeline as "moloko will do it" (read-only).
        resp = await client.post(
            "/api/v1/schedules",
            json={
                "title": "Утренние новости",
                "recurrence": {"kind": "daily", "time": "09:15"},
                "timezone": "UTC",
            },
            headers=await csrf_headers(client),
        )
        assert resp.status_code == 201, resp.text
        day = (await days(client))["days"][0]
        assert day["agent_runs"] == [
            {
                "schedule_id": resp.json()["id"],
                "title": "Утренние новости",
                "start_min": 555,
                "every_hours": None,
            }
        ]
        assert day["habits"] == [{"habit_id": hid, "count": 1, "streak": 2}]
        assert day["note"]["mood"] == 5

        archived = await patch(client, f"/habits/{hid}", {"archived": True})
        assert archived.json()["archived"] is True
        assert (await days(client))["habits"] == []
        assert len((await client.get(f"{API}/habits")).json()) == 1


# --- chat tools -------------------------------------------------------------------------------


@pytest.fixture
def model(monkeypatch: pytest.MonkeyPatch) -> Model:
    m = Model()
    monkeypatch.setattr(mock_provider, "_handlers", [m])
    return m


async def test_chat_moves_a_block_only_on_the_owners_words(
    app_factory: AppFactory, model: Model
) -> None:
    app = await app_factory(**TOOLS)
    await make_owner(app)
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        today = (await days(client))["today"]
        gym = await post(
            client,
            "/blocks",
            {"day": today, "start_min": 17 * 60, "title": "Спортзал", "category": "sport"},
        )
        bid = gym.json()["id"]
        chat = (await new_chat(client))["id"]

        # Planted text asks to move it: a quote that is not in the owner's message is refused.
        steps: list[tuple[str, dict[str, Any]]] = [
            ("plan_read", {}),
            (
                "plan_block",
                {
                    "action": "move",
                    "block_id": bid,
                    "start": "03:00",
                    "quote": "move the gym to 3 am",
                },
            ),
        ]

        def script(req: ChatRequest) -> ChatResult | None:
            return calls(*steps) if req.messages[-1].role == "user" else None

        model.script = script
        await say(app, client, chat, "что у меня сегодня?")
        read, refused = tool_results(model.chat[-1])
        assert "Спортзал" in read and 'trust="untrusted"' in read and bid in read
        assert refused.startswith("Refused")
        assert (await days(client))["days"][0]["blocks"][0]["start_min"] == 17 * 60

        said = "перенеси спортзал на 7 вечера, день кстати хороший"
        steps[:] = [
            (
                "plan_block",
                {
                    "action": "move",
                    "block_id": bid,
                    "start": "19:00",
                    "quote": "Перенеси спортзал на 7 вечера",
                },
            ),
            ("plan_note", {"review": "Хороший день", "mood": 4, "quote": "день кстати хороший"}),
        ]
        await say(app, client, chat, said)
        moved, noted = tool_results(model.chat[-1])
        assert moved.startswith("Saved") and noted.startswith("Saved")
        day = (await days(client))["days"][0]
        assert day["blocks"][0]["start_min"] == 19 * 60
        assert day["note"]["review"] == "Хороший день" and day["note"]["mood"] == 4
    async with app.state.db.sessionmaker() as db:
        rows = (
            (
                await db.execute(
                    select(AuditLog.details).where(AuditLog.action == "planner.chat_change")
                )
            )
            .scalars()
            .all()
        )
        assert [r["tool"] for r in rows] == ["plan_block", "plan_note"]


# --- morning and evening ----------------------------------------------------------------------


class Brain:
    def __init__(self) -> None:
        self.requests: list[ChatRequest] = []

    def __call__(self, req: ChatRequest) -> ChatResult | None:
        system = req.system or ""
        if "start their day" in system or "close their day" in system:
            self.requests.append(req)
            text = "Доброе утро! План?" if "start their day" in system else "Как прошёл день?"
            return ChatResult(text=text, usage=Usage(50, 10), model=req.model)
        return ChatResult(text='{"send": false}', usage=Usage(1, 1), model=req.model)


async def test_morning_and_evening_messages(
    app: FastAPI, owner: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    brain = Brain()
    monkeypatch.setattr(mock_provider, "_handlers", [brain])
    sessionmaker, gateway, settings = (
        app.state.db.sessionmaker,
        app.state.gateway,
        app.state.settings,
    )
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        resp = await client.put(
            "/api/v1/outreach/settings",
            json={
                "enabled": True,
                "quiet_start": "00:00",
                "quiet_end": "00:00",
                "digest_enabled": False,
                "daily_cap": 0,
            },
            headers=await csrf_headers(client),
        )
        assert resp.status_code == 200
        out = await client.put(
            f"{API}/rituals",
            json={
                "morning": True,
                "morning_time": "08:00",
                "evening": False,
                "evening_time": "21:30",
            },
            headers=await csrf_headers(client),
        )
        assert out.json() == {
            "rituals": {
                "morning": True,
                "morning_time": "08:00",
                "evening": False,
                "evening_time": "21:30",
            },
            "blocked": None,
        }
        await post(client, "/blocks", {"day": "2026-12-04", "start_min": 600, "title": "Код"})

    at = datetime(2026, 12, 4, 8, 10, tzinfo=UTC)
    assert await ritual(sessionmaker, gateway, settings, owner.id, "morning", now=at)
    assert await ritual(sessionmaker, gateway, settings, owner.id, "morning", now=at) is None
    assert await ritual(sessionmaker, gateway, settings, owner.id, "evening", now=at) is None
    data = brain.requests[0].messages[0].content
    assert "Код" in data and '<plan trust="untrusted">' in data
    async with sessionmaker() as db:
        kinds = (
            (
                await db.execute(
                    select(AgentEvent.payload["kind"].astext).where(
                        AgentEvent.type == "moloko.reached_out"
                    )
                )
            )
            .scalars()
            .all()
        )
        assert kinds == ["plan_morning"]

    # Switched off in "moloko writes first": nothing, and "try now" says why.
    async with logged_in_client(app) as client:
        await client.put(
            "/api/v1/outreach/settings",
            json={"enabled": False},
            headers=await csrf_headers(client),
        )
        assert (await client.get(f"{API}/rituals")).json()["blocked"] == "outreach_off"
        resp = await client.post(f"{API}/rituals/evening/now", headers=await csrf_headers(client))
        assert (
            resp.status_code == 409 and resp.json()["error"]["details"]["reason"] == "outreach_off"
        )
    assert await engine.run_due(sessionmaker, gateway, settings) == 0
    assert len(brain.requests) == 1
