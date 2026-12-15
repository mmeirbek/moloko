"""github_create_repository: a new repository is a sensitive operation (the owner approves it),
private unless asked otherwise, in the account or an organisation; a non-empty allow-list
gets the new repository so the agent can push to it. Claude Code tasks reach it over the task
MCP through the same gate."""

from __future__ import annotations

import json
import uuid
from typing import Any

import httpx2
import pytest
from fastapi import FastAPI
from sqlalchemy import select

from app.integrations import github as gh
from app.models import Integration
from app.models.agent import Agent
from app.models.task import Task
from app.providers import mock_provider
from app.services import agent_github
from app.services.users import UserService
from app.tools.base import ScopeError
from app.tools.policy import schema_error
from app.tools.registry import BUILTIN
from tests.conftest import (
    OWNER_PASSWORD,
    OWNER_USERNAME,
    AppFactory,
    RecordingQueue,
    create_agent,
    csrf_headers,
    drain,
    logged_in_client,
    run_agent,
)
from tests.test_full_access import trusted_agent
from tests.tools_helpers import approvals, decide, scripted, tool_agent, tool_calls

TOOL = "github_create_repository"


@pytest.fixture
async def repo_app(app_factory: AppFactory, tmp_path: Any) -> FastAPI:
    app = await app_factory(
        workspace_root=str(tmp_path / "ws"),
        app_encryption_key="k" * 44,
        agent_git_approval_wait_seconds=0,
    )
    async with app.state.db.sessionmaker() as db:
        await UserService(db).create_owner(OWNER_USERNAME, OWNER_PASSWORD, "Owner")
    app.state.queue = RecordingQueue()
    return app


def github_mock(created: list[tuple[str, dict[str, Any]]]) -> httpx2.MockTransport:
    def handler(request: httpx2.Request) -> httpx2.Response:
        path = request.url.path
        if path == "/user":
            return httpx2.Response(200, json={"login": "me"})
        if request.method == "POST" and path in ("/user/repos", "/orgs/acme/repos"):
            body = json.loads(request.content)
            if body["name"] == "taken":
                return httpx2.Response(
                    422,
                    json={
                        "message": "Repository creation failed.",
                        "errors": [{"message": "name already exists on this account"}],
                    },
                )
            created.append((path, body))
            full = f"{'acme' if 'orgs' in path else 'me'}/{body['name']}"
            return httpx2.Response(
                201,
                json={
                    "full_name": full,
                    "private": body["private"],
                    "default_branch": "main",
                    "html_url": f"https://github.com/{full}",
                },
            )
        return httpx2.Response(404, json={})

    return httpx2.MockTransport(handler)


async def connect(client: Any, allowed: list[str]) -> None:
    resp = await client.put(
        "/api/v1/integrations/github",
        json={"token": "github_pat_" + "r" * 40, "allowed_repos": allowed},
        headers=await csrf_headers(client),
    )
    assert resp.status_code == 200, resp.text


async def allow_list(app: FastAPI) -> list[str]:
    async with app.state.db.sessionmaker() as db:
        row = (await db.execute(select(Integration))).scalar_one()
    return list(row.config.get("allowed_repos") or [])


@pytest.mark.parametrize(
    "args",
    [
        {},
        {"name": ""},
        {"name": "a/b"},
        {"name": "has space"},
        {"name": "x" * 101},
        {"name": "ok", "owner": "bad/owner"},
        {"name": "ok", "private": "yes"},
        {"name": "ok", "visibility": "public"},
    ],
)
def test_bad_arguments_are_refused_by_the_schema(args: dict[str, Any]) -> None:
    assert schema_error(BUILTIN[TOOL].input_schema, args) is not None


@pytest.mark.parametrize("name", [".", ".."])
async def test_dot_names_are_out_of_scope(name: str) -> None:
    with pytest.raises(ScopeError):
        await BUILTIN[TOOL].check_scope(None, {"name": name})  # type: ignore[arg-type]


