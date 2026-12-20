"""«Полный доступ»: the Claude Code and Codex agents use every enabled tool without
approvals (an agent CLI works only with it). Everything else — switched-off tools, per-agent
"deny" and "approve", the kill switch, the monthly budget, audit — still applies, and taking
it away takes effect at the next action."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import update

from app.models import Agent, Task
from app.providers import mock_provider
from app.services.users import UserService
from app.tools.builtin import files as files_module
from tests.conftest import (
    OWNER_PASSWORD,
    OWNER_USERNAME,
    AppFactory,
    RecordingQueue,
    add_mock_model,
    create_agent,
    csrf_headers,
    drain,
    logged_in_client,
    run_agent,
)
from tests.tools_helpers import approvals, audit_actions, scripted, tool_agent, tool_calls


@pytest.fixture
async def fa_app(app_factory: AppFactory, tmp_path: Path) -> FastAPI:
    app = await app_factory(workspace_root=str(tmp_path / "ws"), login_max_failures=3)
    async with app.state.db.sessionmaker() as db:
        await UserService(db).create_owner(OWNER_USERNAME, OWNER_PASSWORD, "Owner")
    app.state.queue = RecordingQueue()
    return app


async def trusted_agent(client: httpx.AsyncClient, **extra: Any) -> dict[str, Any]:
    """A supervised agent with no tools of its own, with full access."""
    return await tool_agent(client, autonomy="supervised", tools=[], full_access=True, **extra)


async def task_status(app: FastAPI, task_id: str) -> Task:
    async with app.state.db.sessionmaker() as db:
        task = await db.get(Task, uuid.UUID(task_id))
        assert task is not None
        return task


def ws_files(app: FastAPI, rel: str) -> list[Path]:
    return list(Path(app.state.settings.workspace_root).glob(f"*/{rel}"))


async def test_the_two_agents_have_it(fa_app: FastAPI) -> None:
    async with logged_in_client(fa_app) as client:
        agents = (await client.get("/api/v1/agents")).json()
    assert [(a["name"], a["runtime"], a["full_access"]) for a in agents] == [
        ("Claude Code", "claude_code", True),
        ("Codex", "codex", True),
    ]


async def test_write_and_sensitive_tools_run_without_approval(
    fa_app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[Any] = []
    script = scripted(
        ("fs_write", {"path": "old.txt", "content": "bye"}),  # write, not in allowed_tools
        ("fs_delete", {"path": "old.txt"}),  # sensitive
        "Done.",
    )

    def capture(req: Any) -> Any:
        seen.append(req)
        return script(req)

    monkeypatch.setattr(mock_provider, "_handlers", [capture])
    async with logged_in_client(fa_app) as client:
        agent = await trusted_agent(client)
        assert agent["allowed_tools"] == []
        task_id = (await run_agent(client, agent["id"], "Clean up")).json()["task"]["id"]
        await drain(fa_app, fa_app.state.queue)
        pending = (await client.get("/api/v1/approvals?status=pending")).json()

    assert (await task_status(fa_app, task_id)).status == "completed"
    rows = await tool_calls(fa_app, task_id)
    assert [(c.tool_name, c.category, c.decision, c.status) for c in rows] == [
        ("fs_write", "write", "allow", "succeeded"),
        ("fs_delete", "sensitive", "allow", "succeeded"),
    ]
    assert all((c.decision_reason or "").startswith("Full access") for c in rows)
    assert not ws_files(fa_app, "old.txt")
    assert pending == [] and await approvals(fa_app, task_id) == []
    # The model is offered every enabled, available tool, not just an allowed list.
    offered = {t.name for t in seen[0].tools}
    assert {"fs_write", "fs_delete", "fs_read", "memory_save", "work_search"} <= offered
    # Every decision and execution is still audited, marked as done under full access.
    decisions = await audit_actions(fa_app, "tool.authorized")
    executed = await audit_actions(fa_app, "tool.executed")
    assert len(decisions) == len(executed) == 2
    assert all(r.details["full_access"] is True for r in [*decisions, *executed])
    assert all(r.details["autonomy"] == "supervised" for r in decisions)


async def test_switched_off_tools_and_per_agent_exceptions_still_apply(
    fa_app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        mock_provider,
        "_handlers",
        [
            scripted(
                ("fs_delete", {"path": "a.txt"}),  # switched off for everyone
                ("fs_write", {"path": "a.txt", "content": "A"}),  # blocked for this agent
                ("fs_list", {"path": "."}),  # the owner wants to approve this one
                "ok",
            )
        ],
    )
    async with logged_in_client(fa_app) as client:
        agent = await trusted_agent(
            client, tool_overrides={"fs_write": "deny", "fs_list": "approve"}
        )
        off = await client.patch(
            "/api/v1/tools/fs_delete", json={"enabled": False}, headers=await csrf_headers(client)
        )
        assert off.status_code == 200, off.text
        task_id = (await run_agent(client, agent["id"], "Try")).json()["task"]["id"]
        await drain(fa_app, fa_app.state.queue)

    rows = await tool_calls(fa_app, task_id)
    assert [(c.tool_name, c.decision, c.status) for c in rows] == [
        ("fs_delete", "deny", "denied"),
        ("fs_write", "deny", "denied"),
        ("fs_list", "require_approval", "awaiting_approval"),
    ]
    assert "turned off" in (rows[0].decision_reason or "")
    assert "blocked this tool" in (rows[1].decision_reason or "")
    assert not ws_files(fa_app, "a.txt")
    assert (await task_status(fa_app, task_id)).status == "waiting_approval"


async def test_switching_it_off_takes_effect_at_the_next_action(
    fa_app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = files_module.FsWrite.run

    async def write_then_revoke(self: Any, ctx: Any, args: dict[str, Any]) -> Any:
        out = await original(self, ctx, args)
        async with ctx.sessionmaker() as db:  # the owner switches it off meanwhile
            await db.execute(
                update(Agent).where(Agent.id == ctx.agent.id).values(full_access_since=None)
            )
            await db.commit()
        return out

    monkeypatch.setattr(files_module.FsWrite, "run", write_then_revoke)
    monkeypatch.setattr(
        mock_provider,
        "_handlers",
        [
            scripted(
                ("fs_write", {"path": "a.txt", "content": "A"}),
                ("fs_write", {"path": "b.txt", "content": "B"}),
                "ok",
            )
        ],
    )
    async with logged_in_client(fa_app) as client:
        agent = await trusted_agent(client)
        task_id = (await run_agent(client, agent["id"], "Write")).json()["task"]["id"]
        await drain(fa_app, fa_app.state.queue)
    rows = await tool_calls(fa_app, task_id)
    # Back to its own settings: fs_write is not in its (empty) list of tools.
    assert [(c.tool_name, c.status) for c in rows] == [
        ("fs_write", "succeeded"),
        ("fs_write", "denied"),
    ]
    assert ws_files(fa_app, "a.txt") and not ws_files(fa_app, "b.txt")


# --- what still stops it --------------------------------------------------------------------


async def test_the_kill_switch_still_stops_it(
    fa_app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        mock_provider, "_handlers", [scripted(("fs_write", {"path": "x", "content": "x"}), "ok")]
    )
    async with logged_in_client(fa_app) as client:
        agent = await trusted_agent(client)
        task_id = (await run_agent(client, agent["id"], "Write")).json()["task"]["id"]
        stop = await client.post("/api/v1/system/stop-all", headers=await csrf_headers(client))
        assert stop.status_code == 200
        await drain(fa_app, fa_app.state.queue)
        blocked = await run_agent(client, agent["id"], "Again")
        assert blocked.status_code == 409
        assert blocked.json()["error"]["code"] == "engine_stopped"
    assert (await task_status(fa_app, task_id)).status == "cancelled"
    assert await tool_calls(fa_app, task_id) == []
    assert not ws_files(fa_app, "x")


async def test_the_monthly_budget_still_stops_it(
    fa_app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with logged_in_client(fa_app) as client:
        model = await add_mock_model(client)
        headers = await csrf_headers(client)
        priced = await client.patch(
            f"/api/v1/models/{model['id']}",
            json={"input_price_per_mtok": "1000000", "output_price_per_mtok": "1000000"},
            headers=headers,
        )
        assert priced.status_code == 200, priced.text
        limit = await client.put(
            "/api/v1/costs/budget",
            json={"monthly_limit_usd": "0.01", "hard_stop": True},
            headers=headers,
        )
        assert limit.status_code == 200, limit.text
        monkeypatch.setattr(
            mock_provider,
            "_handlers",
            [scripted(("fs_write", {"path": "x", "content": "x"}), "ok")],
        )
        agent = await create_agent(client, full_access=True)
        task_id = (await run_agent(client, agent["id"], "Spend", "three")).json()["task"]["id"]
        await drain(fa_app, fa_app.state.queue)
    task = await task_status(fa_app, task_id)
    assert task.status == "failed" and task.error_code == "budget_exceeded"
    assert await tool_calls(fa_app, task_id) == []
