"""Sprint 22: every model call of a run is a turn; a worker killed mid-turn resumes cleanly."""

from __future__ import annotations

import asyncio
import uuid
from decimal import Decimal
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy import func, select, update

from app.models import AgentTurn, Task, ToolCall, UsageRecord, User
from app.providers import mock_provider
from app.providers.base import ChatRequest, ChatResult
from app.providers.base import ToolCall as ModelToolCall
from app.workers.recovery import recover
from tests.conftest import (
    RecordingQueue,
    add_mock_model,
    create_agent,
    executor_for,
    logged_in_client,
    run_agent,
)


def tool_then_answer(req: ChatRequest) -> ChatResult | None:
    """First call asks for a tool; once its result is in the conversation, answer."""
    if any(m.role == "tool" for m in req.messages):
        return ChatResult(text="all done")
    return ChatResult(text="looking", tool_calls=(ModelToolCall("c1", "noop", {}),))


async def turns_of(app: FastAPI, task_id: str) -> list[AgentTurn]:
    async with app.state.db.sessionmaker() as db:
        task = await db.get(Task, uuid.UUID(task_id))
        assert task is not None
        rows = await db.execute(
            select(AgentTurn).where(AgentTurn.run_id == task.run_id).order_by(AgentTurn.ordinal)
        )
        return list(rows.scalars())


async def test_each_model_call_is_a_turn(
    app: FastAPI, owner: User, queue: RecordingQueue, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(mock_provider, "_handlers", [tool_then_answer])
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        agent = await create_agent(client)
        task_id = (await run_agent(client, agent["id"], "Two turns")).json()["task"]["id"]
        await executor_for(app).execute(uuid.UUID(task_id))
        body = (await client.get(f"/api/v1/tasks/{task_id}/turns")).json()
    assert [(t["ordinal"], t["status"], t["step"], t["kind"]) for t in body] == [
        (1, "completed", 1, "model"),
        (2, "completed", 2, "model"),
    ]
    first, second = body
    assert first["input"][0]["role"] == "user" and "Two turns" in first["input"][0]["text"]
    assert [c["name"] for c in first["tool_calls"]] == ["noop"]
    # The second turn answered the tool's result, and nothing else.
    assert [m["role"] for m in second["input"]] == ["tool"]
    assert second["output"] == "all done" and second["tool_calls"] == []


class WorkerKilled(BaseException):
    """Stands in for SIGKILL: nothing in the runtime catches it, nothing is cleaned up."""


class DiesOnSecondCall:
    def __init__(self, inner: Any) -> None:
        self.inner = inner
        self.calls = 0

    async def resolve(self, *a: Any, **k: Any) -> Any:
        return await self.inner.resolve(*a, **k)

    async def complete(self, target: Any, req: ChatRequest) -> ChatResult:
        self.calls += 1
        if self.calls == 2:
            raise WorkerKilled
        result: ChatResult = await self.inner.complete(target, req)
        return result


async def test_worker_killed_mid_turn_resumes_without_repeating(
    app: FastAPI, owner: User, queue: RecordingQueue, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(mock_provider, "_handlers", [tool_then_answer])
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        agent = await create_agent(client)
        task_id = (await run_agent(client, agent["id"], "Survive")).json()["task"]["id"]
    dying = executor_for(app)
    dying.gateway = DiesOnSecondCall(app.state.gateway)
    with pytest.raises(WorkerKilled):
        await dying.execute(uuid.UUID(task_id))
    # The worker is gone mid-turn: the task still says running, turn 2 is open.
    assert [(t.ordinal, t.status) for t in await turns_of(app, task_id)] == [
        (1, "completed"),
        (2, "running"),
    ]

    fresh_queue = RecordingQueue()
    stats = await recover(app.state.db.sessionmaker, fresh_queue)
    assert stats["resumed"] == 1 and fresh_queue.enqueued == [uuid.UUID(task_id)]
    assert [t.status for t in await turns_of(app, task_id)] == ["completed", "interrupted"]

    # The restarted worker picks it up; a duplicate job for the same task is a no-op.
    executor = executor_for(app)
    await asyncio.gather(executor.execute(uuid.UUID(task_id)), executor.execute(uuid.UUID(task_id)))
    turns = await turns_of(app, task_id)
    assert [(t.ordinal, t.status, t.step) for t in turns] == [
        (1, "completed", 1),
        (2, "interrupted", None),
        (3, "completed", 2),
    ]
    assert turns[1].error_code == "restarted"
    async with app.state.db.sessionmaker() as db:
        task = await db.get(Task, uuid.UUID(task_id))
        assert task is not None and task.status == "completed" and task.result == "all done"
        calls = (
            await db.execute(
                select(func.count()).select_from(ToolCall).where(ToolCall.run_id == task.run_id)
            )
        ).scalar_one()
    assert calls == 1  # the tool of turn 1 ran once, before and after the restart


async def test_failed_run_closes_its_turn_as_failed(
    app: FastAPI, owner: User, queue: RecordingQueue
) -> None:
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        agent = await create_agent(client)
        resp = await run_agent(client, agent["id"], "Breaks", "[[mock:error:auth_failed]]")
        task_id = resp.json()["task"]["id"]
        await executor_for(app).execute(uuid.UUID(task_id))
    turns = await turns_of(app, task_id)
    assert [(t.status, t.error_code) for t in turns] == [("failed", "provider_auth_failed")]


async def test_task_cost_follows_the_usage_ledger(
    app: FastAPI, owner: User, queue: RecordingQueue, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The ledger is the one record of spend: when ``reprice-usage`` prices a run's calls
    afterwards, the task shows that price."""
    monkeypatch.setattr(mock_provider, "_handlers", [tool_then_answer])
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        agent = await create_agent(client)
        task_id = (await run_agent(client, agent["id"], "Two turns")).json()["task"]["id"]
        await executor_for(app).execute(uuid.UUID(task_id))
        async with app.state.db.sessionmaker() as db:
            task = await db.get(Task, uuid.UUID(task_id))
            assert task is not None
            await db.execute(
                update(UsageRecord)
                .where(UsageRecord.run_id == task.run_id)
                .values(cost_usd=Decimal("0.21"), cost_basis="backfill")
            )
            await db.commit()
        body = (await client.get(f"/api/v1/tasks/{task_id}/cost")).json()
    assert Decimal(body["cost_usd"]) == Decimal("0.42")
