"""The monthly limit holds under parallel calls: an agent's call is reserved in the ledger at
its worst case before it is made (under the owner's budget lock), so a call running elsewhere
counts at once; its real cost replaces the reservation."""

from __future__ import annotations

import asyncio
import uuid
from decimal import Decimal
from typing import Any

import httpx
from fastapi import FastAPI
from sqlalchemy import select

from app.models import Task, User
from app.models.event import AgentEvent
from app.models.usage import UsageRecord
from app.services.usage import Budget, check_budget, set_budget
from tests.conftest import (
    RecordingQueue,
    add_mock_model,
    create_agent,
    csrf_headers,
    executor_for,
    logged_in_client,
    run_agent,
)
from tests.test_agent_cut_off_calls import HangingGateway


async def _priced_agents(client: httpx.AsyncClient, limit: str) -> list[dict[str, Any]]:
    """Two agents on the mock model at $40 per million output tokens: one call's worst case
    (a whole 16k-token answer) is about $0.64."""
    model = await add_mock_model(client)
    h = await csrf_headers(client)
    resp = await client.patch(
        f"/api/v1/models/{model['id']}",
        json={"input_price_per_mtok": "1", "output_price_per_mtok": "40"},
        headers=h,
    )
    assert resp.status_code == 200, resp.text
    resp = await client.put(
        "/api/v1/costs/budget", json={"monthly_limit_usd": limit, "hard_stop": True}, headers=h
    )
    assert resp.status_code == 200, resp.text
    return [await create_agent(client, name="One"), await create_agent(client, name="Two")]


async def _task(app: FastAPI, task_id: str) -> Task:
    async with app.state.db.sessionmaker() as db:
        task = await db.get(Task, uuid.UUID(task_id))
        assert task is not None
        return task


async def test_a_call_in_flight_counts_against_the_limit(
    app: FastAPI, owner: User, queue: RecordingQueue
) -> None:
    async with logged_in_client(app) as client:
        one, two = await _priced_agents(client, "1")
        first = (await run_agent(client, one["id"], "First")).json()["task"]["id"]
        second = (await run_agent(client, two["id"], "Second")).json()["task"]["id"]
    hanging = executor_for(app)
    hanging.gateway = HangingGateway(app.state.gateway)
    running = asyncio.create_task(hanging.execute(uuid.UUID(first)))
    await hanging.gateway.called.wait()  # the first call is in flight, its cost unknown yet

    await executor_for(app).execute(uuid.UUID(second))
    assert (await _task(app, second)).error_code == "budget_exceeded"
    running.cancel()
    await asyncio.gather(running, return_exceptions=True)


async def test_the_real_cost_replaces_the_reservation(
    app: FastAPI, owner: User, queue: RecordingQueue
) -> None:
    async with logged_in_client(app) as client:
        one, _ = await _priced_agents(client, "10")
        task_id = (await run_agent(client, one["id"], "Work")).json()["task"]["id"]
    await executor_for(app).execute(uuid.UUID(task_id))
    assert (await _task(app, task_id)).status == "completed"
    async with app.state.db.sessionmaker() as db:
        rows = list((await db.execute(select(UsageRecord))).scalars())
    assert [r.cost_basis for r in rows] == ["live"]
    assert rows[0].cost_usd is not None and rows[0].cost_usd < Decimal("0.01")


async def test_parallel_first_alerts_of_the_month_do_not_collide(app: FastAPI, owner: User) -> None:
    async with app.state.db.sessionmaker() as db:
        await set_budget(db, owner.id, Budget(monthly_limit_usd=Decimal(1), hard_stop=False))
        db.add(
            UsageRecord(
                user_id=owner.id,
                source="chat",
                provider_kind="mock",
                model="mock-fast",
                cost_usd=Decimal("0.9"),
            )
        )
        await db.commit()

    async def check() -> None:
        async with app.state.db.sessionmaker() as db:
            await check_budget(db, owner.id)
            await db.commit()

    results = await asyncio.gather(*(check() for _ in range(4)), return_exceptions=True)
    assert [r for r in results if r is not None] == []
    async with app.state.db.sessionmaker() as db:
        alerts = (
            await db.execute(select(AgentEvent).where(AgentEvent.type == "budget.warning"))
        ).scalars()
        assert [a.payload["percent"] for a in alerts] == [80]
