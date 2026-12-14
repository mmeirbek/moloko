"""Memory v3, trust: «Что я использовал» under an answer and the one-tap fixes — wrong
(close, then the owner's text replaces it), don't mention (known, searchable, never in the
prompt by itself), undoing an answer's memory changes, and numbered sources for [n]."""

from __future__ import annotations

import uuid
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select

from app.models.audit_log import AuditLog
from app.models.event import AgentEvent
from app.models.sleep import Observation
from app.services.chat import chat_prompt
from app.services.chat_memory import Recalled
from tests.conftest import AppFactory, add_mock_model, csrf_headers, logged_in_client
from tests.prompt_helpers import data_of
from tests.test_chat_api import new_chat
from tests.test_chat_memory import make_owner
from tests.test_chat_memory_tools import TOOLS, Model, calls, directive, facts, say, tool_results
from tests.test_chat_memory_tools import model as model
from tests.test_memory import remember
from tests.test_search import reindex


async def post(client: httpx.AsyncClient, url: str, body: Any = None) -> httpx.Response:
    return await client.post(url, json=body, headers=await csrf_headers(client))


async def last_answer(client: httpx.AsyncClient, chat: str) -> dict[str, Any]:
    page = (await client.get(f"/api/v1/chats/{chat}/messages")).json()["items"]
    return dict(page[-1])


async def test_dont_mention_keeps_a_fact_out_of_the_prompt_but_search_finds_it(
    app_factory: AppFactory, model: Model
) -> None:
    app = await app_factory(**{**TOOLS, "chat_recall_enabled": True})
    owner = await make_owner(app)
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        secret = (await remember(client, title="Диагноз", content="Лечит спину")).json()
        city = (await remember(client, title="Город", content="Живёт в Алматы")).json()
        resp = await client.patch(
            f"/api/v1/memories/{secret['id']}",
            json={"mention": False},
            headers=await csrf_headers(client),
        )
        assert resp.status_code == 200 and resp.json()["mention"] is False
        chat = (await new_chat(client))["id"]
        await reindex(app, owner)  # recall could find it by the same words

        await say(
            app, client, chat, "как спину лечить? " + directive("memory_search", query="спину")
        )
        first = model.chat[0]
        assert "Лечит спину" not in data_of(first)  # not a fact, not recall
        assert 'n="1" type="user" title="Город"' in data_of(first)
        # Only the fact list is numbered: the muted fact is not among what the answer used.
        answer = await last_answer(client, chat)
        assert answer["memory_used"]["facts"] == [{"id": city["id"], "n": 1}]
        (found,) = tool_results(model.chat[-1])
        assert "Лечит спину" in found  # still known: memory_search brings it back

        # Back on: it is in the next prompt again; both changes are audited with an event.
        resp = await client.patch(
            f"/api/v1/memories/{secret['id']}",
            json={"mention": True},
            headers=await csrf_headers(client),
        )
        assert resp.json()["mention"] is True
        await say(app, client, chat, "ещё раз")
        assert "Лечит спину" in data_of(model.chat[-1])
        async with app.state.db.sessionmaker() as db:
            audits = (
                await db.execute(
                    select(AuditLog.details).where(
                        AuditLog.action == "memory.updated",
                        AuditLog.resource_id == secret["id"],
                    )
                )
            ).scalars()
            assert [d["changed"] for d in audits] == [["mention"], ["mention"]]
            events = (
                await db.execute(select(AgentEvent).where(AgentEvent.type == "memory.changed"))
            ).scalars()
            actions = [
                e.payload["action"] for e in events if e.payload["memory_id"] == secret["id"]
            ]
            assert actions == ["memory.created", "memory.updated", "memory.updated"]


async def test_wrong_closes_the_fact_and_the_owners_text_replaces_it(
    app_factory: AppFactory, model: Model
) -> None:
    app = await app_factory(**TOOLS)
    await make_owner(app)
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        city = (await remember(client, title="Город", content="Живёт в Астане")).json()
        job = (await remember(client, title="Работа", content="Работает в банке")).json()
        gone = (await remember(client, title="Кот", content="Есть кот Барсик")).json()
        chat = (await new_chat(client))["id"]
        await say(app, client, chat, "что ты обо мне знаешь?")
        answer = await last_answer(client, chat)
        numbers = {f["id"]: f["n"] for f in answer["memory_used"]["facts"]}
        assert set(numbers) == {city["id"], job["id"], gone["id"]}

        # One tap closes it; the right text follows from the inline field.
        resp = await post(client, f"/api/v1/memories/{city['id']}/wrong", {})
        assert resp.status_code == 200, resp.text
        assert resp.json()["valid_to"] is not None and resp.json()["superseded_by"] is None
        resp = await post(client, f"/api/v1/memories/{city['id']}/wrong", {"content": "Алматы"})
        assert resp.status_code == 200, resp.text
        new = resp.json()
        assert new["created_by"] == "user" and new["content"] == "Алматы"
        assert new["title"] == "Город" and new["valid_to"] is None
        # Already replaced: a second correction goes to the new fact, not this one.
        resp = await post(client, f"/api/v1/memories/{city['id']}/wrong", {"content": "Шымкент"})
        assert resp.status_code == 422 and resp.json()["error"]["code"] == "memory_already_replaced"
        # Closed without a replacement; and one deleted outright.
        assert (await post(client, f"/api/v1/memories/{job['id']}/wrong")).status_code == 200
        resp = await client.delete(
            f"/api/v1/memories/{gone['id']}", headers=await csrf_headers(client)
        )
        assert resp.status_code == 204

        # The panel resolves what the answer used to how it is now, closed ones included.
        resp = await client.get(f"/api/v1/messages/{answer['id']}/memory-used")
        assert resp.status_code == 200, resp.text
        items = {f["id"]: f for f in resp.json()["facts"]}
        assert items[city["id"]]["status"] == "replaced"
        assert items[city["id"]]["content"] == "Живёт в Астане"
        assert items[city["id"]]["replacement"] == "Алматы"
        assert items[job["id"]]["status"] == "closed" and items[job["id"]]["replacement"] is None
        assert items[gone["id"]] == {
            "n": numbers[gone["id"]],
            "id": gone["id"],
            "status": "gone",
            "title": "",
            "content": "",
            "mention": True,
            "created_by": None,
            "replacement": None,
        }
        assert {f["n"] for f in items.values()} == set(numbers.values())

        # The next answer no longer sees the wrong fact, only the owner's text.
        await say(app, client, chat, "а теперь?")
        system = data_of(model.chat[-1])
        assert "Астане" not in system and "Алматы" in system and "банке" not in system
        async with app.state.db.sessionmaker() as db:
            actions = (
                await db.execute(
                    select(AuditLog.action).where(AuditLog.action == "memory.marked_wrong")
                )
            ).scalars()
            assert len(list(actions)) == 3

        # Closed by mistake: the existing undo makes it current again.
        resp = await post(client, f"/api/v1/memories/{job['id']}/undo")
        assert resp.status_code == 200 and resp.json()["valid_to"] is None