async def test_a_new_repository_needs_approval_is_private_and_joins_the_allow_list(
    repo_app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    created: list[tuple[str, dict[str, Any]]] = []
    monkeypatch.setattr(gh, "TRANSPORT", github_mock(created))
    monkeypatch.setattr(mock_provider, "_handlers", [scripted((TOOL, {"name": "new-app"}), "done")])
    async with logged_in_client(repo_app) as client:
        await connect(client, ["me/app"])
        agent = await tool_agent(client, autonomy="balanced", tools=[TOOL])
        task_id = (await run_agent(client, agent["id"], "Repo")).json()["task"]["id"]
        await drain(repo_app, repo_app.state.queue)
        [card] = await approvals(repo_app, task_id)
        assert card.category == "sensitive" and "private" in card.summary
        assert created == []  # nothing happens before the owner says yes
        assert (await decide(client, card.id, "approve")).status_code == 200
        await drain(repo_app, repo_app.state.queue)
    [(path, body)] = created
    assert path == "/user/repos" and body["private"] is True and body["auto_init"] is True
    assert (await tool_calls(repo_app, task_id))[0].status == "succeeded"
    assert await allow_list(repo_app) == ["me/app", "me/new-app"]


async def test_an_organisation_repository_and_an_empty_allow_list(
    repo_app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    created: list[tuple[str, dict[str, Any]]] = []
    monkeypatch.setattr(gh, "TRANSPORT", github_mock(created))
    args = {"name": "site", "owner": "acme", "private": False}
    monkeypatch.setattr(mock_provider, "_handlers", [scripted((TOOL, args), "done")])
    async with logged_in_client(repo_app) as client:
        await connect(client, [])
        agent = await tool_agent(client, autonomy="balanced", tools=[TOOL])
        task_id = (await run_agent(client, agent["id"], "Repo")).json()["task"]["id"]
        await drain(repo_app, repo_app.state.queue)
        [card] = await approvals(repo_app, task_id)
        assert "public" in card.summary and "acme/site" in card.summary
        await decide(client, card.id, "approve")
        await drain(repo_app, repo_app.state.queue)
    [(path, body)] = created
    assert path == "/orgs/acme/repos" and body["private"] is False
    assert await allow_list(repo_app) == []  # empty = every repository: stays empty


async def test_an_existing_name_fails_clearly_and_restricted_agents_are_denied(
    repo_app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    created: list[tuple[str, dict[str, Any]]] = []
    monkeypatch.setattr(gh, "TRANSPORT", github_mock(created))
    monkeypatch.setattr(mock_provider, "_handlers", [scripted((TOOL, {"name": "taken"}), "done")])
    async with logged_in_client(repo_app) as client:
        await connect(client, [])
        full = await trusted_agent(client)
        task_id = (await run_agent(client, full["id"], "Repo")).json()["task"]["id"]
        restricted = await create_agent(
            client, name="R", autonomy_level="restricted", allowed_tools=[TOOL]
        )
        denied_id = (await run_agent(client, restricted["id"], "Repo")).json()["task"]["id"]
        await drain(repo_app, repo_app.state.queue)
    [call] = await tool_calls(repo_app, task_id)
    assert call.status == "failed" and "already exists" in (call.result or "")
    [denied] = await tool_calls(repo_app, denied_id)
    assert denied.status == "denied"
    assert created == []


async def test_a_claude_code_task_creates_a_repository_over_mcp_through_the_gate(
    repo_app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    created: list[tuple[str, dict[str, Any]]] = []
    monkeypatch.setattr(gh, "TRANSPORT", github_mock(created))
    monkeypatch.setattr(mock_provider, "_handlers", [scripted("done")])
    settings = repo_app.state.settings
    sessionmaker = repo_app.state.db.sessionmaker
    async with logged_in_client(repo_app) as client:
        await connect(client, ["me/app"])
        agent = await tool_agent(client, autonomy="balanced", tools=[TOOL])
        task_id = (await run_agent(client, agent["id"], "Repo")).json()["task"]["id"]
        await drain(repo_app, repo_app.state.queue)
        async with sessionmaker() as db:
            task = await db.get(Task, uuid.UUID(task_id))
            row = await db.get(Agent, uuid.UUID(agent["id"]))
            access = await gh.access_for(db, settings, row.user_id)
        assert task is not None and row is not None and access is not None and task.run_id
        grant = agent_github.Grant(
            agent_github.TaskKey(row.user_id, task.id, task.run_id), row, access
        )
        assert TOOL in {s.name for s in agent_github.mcp_specs(grant)}
        assert TOOL in agent_github.mcp_names(grant)
        args = {"name": "cc-app"}
        first = await agent_github.call_tool(sessionmaker, settings, grant, TOOL, args)
        assert first.is_error and "owner's approval" in first.content and created == []
        [card] = await approvals(repo_app, task_id)
        assert card.tool_name == TOOL
        assert (await decide(client, card.id, "approve")).status_code == 200
        done = await agent_github.call_tool(sessionmaker, settings, grant, TOOL, args)
    assert not done.is_error and "me/cc-app" in done.content, done.content
    assert [p for p, _ in created] == ["/user/repos"]
    assert await allow_list(repo_app) == ["me/app", "me/cc-app"]
