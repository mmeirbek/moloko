"""Row locks are taken task → agent → run (engine.py). Two transactions that lock the same rows
in opposite orders deadlock, and PostgreSQL aborts one: a step checkpoint aborted that way
ended a healthy run as failed. The recorder sees every ``FOR UPDATE`` per transaction."""

from __future__ import annotations

import asyncio
import re
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy import event, select

from app.agents.engine import lock_agent, lock_run, lock_task, set_task_status
from app.agents.state import InvalidTransition, TaskStatus
from app.models import Agent, AgentRun, Task, User
from app.providers import mock_provider
from app.providers.base import ChatRequest, ChatResult
from app.providers.base import ToolCall as ModelToolCall
from tests.conftest import (
    AppFactory,
    RecordingQueue,
    add_mock_model,
    create_agent,
    csrf_headers,
    drain,
    executor_for,
    logged_in_client,
    run_agent,
)
from tests.tools_helpers import decide, scripted, tool_agent

_LOCK = re.compile(r"FROM (tasks|agents|agent_runs)\s+WHERE \1\.id = \$1\S*\s+FOR UPDATE", re.S)


@pytest.fixture
async def app(app_factory: AppFactory, tmp_path: Path) -> FastAPI:
    return await app_factory(workspace_root=str(tmp_path / "ws"))


class LockRecorder:
    def __init__(self) -> None:
        self.open: dict[int, list[tuple[str, uuid.UUID]]] = {}
        self.transactions: list[list[tuple[str, uuid.UUID]]] = []

    def execute(self, conn: Any, _cursor: Any, statement: str, params: Any, *_: Any) -> None:
        match = _LOCK.search(statement)
        if match and params:
            locks = self.open.setdefault(id(conn), [])
            row = (match.group(1), uuid.UUID(str(params[0])))
            if row not in locks:  # locking a row this transaction holds waits for nothing
                locks.append(row)

    def end(self, conn: Any) -> None:
        locks = self.open.pop(id(conn), None)
        if locks:
            self.transactions.append(locks)

    async def violations(self, app: FastAPI) -> list[str]:
        async with app.state.db.sessionmaker() as db:
            runs = {r.id: r for r in (await db.execute(select(AgentRun))).scalars()}
            tasks = {t.id: t for t in (await db.execute(select(Task))).scalars()}
        found = []
        for locks in self.transactions:
            for i, (table, row_id) in enumerate(locks):
                before = locks[:i]
                if table == "tasks":
                    task = tasks[row_id]
                    late = any(
                        (t == "agent_runs" and runs[r].task_id == row_id)
                        or (t == "agents" and r == task.agent_id)
                        for t, r in before
                    )
                elif table == "agents":
                    late = any(t == "agent_runs" and runs[r].agent_id == row_id for t, r in before)
                else:
                    late = False
                if late:
                    found.append(" → ".join(t for t, _ in locks))
        return found


@pytest.fixture
def locks(app: FastAPI) -> Iterator[LockRecorder]:
    recorder = LockRecorder()
    engine = app.state.db.engine.sync_engine
    hooks = (
        ("before_cursor_execute", recorder.execute),
        ("commit", recorder.end),
        ("rollback", recorder.end),
    )
    for name, fn in hooks:
        event.listen(engine, name, fn)
    yield recorder
    for name, fn in hooks:
        event.remove(engine, name, fn)


class GatedGateway:
    """Wraps the real gateway; the first complete() waits until ``release`` is set."""

    def __init__(self, inner: Any) -> None:
        self.inner = inner
        self.called = asyncio.Event()
        self.release = asyncio.Event()

    async def resolve(self, *a: Any, **k: Any) -> Any:
        return await self.inner.resolve(*a, **k)

    async def complete(self, target: Any, req: Any) -> Any:
        self.called.set()
        await self.release.wait()
        return await self.inner.complete(target, req)


async def test_an_agent_run_locks_task_before_agent_before_run(
    app: FastAPI, owner: User, queue: RecordingQueue, locks: LockRecorder
) -> None:
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        agent = await create_agent(client)
        task_id = uuid.UUID(
            (await run_agent(client, agent["id"], "Lock order")).json()["task"]["id"]
        )
        executor = executor_for(app)
        gateway = GatedGateway(executor.gateway)
        executor.gateway = gateway
        running = asyncio.create_task(executor.execute(task_id))
        await gateway.called.wait()  # the agent is at work: the owner pauses it
        url = f"/api/v1/agents/{agent['id']}"
        assert (await client.post(f"{url}/pause", headers=await csrf_headers(client))).is_success
        gateway.release.set()
        await running
        assert (await client.post(f"{url}/resume", headers=await csrf_headers(client))).is_success
        await executor.execute(task_id)
        task = (await client.get(f"/api/v1/tasks/{task_id}")).json()["task"]
    assert task["status"] == "completed"
    assert await locks.violations(app) == []


