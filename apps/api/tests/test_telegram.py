"""Telegram replies are chat answers: failures are stored and told, a busy chat is not answered
twice, a worker that died mid-answer does not keep the chat busy, learning runs, voice notes
and photos get an honest answer, and a second program reading the same bot shows up in
Settings."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy import select

from app.memory.learn import LEARN_INSTRUCTIONS
from app.models import User
from app.models.chat import Message
from app.models.event import AgentEvent
from app.outreach import telegram, telegram_chat
from app.outreach.settings import (
    OutreachState,
    get_state,
    note_telegram_conflict,
    telegram_conflict,
)
from app.providers import mock_provider
from app.providers.base import ChatRequest, ChatResult, Usage
from app.services.chat_stream import ChatStreamManager
from app.workers import jobs
from tests.conftest import AppFactory, add_mock_model, csrf_headers, logged_in_client
from tests.test_chat_memory import make_owner

CHAT = 555


@dataclass
class Bot:
    """A fake Bot API: what moloko sent, what waits in the inbox, and 409s on demand."""

    sent: list[tuple[int, str]] = field(default_factory=list)
    inbox: list[telegram.Update] = field(default_factory=list)
    conflicts: int = 0

    def texts(self) -> list[str]:
        return [t for _, t in self.sent]


@pytest.fixture
def bot(monkeypatch: pytest.MonkeyPatch) -> Bot:
    b = Bot()

    async def get_me(token: str) -> str:
        return "moloko_test_bot"

    async def send_message(token: str, chat_id: int, text: str) -> None:
        b.sent.append((chat_id, text))

    async def get_updates(token: str, offset: int) -> list[telegram.Update]:
        if b.conflicts:
            b.conflicts -= 1
            raise telegram.TelegramError("Conflict: terminated by other getUpdates request", 409)
        return [u for u in b.inbox if u.update_id >= offset]

    monkeypatch.setattr(telegram, "get_me", get_me)
    monkeypatch.setattr(telegram, "send_message", send_message)
    monkeypatch.setattr(telegram, "get_updates", get_updates)
    return b


async def linked(app: FastAPI, bot: Bot) -> None:
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        resp = await client.put(
            "/api/v1/outreach/telegram",
            json={"token": "123:" + "a" * 30},
            headers=await csrf_headers(client),
        )
        code = resp.json()["telegram"]["link_code"]
    bot.inbox.append(telegram.Update(1, CHAT, f"/start {code}"))
    await poll(app)
    assert bot.sent == [(CHAT, "moloko 🐄 ✓")]


async def poll(app: FastAPI) -> int:
    handled = await telegram_chat.poll_telegram(
        app.state.db.sessionmaker, app.state.gateway, app.state.settings, app.state.chat_streams
    )
    await app.state.chat_streams.idle()
    return handled


async def messages(app: FastAPI) -> list[Message]:
    async with app.state.db.sessionmaker() as db:
        return list(
            (await db.execute(select(Message).order_by(Message.created_at, Message.id))).scalars()
        )


async def test_a_failed_answer_is_stored_and_told_and_the_batch_goes_on(
    app: FastAPI, owner: User, bot: Bot
) -> None:
    await linked(app, bot)
    bot.inbox += [
        telegram.Update(2, CHAT, "hi [[mock:error:rate_limited]]"),
        telegram.Update(3, CHAT, "still there?"),
    ]
    assert await poll(app) == 2
    failed, answered = bot.texts()[1:]
    assert "Could not answer" in failed
    assert answered == "Echo: still there?"
    rows = [(m.role, m.status, m.error_code) for m in await messages(app)]
    assert rows == [
        ("user", "completed", None),
        ("assistant", "failed", "provider_rate_limited"),
        ("user", "completed", None),
        ("assistant", "completed", None),
    ]


async def test_an_empty_answer_is_a_failure_not_a_success(
    app: FastAPI, owner: User, bot: Bot, monkeypatch: pytest.MonkeyPatch
) -> None:
    def silent(req: ChatRequest) -> ChatResult | None:
        return ChatResult(text="", usage=Usage(10, 0), model=req.model)

    monkeypatch.setattr(mock_provider, "_handlers", [silent])
    await linked(app, bot)
    bot.inbox.append(telegram.Update(2, CHAT, "say nothing"))
    await poll(app)
    assert "Could not answer" in bot.sent[-1][1]
    answer = (await messages(app))[-1]
    assert (answer.status, answer.error_code) == ("failed", "empty_answer")


async def test_telegram_waits_while_the_web_answers_the_same_chat(
    app: FastAPI, owner: User, bot: Bot
) -> None:
    await linked(app, bot)
    bot.inbox.append(telegram.Update(2, CHAT, "first"))
    await poll(app)
    web = (await messages(app))[-1]
    async with app.state.db.sessionmaker() as db:  # the web starts an answer in that chat
        row = await db.get(Message, web.id)
        assert row is not None
        row.status = "streaming"
        await db.commit()

    bot.inbox += [telegram.Update(3, CHAT, "second"), telegram.Update(4, CHAT, "third")]
    assert await poll(app) == 0
    assert bot.texts()[-1] == "Echo: first"  # nothing answered on top of the web's answer
    async with app.state.db.sessionmaker() as db:
        assert (await get_state(db, owner.id)).telegram_offset == 3  # not taken from Telegram
        row = await db.get(Message, web.id)
        assert row is not None
        row.status = "completed"
        await db.commit()

    assert await poll(app) == 2
    assert bot.texts()[-2:] == ["Echo: second", "Echo: third"]


async def test_a_worker_that_died_mid_answer_does_not_keep_the_chat_busy(
    app: FastAPI, owner: User, bot: Bot, monkeypatch: pytest.MonkeyPatch
) -> None:
    await linked(app, bot)
    worker: dict[str, Any] = {"settings": app.state.settings}
    await jobs.startup(worker)
    streams: ChatStreamManager = worker["chat_streams"]
    started, never = asyncio.Event(), asyncio.Event()

    async def hang(*_: Any) -> ChatResult | None:
        started.set()
        await never.wait()
        return None

    monkeypatch.setattr(streams, "_answer", hang)
    bot.inbox.append(telegram.Update(2, CHAT, "are you there?"))
    polling = asyncio.create_task(
        telegram_chat.poll_telegram(
            app.state.db.sessionmaker, app.state.gateway, app.state.settings, streams
        )
    )
    await started.wait()

    # The worker process dies: nothing it would have written on the way out is written.
    async def gone(*_: Any, **__: Any) -> None:
        return None

    monkeypatch.setattr(streams, "_finish", gone)
    polling.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await polling
    await jobs.shutdown(worker)
    cut = (await messages(app))[-1]
    assert (cut.role, cut.status) == ("assistant", "streaming")

    await jobs.startup(worker)  # Docker starts the worker again; the API keeps running
    try:
        row = (await messages(app))[-1]
        assert (row.id, row.status, row.error_code) == (cut.id, "failed", "interrupted")
        async with app.state.db.sessionmaker() as db:  # an open web chat is told
            told = (
                await db.execute(
                    select(AgentEvent).where(AgentEvent.type == "chat.message_completed")
                )
            ).scalars()
            assert any(e.payload["message"]["id"] == str(cut.id) for e in told)
        bot.inbox.append(telegram.Update(3, CHAT, "now?"))
        await telegram_chat.poll_telegram(
            app.state.db.sessionmaker,
            app.state.gateway,
            app.state.settings,
            worker["chat_streams"],
        )
        assert bot.texts()[-1] == "Echo: now?"
    finally:
        await jobs.shutdown(worker)


async def test_a_voice_note_is_read_as_one(monkeypatch: pytest.MonkeyPatch) -> None:
    async def call(token: str, method: str, payload: dict[str, object], seconds: float) -> object:
        return [{"update_id": 2, "message": {"chat": {"id": CHAT}, "voice": {"file_id": "f"}}}]

    monkeypatch.setattr(telegram, "_call", call)
    assert await telegram.get_updates("t", 0) == [telegram.Update(2, CHAT, "", "voice")]


async def test_voice_notes_and_photos_get_an_honest_answer(
    app: FastAPI, owner: User, bot: Bot
) -> None:
    await linked(app, bot)
    bot.inbox += [
        telegram.Update(2, CHAT, "", "voice"),
        telegram.Update(3, CHAT, "look", "photo"),
    ]
    await poll(app)
    voice, photo = bot.texts()[1:]
    assert voice == telegram_chat.VOICE_TEXT  # never silence, never a made-up answer
    assert photo == telegram_chat.PHOTO_TEXT
    assert await messages(app) == []


async def test_telegram_answers_teach_memory(
    app_factory: AppFactory, bot: Bot, monkeypatch: pytest.MonkeyPatch
) -> None:
    learned: list[ChatRequest] = []

    def model(req: ChatRequest) -> ChatResult | None:
        if req.system and req.system.startswith(LEARN_INSTRUCTIONS[:40]):
            learned.append(req)
            return ChatResult(text='{"changes": []}', usage=Usage(10, 2), model=req.model)
        return None

    monkeypatch.setattr(mock_provider, "_handlers", [model])
    app = await app_factory(memory_learn_enabled=True, memory_reflect_every_messages=1)
    await make_owner(app)
    await linked(app, bot)
    bot.inbox.append(telegram.Update(2, CHAT, "I moved to Almaty last week"))
    await poll(app)
    assert learned and "I moved to Almaty" in learned[-1].messages[0].content


def test_conflicts_count_once_per_streak() -> None:
    state, now = OutreachState(), datetime(2026, 12, 1, tzinfo=UTC)
    assert [note_telegram_conflict(state, now + timedelta(seconds=i)) for i in range(5)] == [
        False,
        False,
        True,
        False,
        False,
    ]
    assert telegram_conflict(state, now + timedelta(minutes=10))
    assert not telegram_conflict(state, now + timedelta(minutes=20))  # the other reader stopped
    assert not note_telegram_conflict(state, now + timedelta(minutes=30))  # a new streak


async def test_another_reader_of_the_bot_shows_in_settings(
    app: FastAPI, owner: User, bot: Bot, caplog: pytest.LogCaptureFixture
) -> None:
    await linked(app, bot)
    bot.conflicts = 5
    with caplog.at_level(logging.INFO, logger="moloko.outreach"):
        for _ in range(5):
            await poll(app)
    assert [r.getMessage() for r in caplog.records].count("telegram_bot_read_elsewhere") == 1
    async with logged_in_client(app) as client:
        tg: dict[str, Any] = (await client.get("/api/v1/outreach")).json()["telegram"]
        assert tg["conflict"] is True
        # A new token for the same bot (from @BotFather) clears it and keeps the chat linked.
        resp = await client.put(
            "/api/v1/outreach/telegram",
            json={"token": "123:" + "b" * 30},
            headers=await csrf_headers(client),
        )
        tg = resp.json()["telegram"]
        assert tg["conflict"] is False and tg["linked"] and tg["link_code"] is None
