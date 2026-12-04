"""#128: projects and favourites — the owner's moves, and moloko sorting chats by itself."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy import select, update

from app.models.chat import Conversation
from app.models.memory import Memory
from app.models.task import Task
from app.models.usage import UsageRecord
from app.providers import mock_provider
from app.providers.base import ChatRequest, ChatResult, Usage
from app.services.project_sorter import SORT_INSTRUCTIONS, parse_decision, sort_due
from tests.conftest import AppFactory, add_mock_model, csrf_headers, logged_in_client
from tests.test_chat_api import new_chat, send
from tests.test_chat_memory import make_owner
from tests.test_memory import remember


class Sorter:
    """Mock model: answers chat normally; to sorting calls it returns ``self.answer``."""

    def __init__(self) -> None:
        self.calls: list[ChatRequest] = []
        self.answer: dict[str, Any] = {"project": None}

    def __call__(self, req: ChatRequest) -> ChatResult | None:
        if req.system == SORT_INSTRUCTIONS:
            self.calls.append(req)
            return ChatResult(text=json.dumps(self.answer), usage=Usage(300, 20), model=req.model)
        return None


@pytest.fixture
def sorter(monkeypatch: pytest.MonkeyPatch) -> Sorter:
    m = Sorter()
    monkeypatch.setattr(mock_provider, "_handlers", [m])
    return m


async def _app(app_factory: AppFactory, **overrides: Any) -> FastAPI:
    app = await app_factory(projects_idle_minutes=0, **overrides)
    await make_owner(app)
    return app


async def _chat(app: FastAPI, client: Any, *texts: str) -> str:
    chat = await new_chat(client)
    for text in texts:
        events = await send(client, chat["id"], text)
        assert events[-1][0] == "message.completed", events[-1]
    await app.state.chat_streams.idle()
    return str(chat["id"])


async def _quiet(app: FastAPI) -> None:
    """Every chat went quiet a minute ago (the sorter waits for that)."""
    async with app.state.db.sessionmaker() as db:
        await db.execute(
            update(Conversation).values(last_message_at=datetime.now(UTC) - timedelta(minutes=1))
        )
        await db.commit()


async def _sort(app: FastAPI) -> int:
    await _quiet(app)
    return await sort_due(app.state.db.sessionmaker, app.state.gateway, app.state.settings)


async def _chat_row(app: FastAPI, chat_id: str) -> Conversation:
    async with app.state.db.sessionmaker() as db:
        conv = await db.get(Conversation, uuid.UUID(chat_id))
    assert conv is not None
    return conv


def test_the_models_answer_is_read_carefully() -> None:
    assert parse_decision('{"project": " moloko  app "}', 0).project == "moloko app"
    assert parse_decision('Sure: {"project": null}', 3).project is None
    new = parse_decision(
        json.dumps({"new_project": {"name": "Поездка", "description": "Отпуск", "chats": [2, 9]}}),
        3,
    )
    assert (new.new_name, new.with_chats) == ("Поездка", (2,))  # 9 was never shown
    # A new project needs a second chat; nonsense is "no project".
    assert parse_decision('{"new_project": {"name": "X", "chats": []}}', 3).new_name is None
    assert parse_decision('{"new_project": {"name": "X", "chats": [true]}}', 3).new_name is None
    assert parse_decision("not json", 3) == parse_decision("[1]", 3)


async def test_the_owner_creates_renames_merges_and_deletes_projects(
    app_factory: AppFactory,
) -> None:
    app = await _app(app_factory)
    async with logged_in_client(app) as client:
        headers = await csrf_headers(client)
        await add_mock_model(client)
        made = await client.post("/api/v1/projects", json={"name": " Шахматы "}, headers=headers)
        assert made.status_code == 201 and made.json()["name"] == "Шахматы"
        same = await client.post("/api/v1/projects", json={"name": "шахматы"}, headers=headers)
        assert same.status_code == 409
        other = (
            await client.post("/api/v1/projects", json={"name": "Chess"}, headers=headers)
        ).json()
        await remember(client, memory_type="project", project="Шахматы", title="Рейтинг")
        chat_id = await _chat(app, client, "привет")
        moved = await client.patch(
            f"/api/v1/projects/items/chat/{chat_id}",
            json={"project_id": made.json()["id"], "starred": True},
            headers=headers,
        )
        assert moved.status_code == 200 and moved.json()["starred_at"]

        # Renaming rewrites the memory's project: memory and projects agree.
        renamed = await client.patch(
            f"/api/v1/projects/{made.json()['id']}", json={"name": "Шахматы 2"}, headers=headers
        )
        assert renamed.status_code == 200 and renamed.json()["chats"] == 1
        async with app.state.db.sessionmaker() as db:
            assert (await db.execute(select(Memory.project))).scalars().all() == ["Шахматы 2"]

        # Merging moves the chats and the memory, then the project is gone.
        merged = await client.post(
            f"/api/v1/projects/{made.json()['id']}/merge",
            json={"into": other["id"]},
            headers=headers,
        )
        assert merged.status_code == 200 and merged.json()["chats"] == 1
        assert [p["name"] for p in (await client.get("/api/v1/projects")).json()] == ["Chess"]
        in_project = await client.get("/api/v1/chats", params={"project_id": other["id"]})
        assert [c["id"] for c in in_project.json()["items"]] == [chat_id]
        starred = await client.get("/api/v1/chats", params={"starred": "true"})
        assert [c["id"] for c in starred.json()["items"]] == [chat_id]

        # Deleting keeps the chat, without a project; unstarring takes it out of favourites.
        gone = await client.delete(f"/api/v1/projects/{other['id']}", headers=headers)
        assert gone.status_code == 204
        await client.patch(
            f"/api/v1/projects/items/chat/{chat_id}", json={"starred": False}, headers=headers
        )
        chat = (await client.get(f"/api/v1/chats/{chat_id}")).json()
        assert chat["project_id"] is None and chat["starred_at"] is None


async def test_projects_are_the_owners_alone(app_factory: AppFactory) -> None:
    app = await _app(app_factory)
    async with logged_in_client(app) as client:
        headers = await csrf_headers(client)
        missing = await client.patch(
            f"/api/v1/projects/items/chat/{uuid.uuid4()}", json={"starred": True}, headers=headers
        )
        assert missing.status_code == 404
        await add_mock_model(client)
        chat_id = await _chat(app, client, "привет")
        foreign = await client.patch(
            f"/api/v1/projects/items/chat/{chat_id}",
            json={"project_id": str(uuid.uuid4())},
            headers=headers,
        )
        assert foreign.status_code == 404


async def test_moloko_puts_a_chat_into_the_project_it_is_about(
    app_factory: AppFactory, sorter: Sorter
) -> None:
    app = await _app(app_factory)
    async with logged_in_client(app) as client:
        headers = await csrf_headers(client)
        await add_mock_model(client)
        project = (
            await client.post("/api/v1/projects", json={"name": "moloko"}, headers=headers)
        ).json()
        chat_id = await _chat(app, client, "почини сайдбар", "и список чатов")
        short = await _chat(app, client, "привет")  # one message: not worth a call yet
        sorter.answer = {"project": "MOLOKO"}
        assert await _sort(app) == 1
        assert len(sorter.calls) == 1
        prompt = sorter.calls[0].messages[0].content
        assert "<projects>\n- moloko" in prompt and "почини сайдбар" in prompt
        assert (await _chat_row(app, chat_id)).project_id == uuid.UUID(project["id"])
        assert (await _chat_row(app, short)).project_checked_at is None
        # Once: the next tick does not look at it again, and the owner's move stays.
        await client.patch(
            f"/api/v1/projects/items/chat/{chat_id}", json={"project_id": None}, headers=headers
        )
        assert await _sort(app) == 0 and len(sorter.calls) == 1
        assert (await _chat_row(app, chat_id)).project_id is None
    async with app.state.db.sessionmaker() as db:
        [cost] = (await db.execute(select(UsageRecord.source))).scalars().all()[-1:]
    assert cost == "memory"  # counted in the ledger


async def test_two_chats_about_a_new_thing_make_a_new_project(
    app_factory: AppFactory, sorter: Sorter
) -> None:
    app = await _app(app_factory)
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        first = await _chat(app, client, "куда поехать в марте", "бюджет 1000$")
        sorter.answer = {"project": None}  # alone: no project yet
        await _sort(app)
        assert (await _chat_row(app, first)).project_id is None
        second = await _chat(app, client, "билеты в Стамбул", "и отель")
        sorter.answer = {
            "new_project": {"name": "Поездка в Стамбул", "description": "Март", "chats": [1]}
        }
        assert await _sort(app) == 1
        assert "1. " in sorter.calls[-1].messages[0].content  # the lonely chat was listed
        projects = (await client.get("/api/v1/projects")).json()
        assert [(p["name"], p["created_by"], p["chats"]) for p in projects] == [
            ("Поездка в Стамбул", "moloko", 2)
        ]
        assert (await _chat_row(app, first)).project_id == (await _chat_row(app, second)).project_id


async def test_a_memory_project_name_becomes_the_project(
    app_factory: AppFactory, sorter: Sorter
) -> None:
    app = await _app(app_factory)
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        await remember(client, memory_type="project", project="Диплом", title="Тема")
        chat_id = await _chat(app, client, "глава 2 диплома", "введение")
        sorter.answer = {"project": "диплом"}
        await _sort(app)
        assert "Диплом" in sorter.calls[0].messages[0].content
        [project] = (await client.get("/api/v1/projects")).json()
        assert project["name"] == "диплом" and project["chats"] == 1
        assert (await _chat_row(app, chat_id)).project_id == uuid.UUID(project["id"])
        # An invented name that is neither a project nor in memory is not created.
        other = await _chat(app, client, "что-то", "ещё")
        sorter.answer = {"project": "Выдумка"}
        await _sort(app)
        assert (await _chat_row(app, other)).project_id is None
        assert len((await client.get("/api/v1/projects")).json()) == 1


async def test_a_chat_kept_out_of_learning_is_not_read(
    app_factory: AppFactory, sorter: Sorter
) -> None:
    app = await _app(app_factory)
    async with logged_in_client(app) as client:
        headers = await csrf_headers(client)
        await add_mock_model(client)
        private = await _chat(app, client, "личное", "очень")
        await client.patch(
            f"/api/v1/chats/{private}", json={"learn_memory": False}, headers=headers
        )
        await _sort(app)
    assert sorter.calls == []
    row = await _chat_row(app, private)
    assert row.project_id is None and row.project_checked_at is not None


async def test_a_task_from_a_chat_follows_the_chat(app_factory: AppFactory, sorter: Sorter) -> None:
    app = await _app(app_factory)
    async with logged_in_client(app) as client:
        headers = await csrf_headers(client)
        await add_mock_model(client)
        project = (
            await client.post("/api/v1/projects", json={"name": "Сайт"}, headers=headers)
        ).json()
        chat_id = await _chat(app, client, "сделай сайт", "лендинг")
        async with app.state.db.sessionmaker() as db:
            conv = await db.get(Conversation, uuid.UUID(chat_id))
            assert conv is not None
            task = Task(
                user_id=conv.user_id,
                title="Лендинг",
                task_type="user",
                status="completed",
                extra={"conversation_id": chat_id},
            )
            db.add(task)
            await db.commit()
            task_id = task.id
        sorter.answer = {"project": "Сайт"}
        await _sort(app)  # the chat first
        await _sort(app)  # then its task follows, without a call
        assert len(sorter.calls) == 1
        listed = await client.get("/api/v1/tasks", params={"project_id": project["id"]})
        assert [t["id"] for t in listed.json()["items"]] == [str(task_id)]