async def test_a_plan_locks_task_before_agent_before_run(
    app: FastAPI, owner: User, queue: RecordingQueue, locks: LockRecorder
) -> None:
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        resp = await client.post(
            "/api/v1/runs",
            json={"title": "Market report", "description": "[[mock:plan:2]]"},
            headers=await csrf_headers(client),
        )
        assert resp.status_code == 200, resp.text
        await drain(app, queue)
        assert (await client.get(f"/api/v1/runs/{resp.json()['run']['id']}")).json()["task"][
            "status"
        ] == "completed"
    assert await locks.violations(app) == []


def alice_asks_bob(req: ChatRequest) -> ChatResult:
    if "You are Bob," in (req.system or ""):
        return ChatResult(text="Four.")
    if any(m.role == "tool" for m in req.messages):
        return ChatResult(text="Alice done.")
    call = ModelToolCall("call_0", "agent_ask", {"agent": "Bob", "request": "What is 2+2?"})
    return ChatResult(text="", tool_calls=(call,))


async def test_an_agent_asking_another_locks_task_before_agent_before_run(
    app: FastAPI,
    owner: User,
    queue: RecordingQueue,
    locks: LockRecorder,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(mock_provider, "_handlers", [alice_asks_bob])
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        alice, _ = [
            await create_agent(
                client, name=n, autonomy_level="balanced", allowed_tools=["agent_ask"]
            )
            for n in ("Alice", "Bob")
        ]
        task_id = (await run_agent(client, alice["id"], "Sum")).json()["task"]["id"]
        await executor_for(app).execute(queue.enqueued.pop(0))  # Alice asks and waits
        consult_id = queue.enqueued.pop()
        # The owner resumes Alice while her question is still open: she waits again.
        resume = f"/api/v1/agents/{alice['id']}/resume"
        assert (await client.post(resume, headers=await csrf_headers(client))).is_success
        await drain(app, queue)
        queue.enqueued.append(consult_id)  # Bob answers, Alice continues
        await drain(app, queue)
        task = (await client.get(f"/api/v1/tasks/{task_id}")).json()["task"]
    assert task["status"] == "completed"
    assert await locks.violations(app) == []


async def test_a_tool_call_locks_task_before_agent_before_run(
    app: FastAPI,
    owner: User,
    queue: RecordingQueue,
    locks: LockRecorder,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    write = ("fs_write", {"path": "a.txt", "content": "A"})
    monkeypatch.setattr(mock_provider, "_handlers", [scripted(write, "Done.")])
    async with logged_in_client(app) as client:
        agent = await tool_agent(client, autonomy="supervised", tools=["fs_write"])
        task_id = (await run_agent(client, agent["id"], "Write a file")).json()["task"]["id"]
        await drain(app, queue)  # the call waits for the owner's approval
        pending = (await client.get("/api/v1/approvals?status=pending")).json()
        assert [a["tool_name"] for a in pending] == ["fs_write"]
        assert (await decide(client, pending[0]["id"], "approve")).status_code == 200
        await drain(app, queue)
        task = (await client.get(f"/api/v1/tasks/{task_id}")).json()["task"]
    assert task["status"] == "completed"
    assert await locks.violations(app) == []


async def test_a_lock_reads_the_row_as_committed_not_as_the_session_remembers_it(
    app: FastAPI, owner: User, queue: RecordingQueue
) -> None:
    """A session that already holds the rows (sessions keep objects across commits) must see,
    once it has the lock, what another transaction committed — or it revives a cancelled
    task or books an agent another run just took."""
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        agent = await create_agent(client)
        task_id = uuid.UUID((await run_agent(client, agent["id"], "Stale")).json()["task"]["id"])
        async with app.state.db.sessionmaker() as db:
            task = await db.get(Task, task_id)
            assert task is not None and task.status == "queued" and task.run_id is not None
            run_id = task.run_id
            assert (await db.get(Agent, uuid.UUID(agent["id"]))).current_task_id == task_id
            assert (await db.get(AgentRun, run_id)).status == "queued"
            await db.commit()

            cancel = await client.post(
                f"/api/v1/tasks/{task_id}/cancel", headers=await csrf_headers(client)
            )
            assert cancel.is_success, cancel.text

            locked = await lock_task(db, task_id)
            assert locked.status == "cancelled"
            with pytest.raises(InvalidTransition):
                await set_task_status(db, locked, TaskStatus.RUNNING)
            assert (await lock_agent(db, uuid.UUID(agent["id"]))).current_task_id is None
            assert (await lock_run(db, run_id)).status == "cancelled"
