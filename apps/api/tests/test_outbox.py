"""Sprint 22: the outbox — notices written with their event, delivered at least once, once."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import FastAPI
from sqlalchemy import select, update

from app.events import bus, outbox
from app.models import AgentEvent, OutboxItem, User


async def approval(app: FastAPI, user: User, approval_id: str, *, commit: bool = True) -> None:
    async with app.state.db.sessionmaker() as db:
        await bus.emit(
            db,
            user_id=user.id,
            type="approval.required",
            payload={"approval": {"id": approval_id, "summary": "Delete x"}},
        )
        if commit:
            await bus.commit(db)
        else:
            await db.rollback()


async def items(app: FastAPI) -> list[OutboxItem]:
    async with app.state.db.sessionmaker() as db:
        return list(
            (await db.execute(select(OutboxItem).order_by(OutboxItem.created_at))).scalars()
        )


class Channel:
    """A fake channel: records what it delivered; fails while ``failing`` is set."""

    def __init__(self) -> None:
        self.delivered: list[str] = []
        self.failing = False
        self.gate: asyncio.Event | None = None
        self.entered = asyncio.Event()

    async def __call__(
        self, db: Any, settings: Any, item: OutboxItem, event: AgentEvent
    ) -> outbox.Outcome:
        self.entered.set()
        if self.gate is not None:
            await self.gate.wait()
        if self.failing:
            raise outbox.DeliveryFailed("push service said 503")
        self.delivered.append(item.dedupe_key)
        return "sent"


def relay(app: FastAPI, channel: Channel) -> Any:
    return outbox.relay(app.state.db.sessionmaker, app.state.settings, {"push": channel})


async def make_due(app: FastAPI) -> None:
    async with app.state.db.sessionmaker() as db:
        await db.execute(update(OutboxItem).values(available_at=datetime.now(UTC)))
        await db.commit()


async def test_written_with_the_event_and_only_once_per_notice(app: FastAPI, owner: User) -> None:
    await approval(app, owner, "a0", commit=False)
    assert await items(app) == []  # rolled back: nothing to announce
    await approval(app, owner, "a1")
    await approval(app, owner, "a1")  # the same approval announced twice
    async with app.state.db.sessionmaker() as db:
        await bus.emit(db, user_id=owner.id, type="agent.status_changed", payload={})
        await bus.commit(db)
    [row] = await items(app)
    assert (row.channel, row.dedupe_key, row.status) == ("push", "approval:a1", "pending")


async def test_a_failed_delivery_is_retried_later_then_given_up(app: FastAPI, owner: User) -> None:
    channel = Channel()
    channel.failing = True
    await approval(app, owner, "a1")
    assert await relay(app, channel) == 0
    [row] = await items(app)
    assert (row.status, row.attempts, row.last_error) == ("pending", 1, "push service said 503")
    assert row.available_at > datetime.now(UTC)  # backoff
    assert await relay(app, channel) == 0 and (await items(app))[0].attempts == 1  # not due yet

    channel.failing = False
    await make_due(app)
    assert await relay(app, channel) == 1
    [row] = await items(app)
    assert (row.status, row.attempts, row.last_error) == ("sent", 2, None)
    assert channel.delivered == ["approval:a1"]
    assert await relay(app, channel) == 0  # never twice

    channel.failing = True
    await approval(app, owner, "a2")
    for _ in range(app.state.settings.outbox_max_attempts):
        await make_due(app)
        await relay(app, channel)
    last = (await items(app))[-1]
    tries = app.state.settings.outbox_max_attempts
    assert (last.dedupe_key, last.status, last.attempts) == ("approval:a2", "failed", tries)


async def test_a_relay_that_died_mid_delivery_is_taken_over(app: FastAPI, owner: User) -> None:
    channel = Channel()
    await approval(app, owner, "a1")
    [(item_id, dead_lease)] = await outbox._claim(
        app.state.db.sessionmaker, app.state.settings
    )  # then it died
    assert await relay(app, channel) == 0  # its lease still holds
    async with app.state.db.sessionmaker() as db:
        past = datetime.now(UTC) - timedelta(seconds=1)
        await db.execute(update(OutboxItem).values(leased_until=past))
        await db.commit()
    assert await relay(app, channel) == 1  # at least once
    # The dead relay wakes up late: its lease is gone, it changes nothing.
    sessionmaker, settings = app.state.db.sessionmaker, app.state.settings
    assert not await outbox._deliver_one(
        sessionmaker, settings, {"push": channel}, item_id, dead_lease
    )
    [row] = await items(app)
    assert (row.status, channel.delivered) == ("sent", ["approval:a1"])


async def test_two_relays_at_once_deliver_each_notice_once(app: FastAPI, owner: User) -> None:
    channel = Channel()
    channel.gate = asyncio.Event()
    for i in range(3):
        await approval(app, owner, f"a{i}")
    first = asyncio.create_task(relay(app, channel))
    await channel.entered.wait()  # the first relay holds all three and is sending
    assert await relay(app, channel) == 0
    channel.gate.set()
    assert await first == 3
    assert sorted(channel.delivered) == ["approval:a0", "approval:a1", "approval:a2"]


async def test_settled_rows_are_pruned_after_a_week(app: FastAPI, owner: User) -> None:
    await approval(app, owner, "a1")
    await approval(app, owner, "a2")
    await relay(app, Channel())
    await approval(app, owner, "a3")  # still pending: kept
    async with app.state.db.sessionmaker() as db:
        assert (
            await outbox.prune(db, app.state.settings, datetime.now(UTC) + timedelta(days=8)) == 2
        )
        await db.commit()
    assert [r.dedupe_key for r in await items(app)] == ["approval:a3"]
