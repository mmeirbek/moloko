"""Tasks wait in line for a busy agent (owner's decision 2026-11-03, app/agents/waiting.py)."""

from __future__ import annotations

import uuid

from fastapi import FastAPI
from sqlalchemy import select

from app.models import AgentEvent, Message, Task, User
from tests.conftest import (
    RecordingQueue,
    add_mock_model,
    create_agent,
    csrf_headers,
    drain,
    logged_in_client,
    run_agent,
)


async def task_of(app: FastAPI, task_id: str) -> Task:
    async with app.state.db.sessionmaker() as db:
        task = await db.get(Task, uuid.UUID(task_id))
        assert task is not None
        return task


async def test_tasks_for_a_busy_agent_wait_in_line_and_start_in_order(
    app: FastAPI, owner: User, queue: RecordingQueue
) -> None:
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        agent = await create_agent(client, name="Writer")
        ids = []
        for title in ("One", "Two", "Three"):
            resp = await run_agent(client, agent["id"], title)
            assert resp.status_code == 200, resp.text
            ids.append(resp.json()["task"]["id"])
        waiting_ones = [await task_of(app, i) for i in ids[1:]]
        assert [(t.status, t.status_reason) for t in waiting_ones] == [
            ("created", "waiting_for_agent"),
            ("created", "waiting_for_agent"),
        ]
        await drain(app, queue)
    done = [await task_of(app, i) for i in ids]
    assert [t.status for t in done] == ["completed", "completed", "completed"]
    started = [t.started_at for t in done if t.started_at is not None]
    assert len(started) == 3 and started == sorted(started)  # in the order they were given


async def test_cancelling_the_running_task_starts_the_next_one_at_once(
    app: FastAPI, owner: User, queue: RecordingQueue
) -> None:
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        agent = await create_agent(client, name="Writer")
        first = (await run_agent(client, agent["id"], "One")).json()["task"]["id"]
        second = (await run_agent(client, agent["id"], "Two")).json()["task"]["id"]
        resp = await client.post(
            f"/api/v1/tasks/{first}/cancel", headers=await csrf_headers(client)
        )
        assert resp.status_code == 200
    nxt = await task_of(app, second)
    assert nxt.status == "queued" and nxt.run_id is not None  # not waiting for the sweep


async def test_a_chat_hand_off_in_line_links_to_its_run_once_it_starts(
    app: FastAPI, owner: User, queue: RecordingQueue
) -> None:
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        claude = (await client.get("/api/v1/agents")).json()[0]
        assert claude["name"] == "Claude Code"  # it takes the chat's work: busy now
        assert (await run_agent(client, claude["id"], "First")).status_code == 200
        chat = (
            await client.post("/api/v1/chats", json={}, headers=await csrf_headers(client))
        ).json()
        resp = await client.post(
            f"/api/v1/chats/{chat['id']}/handoff",
            json={"content": "Compare two laptops"},
            headers=await csrf_headers(client),
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["run"] is None
        task_id = resp.json()["task"]["id"]
        # The chat shows the waiting hand-off: the clients learn which message it is for.
        async with app.state.db.sessionmaker() as db:
            linked = (
                await db.execute(
                    select(AgentEvent.payload)
                    .where(AgentEvent.type == "task.updated")
                    .where(AgentEvent.task_id == uuid.UUID(task_id))
                    .order_by(AgentEvent.seq.desc())
                    .limit(1)
                )
            ).scalar_one()
        question_id = linked["task"]["extra"]["chat_message_id"]
        await drain(app, queue)
        page = (await client.get(f"/api/v1/chats/{chat['id']}/messages")).json()
    task = await task_of(app, resp.json()["task"]["id"])
    assert task.status == "completed" and task.run_id is not None
    question, answer = page["items"]
    assert question["id"] == question_id and question["agent_run_id"] == str(task.run_id)
    assert answer["agent_run_id"] == str(task.run_id) and answer["role"] == "assistant"
    async with app.state.db.sessionmaker() as db:
        assert (await db.get(Message, uuid.UUID(question["id"]))) is not None
