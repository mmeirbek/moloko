"""The task's checklist: the short plan an agent keeps while it works (services/task_plan.py),
written by the plan_update tool and by the agent-CLI adapters."""

from __future__ import annotations

import uuid
from pathlib import Path

import pytest
from fastapi import FastAPI
from sqlalchemy import select

from app.agents.engine import lock_task
from app.models.event import AgentEvent
from app.models.task import Task
from app.models.user import User
from app.providers import mock_provider
from app.runtimes.claude_code_run import StreamReader
from app.runtimes.codex_run import checklist_of
from app.services import task_plan
from app.services.users import UserService
from tests.conftest import (
    OWNER_PASSWORD,
    OWNER_USERNAME,
    AppFactory,
    RecordingQueue,
    drain,
    logged_in_client,
    run_agent,
)
from tests.tools_helpers import scripted, tool_agent, tool_calls

PLAN = [
    {"text": "Read the config", "status": "done"},
    {"text": "Fix the route", "status": "in_progress"},
    {"text": "Run the tests", "status": "pending"},
]


@pytest.fixture
async def tool_app(app_factory: AppFactory, tmp_path: Path) -> FastAPI:
    app = await app_factory(workspace_root=str(tmp_path / "ws"))
    async with app.state.db.sessionmaker() as db:
        await UserService(db).create_owner(OWNER_USERNAME, OWNER_PASSWORD, "Owner")
    app.state.queue = RecordingQueue()
    return app


async def _plan_events(app: FastAPI, task_id: uuid.UUID) -> list[AgentEvent]:
    async with app.state.db.sessionmaker() as db:
        rows = await db.execute(
            select(AgentEvent)
            .where(AgentEvent.task_id == task_id, AgentEvent.type == "task.updated")
            .order_by(AgentEvent.seq)
        )
        return [e for e in rows.scalars() if "checklist" in e.payload]


async def test_any_agent_keeps_its_plan_without_approval_and_a_reload_shows_it(
    tool_app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    too_long = [{"text": f"step {i}", "status": "pending"} for i in range(task_plan.MAX_ITEMS + 1)]
    script = scripted(
        ("plan_update", {"items": PLAN}),
        ("plan_update", {"items": too_long}),  # over the limit: refused, the plan stays
        ("plan_update", {"items": [{"text": "x", "status": "maybe"}]}),
        "Done.",
    )
    monkeypatch.setattr(mock_provider, "_handlers", [script])
    async with logged_in_client(tool_app) as client:
        # supervised, nothing allowed: the plan still needs no approval
        agent = await tool_agent(client, autonomy="supervised", tools=[])
        task_id = (await run_agent(client, agent["id"], "Fix it")).json()["task"]["id"]
        await drain(tool_app, tool_app.state.queue)
        detail = (await client.get(f"/api/v1/tasks/{task_id}")).json()
    assert detail["task"]["status"] == "completed"
    assert detail["task"]["checklist"] == PLAN
    calls = await tool_calls(tool_app, task_id)
    assert [c.status for c in calls] == ["succeeded", "denied", "denied"]
    [event] = await _plan_events(tool_app, uuid.UUID(task_id))
    assert event.payload["checklist"] == PLAN and event.payload["task"]["checklist"] == PLAN


async def test_the_plan_and_its_event_are_one_transaction(tool_app: FastAPI) -> None:
    async with tool_app.state.db.sessionmaker() as db:
        owner_id = (await db.execute(select(User.id))).scalar_one()
        task = Task(user_id=owner_id, title="T", task_type="user", status="running")
        db.add(task)
        await db.commit()
        task_id = task.id

    async with tool_app.state.db.sessionmaker() as db:
        assert await task_plan.set_checklist(db, await lock_task(db, task_id), PLAN)
        await db.rollback()
    assert await _plan_events(tool_app, task_id) == []

    assert await task_plan.save_checklist(tool_app.state.db.sessionmaker, task_id, PLAN)
    assert not await task_plan.save_checklist(tool_app.state.db.sessionmaker, task_id, PLAN)
    async with tool_app.state.db.sessionmaker() as db:
        stored = await db.get(Task, task_id)
        assert stored is not None and stored.checklist == PLAN
        stored.status = "completed"
        await db.commit()
    # a finished task's plan is its record: nothing changes it any more
    assert not await task_plan.save_checklist(tool_app.state.db.sessionmaker, task_id, [])
    assert len(await _plan_events(tool_app, task_id)) == 1


def test_clamp_keeps_the_checklist_bounded() -> None:
    items = task_plan.clamp(
        [("  a\n b ", "done"), ("", "pending"), ("c", "weird"), ("x" * 500, "pending")]
        + [(f"s{i}", "pending") for i in range(30)]
    )
    assert items[0] == {"text": "a b", "status": "done"}
    assert items[1] == {"text": "x" * task_plan.MAX_TEXT, "status": "pending"}
    assert len(items) == task_plan.MAX_ITEMS


def test_claude_codes_todo_write_becomes_the_checklist_not_a_step() -> None:
    reader = StreamReader()
    todos = [
        {"content": "Read the config", "status": "completed", "activeForm": "Reading"},
        {"content": "Fix the route", "status": "in_progress", "activeForm": "Fixing"},
        {"content": "Run the tests", "status": "pending", "activeForm": "Running"},
    ]
    block = {"type": "tool_use", "id": "td", "name": "TodoWrite", "input": {"todos": todos}}
    assert reader.feed({"type": "assistant", "message": {"content": [block]}}) == [
        ("checklist", {"items": PLAN})
    ]
    result = {"type": "tool_result", "tool_use_id": "td", "content": "Todos have been modified"}
    assert reader.feed({"type": "user", "message": {"content": [result]}}) == []
    bad = {**block, "input": {"todos": "nonsense"}}
    assert reader.feed({"type": "assistant", "message": {"content": [bad]}}) == [
        ("checklist", {"items": []})
    ]


def test_codex_plan_updates_become_the_checklist() -> None:
    plan = [
        {"step": "Read the config", "status": "completed"},
        {"step": "Fix the route", "status": "inProgress"},
        {"step": "Run the tests", "status": "pending"},
    ]
    assert checklist_of({"type": "moloko.plan", "plan": plan}) == PLAN
    todo = {
        "type": "todo_list",
        "items": [{"text": "Read the config", "completed": True}, {"text": "Fix the route"}],
    }
    assert checklist_of({"type": "item.updated", "item": todo}) == [
        {"text": "Read the config", "status": "done"},
        {"text": "Fix the route", "status": "pending"},
    ]
    assert checklist_of({"type": "item.completed", "item": {"type": "agent_message"}}) is None
    assert checklist_of({"type": "moloko.plan", "plan": "x"}) is None
