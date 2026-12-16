"""A task run by Claude Code or Codex reads the office's work history (work_search, work_read)
over moloko's task MCP, GitHub connected or not — through the same policy, tool_calls row and
owner scope as a native agent's call, and only with a live key of the running task."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

import httpx2
import pytest
from fastapi import FastAPI
from sqlalchemy import select

from app.models.tooling import ToolCall
from app.services import agent_github, chat_github
from tests.conftest import AppFactory, drain, logged_in_client, run_agent
from tests.test_chat_github import mcp
from tests.test_claude_code import DONE, SIGNED_IN, TURN, _agent, _app
from tests.test_codex import TURN as CODEX_TURN
from tests.test_codex import _codex_agent, _codex_app
from tests.test_codex import _fake_service as codex_service


async def test_a_claude_code_task_reads_an_earlier_task_without_github(
    app_factory: AppFactory, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runs: list[dict[str, Any]] = []
    state: dict[str, Any] = {}

    async def turn(body: dict[str, Any]) -> None:
        if len(runs) < 2:  # the first task only finishes
            return
        app: FastAPI = state["app"]
        settings = app.state.settings
        assert "git" not in body  # GitHub is not connected: no git proxy
        key = body["mcp"]["key"]
        listed = (await mcp(app, key, "tools/list")).json()["result"]["tools"]
        assert {t["name"] for t in listed} == set(agent_github.HISTORY)
        # An artifact made over the task MCP belongs to this task.
        page = {"title": "Отчёт", "kind": "markdown", "content": "# Отчёт"}
        made = await mcp(app, key, "tools/call", {"name": "artifact_create", "arguments": page})
        assert not made.json()["result"]["isError"], made.json()
        args = {"task_id": state["first"]}
        read = await mcp(app, key, "tools/call", {"name": "work_read", "arguments": args})
        result = read.json()["result"]
        assert not result["isError"] and DONE in result["content"][0]["text"]
        # Records of no one's task here are not there; GitHub's tools are not given.
        nobody = {"task_id": str(uuid.uuid4())}
        call = {"name": "work_read", "arguments": nobody}
        assert (await mcp(app, key, "tools/call", call)).json()["result"]["isError"]
        github_read = {"name": next(iter(chat_github.NAMES)), "arguments": {}}
        unknown = (await mcp(app, key, "tools/call", github_read)).json()
        assert unknown["error"]["message"] == "Unknown tool"
        # An expired key of this very task, and a good key of another owner's task: refused.
        mine = agent_github.read_key(settings, key)
        assert mine is not None
        expired = agent_github.mint_key(settings, mine, now=0)
        other = agent_github.mint_key(
            settings, agent_github.TaskKey(uuid.uuid4(), mine.task_id, mine.run_id)
        )
        for bad in (expired, other):
            assert (await mcp(app, bad, "tools/list")).status_code == 401
        state["key"] = key

    async def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path in ("/v1/status", "/v1/check", "/v1/logout"):
            return httpx2.Response(200, json=SIGNED_IN)
        body = json.loads(await request.aread())
        runs.append(body)
        await turn(body)
        lines = "".join(json.dumps(e) + "\n" for e in TURN)
        return httpx2.Response(200, text=lines, headers={"content-type": "application/x-ndjson"})

    app = await _app(app_factory, tmp_path, monkeypatch, httpx2.MockTransport(handler))
    state["app"] = app
    async with logged_in_client(app) as client:
        agent = await _agent(client)
        first = (await run_agent(client, agent["id"], "Почини тесты")).json()["task"]["id"]
        await drain(app, app.state.queue)
        state["first"] = first
        second = (await run_agent(client, agent["id"], f"Прочти задачу {first}")).json()
        await drain(app, app.state.queue)
        task = (await client.get(f"/api/v1/tasks/{second['task']['id']}")).json()["task"]
        made_here = await client.get("/api/v1/artifacts", params={"task_id": task["id"]})
    assert task["status"] == "completed", task
    assert [a["title"] for a in made_here.json()] == ["Отчёт"]
    assert "work_read" in runs[1]["prompt"]
    async with app.state.db.sessionmaker() as db:
        calls = (
            await db.execute(
                select(ToolCall).where(ToolCall.task_id == uuid.UUID(second["task"]["id"]))
            )
        ).scalars()
        assert sorted((c.tool_name, c.status) for c in calls) == [
            ("artifact_create", "succeeded"),
            ("work_read", "failed"),  # the record that is not there
            ("work_read", "succeeded"),
        ]
    # The task finished: its key opens nothing any more.
    assert (await mcp(app, state["key"], "tools/list")).status_code == 401


async def test_a_codex_task_gets_moloko_tools_without_github(
    app_factory: AppFactory, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runs: list[dict[str, Any]] = []
    app = await _codex_app(app_factory, tmp_path, monkeypatch, codex_service(runs, [CODEX_TURN]))
    async with logged_in_client(app) as client:
        agent = await _codex_agent(client)
        await run_agent(client, agent["id"], "Что было в прошлой задаче?")
        await drain(app, app.state.queue)
    [call] = runs
    assert "git" not in call
    assert call["mcp"]["url"] == app.state.settings.chat_mcp_url
    assert agent_github.read_key(app.state.settings, call["mcp"]["key"]) is not None
    assert "work_read" in call["prompt"]
