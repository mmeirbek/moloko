from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import FastAPI
from sqlalchemy import select

from app.models import AgentEvent, AuditLog, User
from tests.conftest import (
    RecordingQueue,
    add_mock_model,
    create_agent,
    csrf_headers,
    executor_for,
    logged_in_client,
    run_agent,
    set_agent,
)


async def test_the_owner_has_claude_code_and_codex_with_only_their_own_models(
    app: FastAPI, owner: User, queue: RecordingQueue
) -> None:
    async with logged_in_client(app) as client:
        agents = (await client.get("/api/v1/agents")).json()
        assert [(a["name"], a["runtime"]) for a in agents] == [
            ("Claude Code", "claude_code"),
            ("Codex", "codex"),
        ]
        assert all(a["full_access"] and a["status"] == "idle" for a in agents)
        assert (await client.get("/api/v1/agents")).json() == agents  # made once
        claude = agents[0]
        # only a model of its own CLI
        mock = await add_mock_model(client)
        resp = await client.patch(
            f"/api/v1/agents/{claude['id']}",
            json={"model_config_id": mock["id"]},
            headers=await csrf_headers(client),
        )
        assert (resp.status_code, resp.json()["error"]["code"]) == (409, "model_unavailable")

    async with app.state.db.sessionmaker() as db:
        actions = [a.action for a in (await db.execute(select(AuditLog))).scalars()]
        events = [
            e.type
            for e in (await db.execute(select(AgentEvent).order_by(AgentEvent.seq))).scalars()
            if e.type.startswith("agent.")
        ]
    assert events == ["agent.created", "agent.created"]
    assert "agent.updated" not in actions  # the refused change left no trace


async def test_a_removed_agent_runs_nothing_and_its_failed_task_restarts_with_claude_code(
    app: FastAPI, owner: User, queue: RecordingQueue
) -> None:
    """An own agent from before 2026-12-20: archived by the migration, its history stays."""
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        old = await create_agent(client, name="Researcher")
        failed_id = (
            await run_agent(client, old["id"], "Flaky", "[[mock:error:unavailable]]")
        ).json()["task"]["id"]
        await executor_for(app).execute(uuid.UUID(failed_id))
        await set_agent(client, old["id"], archived_at=datetime.now(UTC))
        blocked = await run_agent(client, old["id"], "After removal")
        assert blocked.status_code == 409
        assert old["id"] not in [a["id"] for a in (await client.get("/api/v1/agents")).json()]
        history = (await client.get(f"/api/v1/tasks/{failed_id}")).json()["task"]
        assert history["status"] == "failed" and history["agent_id"] == old["id"]
        retry = (
            await client.post(
                f"/api/v1/tasks/{failed_id}/retry", headers=await csrf_headers(client)
            )
        ).json()
        claude = (await client.get("/api/v1/agents")).json()[0]
        assert retry["agent_id"] == claude["id"] and retry["status"] == "queued"