async def test_undo_all_reverts_every_change_of_the_answer_at_once(
    app_factory: AppFactory, model: Model
) -> None:
    app = await app_factory(**TOOLS)
    await make_owner(app)
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        tea = (await remember(client, title="Чай", content="Пьёт зелёный чай")).json()
        chat = (await new_chat(client))["id"]
        model.script = lambda req: (
            calls(
                ("memory_search", {"query": "кофе"}),
                ("memory_remember", {"title": "Кофе", "content": "Пьёт кофе", "quote": "пью кофе"}),
                ("memory_forget", {"fact": 1, "quote": "чай больше не пью"}),
            )
            if req.messages[-1].role == "user"
            else None
        )
        await say(app, client, chat, "Я теперь пью кофе, чай больше не пью")
        answer = await last_answer(client, chat)
        assert [o["op"] for o in answer["memory_used"]["ops"]] == ["search", "remember", "forget"]
        assert [f["title"] for f in await facts(client)] == ["Кофе"]

        resp = await post(client, f"/api/v1/messages/{answer['id']}/memory-undo")
        assert resp.status_code == 200, resp.text
        assert resp.json() == {"undone": 2}
        assert [f["id"] for f in await facts(client)] == [tea["id"]]
        ops = (await last_answer(client, chat))["memory_used"]["ops"]
        assert [o.get("undone") for o in ops] == [False, True, True]
        # Nothing left: a second tap changes nothing and says so.
        resp = await post(client, f"/api/v1/messages/{answer['id']}/memory-undo")
        assert resp.json() == {"undone": 0}
        async with app.state.db.sessionmaker() as db:
            audit = (
                await db.execute(select(AuditLog).where(AuditLog.action == "memory.answer_undone"))
            ).scalar_one()
            assert audit.details == {"ops": 2} and audit.resource_id == answer["id"]

        missing = uuid.uuid4()
        resp = await client.get(f"/api/v1/messages/{missing}/memory-used")
        assert resp.status_code == 404
        assert (await post(client, f"/api/v1/messages/{missing}/memory-undo")).status_code == 404


@pytest.mark.parametrize("cite", [True, False])
async def test_recall_sources_are_numbered_after_the_facts(app: FastAPI, cite: bool) -> None:
    owner = await make_owner(app)
    async with logged_in_client(app) as client:
        await remember(client, title="Город", content="Живёт в Алматы")
        await remember(client, title="Работа", content="Работает в банке")
    found = [
        Recalled("conversation", uuid.uuid4(), "Отпуск", "Летим в Стамбул"),
        Recalled("task", uuid.uuid4(), "Отчёт", "Готов"),
    ]
    async with app.state.db.sessionmaker() as db:
        built = await chat_prompt(
            db, app.state.settings, owner.id, persona_id=None, recalled=found, cite=cite
        )
    assert [s["n"] for s in built.recall] == [3, 4]
    assert [s["id"] for s in built.used()["recall"]] == [str(r.id) for r in found]
    assert '<recalled n="3" source="conversation" title="Отпуск"' in built.context
    assert ("[2]" in (built.system or "")) is cite  # the instruction's example, only when asked


async def test_the_panel_shows_accepted_observations_and_their_rejection(
    app_factory: AppFactory, model: Model
) -> None:
    app = await app_factory(**TOOLS)
    owner = await make_owner(app)
    async with app.state.db.sessionmaker() as db:
        o = Observation(user_id=owner.id, text="Лучше думает по утрам", kind="pattern")
        o.status = "accepted"
        db.add(o)
        await db.commit()
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        chat = (await new_chat(client))["id"]
        await say(app, client, chat, "когда мне учиться?")
        answer = await last_answer(client, chat)
        assert answer["memory_used"]["observations"] == [{"id": str(o.id)}]
        items = (await client.get(f"/api/v1/messages/{answer['id']}/memory-used")).json()
        assert items["observations"] == [
            {"id": str(o.id), "status": "accepted", "text": "Лучше думает по утрам"}
        ]
        assert (await post(client, f"/api/v1/observations/{o.id}/reject")).status_code == 200
        items = (await client.get(f"/api/v1/messages/{answer['id']}/memory-used")).json()
        assert items["observations"][0]["status"] == "rejected"
        await say(app, client, chat, "а вечером?")
        assert "Лучше думает по утрам" not in data_of(model.chat[-1])
