"""Sprint 16: teacher mode — topics from chats and by hand, cards, FSRS reviews, the switch,
and moloko's heartbeat seeing what is due."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from sqlalchemy import select

from app.learning.service import CARDS_INSTRUCTIONS, review
from app.memory.learn import LEARN_INSTRUCTIONS, parse_topics
from app.models import User
from app.models.learning import LearningTopic, ReviewCard
from app.outreach.engine import gather
from app.providers import mock_provider
from app.providers.base import ChatRequest, ChatResult, Usage
from tests.conftest import AppFactory, add_mock_model, csrf_headers, logged_in_client
from tests.test_chat_api import new_chat, send
from tests.test_chat_memory import make_owner


class Tutor:
    def __init__(self) -> None:
        self.topics: list[dict[str, str]] = []
        self.card_calls: list[ChatRequest] = []

    def __call__(self, req: ChatRequest) -> ChatResult | None:
        system = req.system or ""
        if system.startswith(LEARN_INSTRUCTIONS[:40]):
            body = json.dumps({"changes": [], "topics": self.topics})
            return ChatResult(text=body, usage=Usage(100, 10), model=req.model)
        if system.startswith(CARDS_INSTRUCTIONS[:40]):
            self.card_calls.append(req)
            cards = [
                {"q": "What does `async` return?", "a": "A coroutine object."},
                {"q": "How do you run it?", "a": "await it, or asyncio.run()."},
            ]
            return ChatResult(
                text=json.dumps({"cards": cards}), usage=Usage(50, 50), model=req.model
            )
        return None


@pytest.fixture
def tutor(monkeypatch: pytest.MonkeyPatch) -> Tutor:
    t = Tutor()
    monkeypatch.setattr(mock_provider, "_handlers", [t])
    return t


def test_parse_topics() -> None:
    text = json.dumps(
        {
            "changes": [],
            "topics": [
                {"title": "asyncio", "why": "x"},
                {"title": ""},
                {"title": "b"},
                {"title": "c"},
            ],
        }
    )
    assert parse_topics(text, 2) == [("asyncio", "x"), ("b", "")]
    assert parse_topics(text, 0) == []
    assert parse_topics("{}", 2) == []


async def test_topics_from_chat_become_cards_and_reviews_move_them(
    app_factory: AppFactory, tutor: Tutor
) -> None:
    app = await app_factory(
        memory_learn_enabled=True, chat_pinned_memory=False, chat_auto_handoff=False
    )
    user = await make_owner(app)
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        chat = (await new_chat(client))["id"]
        tutor.topics = [{"title": "Python asyncio", "why": "confused await and run"}]
        await send(client, chat, "I don't get why my coroutine never runs in asyncio")
        await app.state.chat_streams.idle()
        topics = (await client.get("/api/v1/learning/topics")).json()
        assert [(t["title"], t["source"], t["cards"]) for t in topics] == [
            ("Python asyncio", "chat", 2)
        ]
        # The cards were written from the owner's own message, fenced as data.
        assert "my coroutine never runs" in tutor.card_calls[-1].messages[0].content

        # The same topic again does not duplicate.
        await send(client, chat, "still confused about asyncio coroutines honestly")
        await app.state.chat_streams.idle()
        assert len((await client.get("/api/v1/learning/topics")).json()) == 1

        due = (await client.get("/api/v1/learning/due")).json()
        assert len(due) == 2 and due[0]["topic_title"] == "Python asyncio"
        resp = await client.post(
            f"/api/v1/learning/cards/{due[0]['id']}/review",
            json={"rating": 3},
            headers=await csrf_headers(client),
        )
        assert resp.status_code == 200 and resp.json()["reps"] == 1
        assert datetime.fromisoformat(resp.json()["due"]) > datetime.now(UTC)
        overview = (await client.get("/api/v1/learning")).json()
        assert overview["due"] == 1 and overview["reviewed_week"] == 1
        assert overview["topics_week"] == ["Python asyncio"]

    # moloko's heartbeat sees what is due.
    async with app.state.db.sessionmaker() as db:
        data = await gather(
            db,
            user.id,
            app.state.settings,
            since=datetime.now(UTC) - timedelta(days=1),
            conversation_id=None,
            recent=False,
        )
    assert "<learning" in data.text and "1 review card(s) are due now." in data.text


async def test_again_counts_a_lapse_and_switch_off_stops_new_topics(
    app_factory: AppFactory, tutor: Tutor
) -> None:
    app = await app_factory(
        memory_learn_enabled=True, chat_pinned_memory=False, chat_auto_handoff=False
    )
    user = await make_owner(app)
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        resp = await client.post(
            "/api/v1/learning/topics",
            json={"title": "SQL joins", "notes": "LEFT vs INNER"},
            headers=await csrf_headers(client),
        )
        assert resp.status_code == 201 and resp.json()["cards"] == 2
        resp = await client.put(
            "/api/v1/learning/settings", json={"enabled": False}, headers=await csrf_headers(client)
        )
        assert resp.json()["enabled"] is False
        chat = (await new_chat(client))["id"]
        tutor.topics = [{"title": "Docker volumes", "why": "lost data"}]
        await send(client, chat, "my docker data disappeared after restart again")
        await app.state.chat_streams.idle()
        titles = [t["title"] for t in (await client.get("/api/v1/learning/topics")).json()]
        assert titles == ["SQL joins"]
        topic_id = (await client.get("/api/v1/learning/topics")).json()[0]["id"]
        resp = await client.patch(
            f"/api/v1/learning/topics/{topic_id}",
            json={"status": "archived"},
            headers=await csrf_headers(client),
        )
        assert resp.json()["status"] == "archived"
        assert (await client.get("/api/v1/learning/due")).json() == []  # archived: not due

    async with app.state.db.sessionmaker() as db:
        card = (await db.execute(select(ReviewCard))).scalars().first()
        assert card is not None
        updated = await review(db, user.id, card.id, 1, app.state.settings)
        assert updated.lapses == 1 and updated.reps == 1
        await db.commit()
        assert (await db.execute(select(LearningTopic))).scalars().first() is not None


async def test_cards_belong_to_their_owner(app: FastAPI, owner: User) -> None:
    async with logged_in_client(app) as client:
        resp = await client.post(
            f"/api/v1/learning/cards/{owner.id}/review",
            json={"rating": 3},
            headers=await csrf_headers(client),
        )
        assert resp.status_code == 404
        bad = await client.post(
            f"/api/v1/learning/cards/{owner.id}/review",
            json={"rating": 9},
            headers=await csrf_headers(client),
        )
        assert bad.status_code == 422
