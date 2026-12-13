"""An agent's model call that never answers is billed all the same (honest money): stopped,
paused, out of time or timed out at the provider, it goes to the ledger as an estimate of
its worst case (the prompt and a whole max_tokens answer)."""

from __future__ import annotations

import asyncio
import uuid
from typing import Any

from fastapi import FastAPI
from sqlalchemy import select, update

from app.models import AgentRun, Task, User
from app.models.usage import UsageRecord
from app.providers.base import ChatRequest, ChatResult
from tests.conftest import (
    RecordingQueue,
    add_mock_model,
    create_agent,
    csrf_headers,
    executor_for,
    logged_in_client,
    run_agent,
)


class HangingGateway:
    """Wraps the real gateway; complete() never answers. ``called`` is set once it is asked."""

    def __init__(self, inner: Any) -> None:
        self.inner = inner
        self.called = asyncio.Event()

    async def resolve(self, *a: Any, **k: Any) -> Any:
        return await self.inner.resolve(*a, **k)

    async def complete(self, target: Any, req: ChatRequest) -> ChatResult:
        self.called.set()
        await asyncio.Event().wait()
        raise AssertionError("unreachable")


async def _ledger(app: FastAPI) -> list[UsageRecord]:
    async with app.state.db.sessionmaker() as db:
        return list((await db.execute(select(UsageRecord))).scalars())


async def _start(app: FastAPI, prompt: str = "") -> tuple[str, str]:
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        agent = await create_agent(client)
        started = (await run_agent(client, agent["id"], "Work", prompt)).json()
    return agent["id"], started["task"]["id"]


async def test_a_cancelled_call_is_counted_as_an_estimate(
    app: FastAPI, owner: User, queue: RecordingQueue
) -> None:
    _, task_id = await _start(app)
    executor = executor_for(app)
    executor.gateway = HangingGateway(app.state.gateway)
    running = asyncio.create_task(executor.execute(uuid.UUID(task_id)))
    await executor.gateway.called.wait()
    async with logged_in_client(app) as client:
        resp = await client.post(
            f"/api/v1/tasks/{task_id}/cancel", headers=await csrf_headers(client)
        )
        assert resp.status_code == 200
    await running
    [row] = await _ledger(app)
    assert row.cost_basis == "estimate" and row.task_id == uuid.UUID(task_id)
    assert row.output_tokens == app.state.settings.agent_max_output_tokens
    assert row.input_tokens > 0


async def test_a_call_cut_by_the_run_time_limit_is_counted(
    app: FastAPI, owner: User, queue: RecordingQueue
) -> None:
    _, task_id = await _start(app)
    async with app.state.db.sessionmaker() as db:
        await db.execute(
            update(AgentRun)
            .where(AgentRun.task_id == uuid.UUID(task_id))
            .values(state={"elapsed_seconds": app.state.settings.run_timeout_seconds - 0.3})
        )
        await db.commit()
    executor = executor_for(app)
    executor.gateway = HangingGateway(app.state.gateway)
    await executor.execute(uuid.UUID(task_id))
    async with app.state.db.sessionmaker() as db:
        task = await db.get(Task, uuid.UUID(task_id))
    assert task is not None and task.error_code == "run_timeout"
    assert [r.cost_basis for r in await _ledger(app)] == ["estimate"]


async def test_a_provider_timeout_is_counted_once_and_not_asked_again(
    app: FastAPI, owner: User, queue: RecordingQueue
) -> None:
    _, task_id = await _start(app, "[[mock:error:timeout]]")
    await executor_for(app).execute(uuid.UUID(task_id))
    async with app.state.db.sessionmaker() as db:
        task = await db.get(Task, uuid.UUID(task_id))
    assert task is not None and task.error_code == "provider_timeout"
    assert [r.cost_basis for r in await _ledger(app)] == ["estimate"]
