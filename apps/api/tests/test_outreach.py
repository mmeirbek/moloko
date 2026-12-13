"""Sprint 14: moloko writes first — timing rules, heartbeat (write or stay silent), digest,
delivery (chat + push event), Telegram linking and replies."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy import select

from app.events import outbox
from app.models import AgentEvent, User
from app.models.chat import Message
from app.models.event import OutboxItem
from app.models.usage import UsageRecord
from app.outreach import engine, telegram, telegram_chat
from app.outreach.engine import DIGEST_INSTRUCTIONS, HEARTBEAT_INSTRUCTIONS, parse_decision
from app.outreach.settings import (
    OutreachSettings,
    OutreachState,
    check_due,
    digest_due,
    get_state,
    in_quiet_hours,
)
from app.providers import mock_provider
from app.providers.base import ChatRequest, ChatResult, Usage
from tests.conftest import add_mock_model, csrf_headers, logged_in_client, make_settings
from tests.test_memory import remember

NOON = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


class Brain:
    """Mock model: answers heartbeats with ``self.decision`` and digests with a fixed text."""

    def __init__(self) -> None:
        self.decision: dict[str, Any] = {"send": False}
        self.heartbeats: list[ChatRequest] = []
        self.digests: list[ChatRequest] = []

    def __call__(self, req: ChatRequest) -> ChatResult | None:
        system = req.system or ""
        if "decide whether to write to the owner first" in system:
            self.heartbeats.append(req)
            return ChatResult(text=json.dumps(self.decision), usage=Usage(100, 10), model=req.model)
        if "short morning digest" in system:
            self.digests.append(req)
            return ChatResult(
                text="Good morning! Nothing urgent.", usage=Usage(100, 10), model=req.model
            )
        return None


@pytest.fixture
def brain(monkeypatch: pytest.MonkeyPatch) -> Brain:
    b = Brain()
    monkeypatch.setattr(mock_provider, "_handlers", [b])
    return b


def test_timing_rules() -> None:
    s = OutreachSettings(
        enabled=True, timezone="Asia/Almaty", quiet_start="22:00", quiet_end="08:00"
    )
    night = datetime(2026, 12, 1, 18, 30, tzinfo=UTC)  # 23:30 in Almaty
    assert in_quiet_hours(s, night) and not in_quiet_hours(s, NOON - timedelta(hours=5))
    state = OutreachState()
    morning = datetime(2026, 12, 1, 4, 0, tzinfo=UTC)  # 09:00 Almaty
    assert check_due(s, state, morning) and not check_due(s, state, night)
    state.last_check_at = morning
    assert not check_due(s, state, morning + timedelta(minutes=30))
    assert check_due(s, state, morning + timedelta(minutes=61))
    state.sent_date, state.sent_count = date(2026, 12, 1), 3
    assert not check_due(s, state, morning + timedelta(hours=2))  # daily cap
    paused = s.model_copy(update={"pause_until": date(2026, 12, 1)})
    assert not check_due(paused, OutreachState(), morning)
    assert not check_due(s.model_copy(update={"enabled": False}), OutreachState(), morning)

    d = s.model_copy(update={"digest_enabled": True, "digest_time": "08:30"})
    assert not digest_due(d, OutreachState(), datetime(2026, 12, 1, 3, 0, tzinfo=UTC))  # 08:00
    assert digest_due(d, OutreachState(), morning)  # 09:00
    assert not digest_due(d, OutreachState(digest_date=date(2026, 12, 1)), morning)
    assert not digest_due(d, OutreachState(), datetime(2026, 12, 1, 9, 0, tzinfo=UTC))  # 14:00
    # "Don't write today" and quiet hours silence the digest too.
    paused_today = d.model_copy(update={"pause_until": date(2026, 12, 1)})
    assert not digest_due(paused_today, OutreachState(), morning)
    late_quiet = d.model_copy(update={"quiet_start": "08:00", "quiet_end": "10:00"})
    assert not digest_due(late_quiet, OutreachState(), morning)

    with pytest.raises(ValueError):
        OutreachSettings(timezone="Mars/Base")
    with pytest.raises(ValueError):
        OutreachSettings(quiet_start="25:00")


def test_prompts_are_told_apart() -> None:
    assert "short morning digest" in DIGEST_INSTRUCTIONS
    assert "decide whether to write to the owner first" in HEARTBEAT_INSTRUCTIONS


def test_parse_decision() -> None:
    assert parse_decision('{"send": false}') is None
    assert parse_decision("nope") is None
    assert parse_decision('{"send": "yes", "message": "x"}') is None
    assert parse_decision('ok {"send": true, "message": " How did it go? "}') == "How did it go?"


async def enable(client: Any, **extra: Any) -> dict[str, Any]:
    body = {"enabled": True, "quiet_start": "00:00", "quiet_end": "00:00", **extra}
    resp = await client.put(
        "/api/v1/outreach/settings", json=body, headers=await csrf_headers(client)
    )
    assert resp.status_code == 200, resp.text
    return dict(resp.json())


async def test_heartbeat_silent_then_writes_into_its_chat(
    app: FastAPI, owner: User, brain: Brain
) -> None:
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        await remember(client, title="Interview", content="Job interview on 2026-12-02 at 10:00.")
        out = await enable(client)
        assert out["settings"]["enabled"] and out["sent_today"] == 0

        resp = await client.post("/api/v1/outreach/check-now", headers=await csrf_headers(client))
        assert resp.json() == {"sent": False, "message": None}
        sent = brain.heartbeats[-1].messages[0].content
        assert "<memory" in sent and "Job interview" in sent  # memory/context.py's fence

        brain.decision = {"send": True, "message": "Tomorrow is the interview — want a quick mock?"}
        resp = await client.post("/api/v1/outreach/check-now", headers=await csrf_headers(client))
        assert resp.json()["sent"] is True
        out = (await client.get("/api/v1/outreach")).json()
        assert out["sent_today"] == 1 and out["conversation_id"]

        # The next check sees what moloko said, so it does not repeat itself.
        await client.post("/api/v1/outreach/check-now", headers=await csrf_headers(client))
        assert "<recent_from_moloko" in brain.heartbeats[-1].messages[0].content

    async with app.state.db.sessionmaker() as db:
        msgs = (
            (await db.execute(select(Message).where(Message.role == "assistant"))).scalars().all()
        )
        assert [m.content for m in msgs][:1] == ["Tomorrow is the interview — want a quick mock?"]
        events = (
            (await db.execute(select(AgentEvent).where(AgentEvent.type == "moloko.reached_out")))
            .scalars()
            .all()
        )
        assert len(events) == 2 and events[0].payload["kind"] == "heartbeat"
        kinds = (await db.execute(select(UsageRecord.source))).scalars().all()
        assert kinds.count("outreach") == 3


async def test_worker_respects_the_switches_and_writes_one_digest(
    app: FastAPI, owner: User, brain: Brain
) -> None:
    sessionmaker, gateway, settings = (
        app.state.db.sessionmaker,
        app.state.gateway,
        app.state.settings,
    )
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        defaults = OutreachSettings()
        assert defaults.enabled and defaults.digest_enabled  # on from the start (2026-12-03)
        await enable(client, enabled=False)
        assert await engine.run_due(sessionmaker, gateway, settings) == 0  # the owner's off switch
        assert brain.heartbeats == [] and brain.digests == []
        await enable(client, digest_enabled=True, digest_time="00:00", daily_cap=0)
    # A cap of 0 means no heartbeats; the digest still comes, once a day.
    now = datetime(2026, 12, 1, 0, 30, tzinfo=UTC)  # 30 minutes after digest_time (UTC)
    assert await engine.digest(sessionmaker, gateway, settings, owner.id, now=now)
    assert await engine.digest(sessionmaker, gateway, settings, owner.id, now=now) is None
    assert await engine.heartbeat(sessionmaker, gateway, settings, owner.id, now=now) is None
    assert len(brain.digests) == 1 and brain.heartbeats == []


async def test_telegram_link_and_reply(
    app: FastAPI, owner: User, brain: Brain, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: list[tuple[int, str]] = []
    inbox: list[telegram.Update] = []

    async def get_me(token: str) -> str:
        if token.startswith("bad"):
            raise telegram.TelegramError("Unauthorized")
        return "moloko_test_bot"

    async def send_message(token: str, chat_id: int, text: str) -> None:
        sent.append((chat_id, text))

    async def get_updates(token: str, offset: int) -> list[telegram.Update]:
        out = [u for u in inbox if u.update_id >= offset]
        return out

    monkeypatch.setattr(telegram, "get_me", get_me)
    monkeypatch.setattr(telegram, "send_message", send_message)
    monkeypatch.setattr(telegram, "get_updates", get_updates)
    sessionmaker, gateway, settings = (
        app.state.db.sessionmaker,
        app.state.gateway,
        app.state.settings,
    )

    async with logged_in_client(app) as client:
        await add_mock_model(client)
        bad = await client.put(
            "/api/v1/outreach/telegram",
            json={"token": "bad" + "x" * 30},
            headers=await csrf_headers(client),
        )
        assert bad.status_code == 422
        resp = await client.put(
            "/api/v1/outreach/telegram",
            json={"token": "123:" + "a" * 30},
            headers=await csrf_headers(client),
        )
        tg = resp.json()["telegram"]
        assert tg["connected"] and tg["bot"] == "moloko_test_bot" and not tg["linked"]
        code = tg["link_code"]

        # A stranger's message and a wrong code do nothing; the right code links the chat.
        inbox += [telegram.Update(1, 999, "hi"), telegram.Update(2, 555, f"/start {code}")]
        await telegram_chat.poll_telegram(sessionmaker, gateway, settings, app.state.chat_streams)
        assert sent == [(555, "moloko 🐄 ✓")]
        out = (await client.get("/api/v1/outreach")).json()
        assert out["telegram"]["linked"] and out["telegram"]["link_code"] is None
        assert out["settings"]["telegram"] is True  # linking turns delivery there on

        # The owner writes; the answer comes back to Telegram and lives in the moloko chat,
        # with what memory it used, like a web chat answer.
        fact = (await remember(client, title="Tea", content="Likes green tea")).json()
        inbox += [telegram.Update(3, 555, "what's up"), telegram.Update(4, 999, "intruder")]
        await telegram_chat.poll_telegram(sessionmaker, gateway, settings, app.state.chat_streams)
        assert sent[-1] == (555, "Echo: what's up") and len(sent) == 2
        async with sessionmaker() as db:
            used = (
                await db.execute(select(Message.memory_used).where(Message.content == sent[-1][1]))
            ).scalar_one()
        assert used is not None and used["facts"] == [{"id": fact["id"], "n": 1}]

        # moloko's own messages go to Telegram too when the owner wants that.
        await enable(client, telegram=True)
        brain.decision = {"send": True, "message": "Ping!"}
        await client.post("/api/v1/outreach/check-now", headers=await csrf_headers(client))
        assert sent[-1] != (555, "Ping!")  # queued in the outbox, sent by the worker's relay
        senders: dict[str, Any] = {"telegram": engine.telegram_sender}
        assert await outbox.relay(sessionmaker, settings, senders) == 1
        assert sent[-1] == (555, "Ping!")
        assert await outbox.relay(sessionmaker, settings, senders) == 0  # once

    async with sessionmaker() as db:
        state = await get_state(db, owner.id)
        assert state.telegram_offset == 5
        texts = (
            (await db.execute(select(Message.content).order_by(Message.created_at))).scalars().all()
        )
        assert "what's up" in texts and "intruder" not in texts


async def test_backup_and_disk_alerts_reach_the_owner_once_a_day(
    app: FastAPI, owner: User, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import os

    from app.outreach.alerts import check_storage

    full = os.statvfs_result((4096, 4096, 1000, 50, 50, 0, 0, 0, 0, 255))  # 5 % free
    monkeypatch.setattr(os, "statvfs", lambda _path: full)
    backups = tmp_path / "backups"
    backups.mkdir()
    (backups / "status.json").write_text('{"ok": false, "at": "2026-12-01T03:00:00Z"}')
    settings = make_settings(backup_dir=str(backups), workspace_root=str(tmp_path))
    sm = app.state.db.sessionmaker
    told = await check_storage(sm, settings)
    assert set(told) == {"last_backup_failed", "backup_too_old", "low_disk"}
    assert await check_storage(sm, settings) == []  # not again the same day

    async with sm() as db:
        events = (
            (await db.execute(select(AgentEvent).where(AgentEvent.type == "moloko.reached_out")))
            .scalars()
            .all()
        )
        assert sorted(e.payload["kind"] for e in events) == [
            "alert_backup_too_old",
            "alert_last_backup_failed",
            "alert_low_disk",
        ]
        pushes = (await db.execute(select(OutboxItem.channel))).scalars().all()
        assert pushes.count("push") == 3  # each one also goes out as a notification

    (backups / "status.json").write_text(f'{{"ok": true, "at": "{datetime.now(UTC).isoformat()}"}}')
    monkeypatch.undo()
    assert await check_storage(sm, settings) == []  # all fine now: nothing to say
