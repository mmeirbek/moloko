"""Sprint 18: no code before the owner approves a coding plan (unless the gate is off)."""

from __future__ import annotations

from typing import Any

import httpx
from fastapi import FastAPI
from sqlalchemy import select

from app.models import AgentEvent, Task, User
from tests.conftest import RecordingQueue, add_mock_model, csrf_headers, drain, logged_in_client
from tests.test_orchestrator import start_run


async def task_of(client: httpx.AsyncClient, task_id: str) -> dict[str, Any]:
    resp = await client.get(f"/api/v1/tasks/{task_id}")
    assert resp.status_code == 200, resp.text
    return dict(resp.json()["task"])


async def parts(app: FastAPI) -> list[Task]:
    async with app.state.db.sessionmaker() as db:
        rows = await db.execute(select(Task).where(Task.parent_task_id.is_not(None)))
        return [t for t in rows.scalars() if t.task_type == "subtask"]


async def test_a_coding_plan_waits_for_approval(
    app: FastAPI, owner: User, queue: RecordingQueue
) -> None:
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        started = await start_run(client, "Login form", "[[mock:plan:2]] [[mock:spec]]")
        task_id = started["task"]["id"]
        await drain(app, queue)
        task = await task_of(client, task_id)
        assert (task["status"], task["status_reason"]) == ("waiting", "plan_approval")
        assert await parts(app) == []  # nothing is built before the owner says yes

        # Not waiting tasks cannot be decided twice; only the owner's own.
        resp = await client.post(
            f"/api/v1/tasks/{task_id}/plan/reject",
            json={"feedback": "Use the existing auth module"},
            headers=await csrf_headers(client),
        )
        assert resp.status_code == 200, resp.text
        await drain(app, queue)
        task = await task_of(client, task_id)
        assert task["status_reason"] == "plan_approval"  # planned again, waits again
        assert await parts(app) == []

        resp = await client.post(
            f"/api/v1/tasks/{task_id}/plan/approve", headers=await csrf_headers(client)
        )
        assert resp.status_code == 200, resp.text
        again = await client.post(
            f"/api/v1/tasks/{task_id}/plan/approve", headers=await csrf_headers(client)
        )
        assert again.status_code == 409
        await drain(app, queue)
        assert len(await parts(app)) == 2
        assert (await task_of(client, task_id))["status"] == "completed"

    async with app.state.db.sessionmaker() as db:
        types = (await db.execute(select(AgentEvent.type))).scalars().all()
    assert types.count("plan.approval_required") == 2 and types.count("plan.decided") == 2


async def test_gate_off_or_no_spec_runs_at_once(
    app: FastAPI, owner: User, queue: RecordingQueue
) -> None:
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        started = await start_run(client, "Market report", "[[mock:plan:2]]")  # no spec
        await drain(app, queue)
        assert (await task_of(client, started["task"]["id"]))["status"] == "completed"

        resp = await client.put(
            "/api/v1/coding/spec-gate", json={"enabled": False}, headers=await csrf_headers(client)
        )
        assert resp.json() == {"enabled": False, "available": True}
        started = await start_run(client, "Login form", "[[mock:plan:2]] [[mock:spec]]")
        await drain(app, queue)
        assert (await task_of(client, started["task"]["id"]))["status"] == "completed"