async def test_task_create_list_filter_search_and_history(
    app: FastAPI, owner: User, queue: RecordingQueue
) -> None:
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        agent = await create_agent(client)
        draft = (
            await client.post(
                "/api/v1/tasks",
                json={"title": "Write report", "description": "Q3 numbers"},
                headers=await csrf_headers(client),
            )
        ).json()
        assert draft["status"] == "created" and queue.enqueued == []

        edited = await client.patch(
            f"/api/v1/tasks/{draft['id']}",
            json={"agent_id": agent["id"], "priority": 1},
            headers=await csrf_headers(client),
        )
        assert edited.json()["agent_id"] == agent["id"]

        run = await client.post(
            f"/api/v1/agents/{agent['id']}/run",
            json={"task_id": draft["id"]},
            headers=await csrf_headers(client),
        )
        assert run.status_code == 200 and run.json()["task"]["status"] == "queued"
        await executor_for(app).execute(uuid.UUID(draft["id"]))

        other = (
            await client.post(
                "/api/v1/tasks", json={"title": "Plan trip"}, headers=await csrf_headers(client)
            )
        ).json()
        await client.post(f"/api/v1/tasks/{other['id']}/cancel", headers=await csrf_headers(client))

        def ids(resp: object) -> set[str]:
            return {t["id"] for t in resp.json()["items"]}  # type: ignore[attr-defined]

        assert ids(await client.get("/api/v1/tasks?status=completed")) == {draft["id"]}
        assert ids(await client.get("/api/v1/tasks?status=cancelled")) == {other["id"]}
        assert ids(await client.get("/api/v1/tasks?status=active")) == set()
        assert ids(await client.get("/api/v1/tasks?q=REPORT")) == {draft["id"]}
        assert ids(await client.get("/api/v1/tasks?q=100%25")) == set()
        assert ids(await client.get(f"/api/v1/tasks?agent_id={agent['id']}")) == {draft["id"]}

        history = (await client.get(f"/api/v1/tasks/{draft['id']}/events")).json()
        seqs = [e["seq"] for e in history]
        assert seqs == sorted(seqs)
        assert {"task.created", "task.updated", "task.completed", "agent.message"} <= {
            e["type"] for e in history
        }
        after = (
            await client.get(f"/api/v1/events?after_seq={seqs[2]}&task_id={draft['id']}")
        ).json()
        assert all(e["seq"] > seqs[2] for e in after)
        latest = (
            await client.get(f"/api/v1/events?agent_id={agent['id']}&latest=true&limit=2")
        ).json()
        assert len(latest) == 2 and latest[0]["seq"] < latest[1]["seq"]
        all_agent = (await client.get(f"/api/v1/events?agent_id={agent['id']}&limit=500")).json()
        assert [e["id"] for e in latest] == [e["id"] for e in all_agent[-2:]]

        finished_edit = await client.patch(
            f"/api/v1/tasks/{draft['id']}", json={"title": "x"}, headers=await csrf_headers(client)
        )
        assert finished_edit.status_code == 409


async def test_retry_creates_a_new_attempt_and_keeps_history(
    app: FastAPI, owner: User, queue: RecordingQueue
) -> None:
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        agent = await create_agent(client)
        failed_id = (
            await run_agent(client, agent["id"], "Flaky", "[[mock:error:unavailable]]")
        ).json()["task"]["id"]
        await executor_for(app).execute(uuid.UUID(failed_id))
        assert (await client.get(f"/api/v1/tasks/{failed_id}")).json()["task"]["status"] == "failed"

        not_failed = await client.post(
            f"/api/v1/tasks/{uuid.uuid4()}/retry", headers=await csrf_headers(client)
        )
        assert not_failed.status_code == 404

        retry = (
            await client.post(
                f"/api/v1/tasks/{failed_id}/retry", headers=await csrf_headers(client)
            )
        ).json()
        assert retry["id"] != failed_id
        assert (retry["attempt"], retry["retry_of_id"], retry["status"]) == (2, failed_id, "queued")
        old = (await client.get(f"/api/v1/tasks/{failed_id}")).json()["task"]
        assert old["status"] == "failed"  # history kept

        again = await client.post(
            f"/api/v1/tasks/{retry['id']}/retry", headers=await csrf_headers(client)
        )
        assert again.status_code == 409  # only failed/cancelled tasks can be retried


async def test_chat_answers_are_in_the_event_log(app: FastAPI, owner: User) -> None:
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        chat = (
            await client.post("/api/v1/chats", json={}, headers=await csrf_headers(client))
        ).json()
        async with client.stream(
            "POST",
            f"/api/v1/chats/{chat['id']}/messages",
            json={"content": "hi"},
            headers=await csrf_headers(client),
        ) as resp:
            await resp.aread()
    async with app.state.db.sessionmaker() as db:
        events = list((await db.execute(select(AgentEvent))).scalars())
    completed = [e for e in events if e.type == "chat.message_completed"]
    assert len(completed) == 1
    assert completed[0].payload["message"]["content"] == "Echo: hi"
    assert not any(e.type == "chat.message_started" for e in events)  # deltas are stream-only
