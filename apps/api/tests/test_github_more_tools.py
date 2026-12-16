"""The wider GitHub tools (owner's decision, 2026-12-16): issues, comments, reviews and CI run
without the owner's approval at the balanced level; merging and every non-GET github_api call
wait for it. The allowed repositories bind them all, github_api's path included. Claude Code
and Codex tasks get the same tools over the task MCP."""

from __future__ import annotations

import json
import uuid
from typing import Any

import httpx2
import pytest
from fastapi import FastAPI

from app.integrations import github as gh
from app.models.agent import Agent
from app.models.task import Task
from app.providers import mock_provider
from app.services import agent_github
from app.services.users import UserService
from app.tools.base import ScopeError
from app.tools.builtin.github_actions import ACTIONS_TOOLS
from app.tools.builtin.github_api import API_TOOLS, parse_path
from app.tools.builtin.github_issues import ISSUE_TOOLS
from app.tools.builtin.github_pulls import PULL_TOOLS
from tests.conftest import (
    OWNER_PASSWORD,
    OWNER_USERNAME,
    AppFactory,
    RecordingQueue,
    csrf_headers,
    drain,
    logged_in_client,
    run_agent,
)
from tests.test_full_access import trusted_agent
from tests.tools_helpers import approvals, decide, scripted, tool_agent, tool_calls

NEW = [t.name for t in (*ISSUE_TOOLS, *PULL_TOOLS, *ACTIONS_TOOLS, *API_TOOLS)]
Sent = list[tuple[str, str, Any]]


@pytest.fixture
async def gh_app(app_factory: AppFactory, tmp_path: Any) -> FastAPI:
    app = await app_factory(
        workspace_root=str(tmp_path / "ws"),
        app_encryption_key="k" * 44,
        agent_git_approval_wait_seconds=0,
    )
    async with app.state.db.sessionmaker() as db:
        await UserService(db).create_owner(OWNER_USERNAME, OWNER_PASSWORD, "Owner")
    app.state.queue = RecordingQueue()
    return app


def fake_github(sent: Sent) -> httpx2.MockTransport:
    """Records every request that is not the token check; answers just enough."""

    def handler(request: httpx2.Request) -> httpx2.Response:
        path = request.url.path
        if path == "/user":
            return httpx2.Response(200, json={"login": "me"})
        body = json.loads(request.content) if request.content else None
        sent.append((request.method, path, body))
        if request.method == "POST" and path.endswith("/issues"):
            return httpx2.Response(
                201, json={"number": 7, "html_url": "https://github.com/me/app/issues/7"}
            )
        if request.method == "PUT" and path.endswith("/merge"):
            return httpx2.Response(200, json={"merged": True, "sha": "abc123def456"})
        if path == "/repos/me/app/labels":
            return httpx2.Response(200, json=[{"name": "bug"}])
        if path == "/repos/me/app/actions/jobs/5/logs":
            return httpx2.Response(
                302, headers={"location": "https://results.actions.githubusercontent.com/l?s=x"}
            )
        if request.url.host == "results.actions.githubusercontent.com":
            assert "authorization" not in request.headers  # our token never leaves api.github
            return httpx2.Response(200, content=b"x" * 50_000 + b"\nError: tests failed\n")
        return httpx2.Response(201 if request.method == "POST" else 200, json={})

    return httpx2.MockTransport(handler)


async def connect(client: Any, allowed: list[str]) -> None:
    resp = await client.put(
        "/api/v1/integrations/github",
        json={"token": "github_pat_" + "r" * 40, "allowed_repos": allowed},
        headers=await csrf_headers(client),
    )
    assert resp.status_code == 200, resp.text


async def run_one(
    app: FastAPI, client: Any, monkeypatch: pytest.MonkeyPatch, tool: str, args: dict[str, Any]
) -> str:
    """A balanced agent allowed ``tool`` calls it once; returns the task id."""
    monkeypatch.setattr(mock_provider, "_handlers", [scripted((tool, args), "done")])
    agent = await tool_agent(client, autonomy="balanced", tools=[tool])
    task_id = (await run_agent(client, agent["id"], "Go")).json()["task"]["id"]
    await drain(app, app.state.queue)
    return str(task_id)


@pytest.mark.parametrize(
    ("tool", "args", "request_"),
    [
        (
            "github_create_issue",
            {"repo": "me/app", "title": "Agents cannot open issues"},
            ("POST", "/repos/me/app/issues"),
        ),
        (
            "github_add_comment",
            {"repo": "me/app", "number": 3, "body": "Looks good"},
            ("POST", "/repos/me/app/issues/3/comments"),
        ),
        (
            "github_review_pull",
            {"repo": "me/app", "number": 3, "event": "REQUEST_CHANGES", "body": "Fix the test"},
            ("POST", "/repos/me/app/pulls/3/reviews"),
        ),
        (
            "github_rerun_workflow",
            {"repo": "me/app", "run_id": 9, "failed_only": True},
            ("POST", "/repos/me/app/actions/runs/9/rerun-failed-jobs"),
        ),
        (
            "github_api",
            {"method": "GET", "path": "/repos/me/app/labels"},
            ("GET", "/repos/me/app/labels"),
        ),
    ],
)
async def test_these_run_without_the_owners_approval(
    gh_app: FastAPI,
    monkeypatch: pytest.MonkeyPatch,
    tool: str,
    args: dict[str, Any],
    request_: tuple[str, str],
) -> None:
    sent: Sent = []
    monkeypatch.setattr(gh, "TRANSPORT", fake_github(sent))
    async with logged_in_client(gh_app) as client:
        await connect(client, ["me/app"])
        task_id = await run_one(gh_app, client, monkeypatch, tool, args)
    assert await approvals(gh_app, task_id) == []
    [call] = await tool_calls(gh_app, task_id)
    assert call.status == "succeeded", call.result
    assert [(m, p) for m, p, _ in sent] == [request_]


@pytest.mark.parametrize(
    ("tool", "args", "request_"),
    [
        (
            "github_merge_pull",
            {"repo": "me/app", "number": 3, "method": "squash", "expected_head_sha": "abc1234"},
            ("PUT", "/repos/me/app/pulls/3/merge"),
        ),
        (
            "github_api",
            {"method": "POST", "path": "/repos/me/app/labels", "body": {"name": "agent"}},
            ("POST", "/repos/me/app/labels"),
        ),
        (
            "github_api",
            {"method": "DELETE", "path": "/repos/me/app/labels/bug"},
            ("DELETE", "/repos/me/app/labels/bug"),
        ),
    ],
)
async def test_merging_and_api_changes_wait_for_the_owner(
    gh_app: FastAPI,
    monkeypatch: pytest.MonkeyPatch,
    tool: str,
    args: dict[str, Any],
    request_: tuple[str, str],
) -> None:
    sent: Sent = []
    monkeypatch.setattr(gh, "TRANSPORT", fake_github(sent))
    async with logged_in_client(gh_app) as client:
        await connect(client, ["me/app"])
        task_id = await run_one(gh_app, client, monkeypatch, tool, args)
        [card] = await approvals(gh_app, task_id)
        assert card.category == "sensitive" and card.tool_name == tool
        assert sent == []  # nothing reaches GitHub before the owner says yes
        assert (await decide(client, card.id, "approve")).status_code == 200
        await drain(gh_app, gh_app.state.queue)
    assert [(m, p) for m, p, _ in sent] == [request_]
    assert (await tool_calls(gh_app, task_id))[0].status == "succeeded"


@pytest.mark.parametrize(
    ("tool", "args", "allowed"),
    [
        ("github_merge_pull", {"repo": "me/app", "number": 3}, False),
        (
            "github_api",
            {"method": "POST", "path": "/repos/me/app/labels", "body": {"name": "a"}},
            False,
        ),
        ("github_api", {"method": "GET", "path": "/repos/me/app/labels"}, True),
        ("github_create_issue", {"repo": "me/app", "title": "x"}, True),
    ],
)
async def test_full_access_still_waits_for_merges_and_api_changes(
    gh_app: FastAPI,
    monkeypatch: pytest.MonkeyPatch,
    tool: str,
    args: dict[str, Any],
    allowed: bool,
) -> None:
    sent: Sent = []
    monkeypatch.setattr(gh, "TRANSPORT", fake_github(sent))
    monkeypatch.setattr(mock_provider, "_handlers", [scripted((tool, args), "done")])
    async with logged_in_client(gh_app) as client:
        await connect(client, ["me/app"])
        agent = await trusted_agent(client)
        task_id = (await run_agent(client, agent["id"], "Go")).json()["task"]["id"]
        await drain(gh_app, gh_app.state.queue)
    cards = await approvals(gh_app, task_id)
    if allowed:
        assert cards == [] and len(sent) == 1
    else:
        [card] = cards
        assert card.tool_name == tool and card.category == "sensitive"
        assert sent == []  # nothing reaches GitHub before the owner says yes


async def test_a_merge_card_says_where_the_changes_land(gh_app: FastAPI) -> None:
    from app.tools.registry import BUILTIN

    info = BUILTIN["github_merge_pull"].describe({"repo": "me/app", "number": 3})
    assert "target branch" in info.consequences and "deploy" in info.consequences


@pytest.mark.parametrize(
    "path",
    [
        "https://api.github.com/repos/me/app",
        "//evil.example/repos/me/app",
        "repos/me/app",
        "/repos/me/app/../../other/x",
        "/repos/me/app/%2e%2e/%2e%2e/other/x",
        "/repos/me%2fapp/x",
        "/repos/me/app?per_page=1",
        "/repos/me/app#x",
        "/repos/me/app/contents/a\\b",
        "/repos/me/app//x",
        "/repos/me",
    ],
)
def test_github_api_refuses_paths_that_are_not_plain(path: str) -> None:
    with pytest.raises(ScopeError):
        parse_path(path)


def test_github_api_finds_the_repository_of_a_path() -> None:
    assert parse_path("/repos/Me/App/issues/1")[1] == "Me/App"
    assert parse_path("/user/repos")[1] is None


@pytest.mark.parametrize(
    ("tool", "args"),
    [
        ("github_api", {"method": "GET", "path": "/repos/other/secret/contents/x"}),
        ("github_api", {"method": "GET", "path": "/repos/me/app/../../other/secret"}),
        ("github_api", {"method": "GET", "path": "https://api.github.com/repos/me/app"}),
        ("github_api", {"method": "GET", "path": "/repositories/123/contents"}),
        ("github_api", {"method": "GET", "path": "/search/code", "query": {"q": "x"}}),
        ("github_create_issue", {"repo": "other/secret", "title": "x"}),
        ("github_merge_pull", {"repo": "other/secret", "number": 1}),
        ("github_list_workflow_runs", {"repo": "me/app", "branch": "a..b"}),
        ("github_update_issue", {"repo": "me/app", "number": 1}),  # nothing to change
    ],
)
async def test_the_allow_list_and_inputs_are_enforced(
    gh_app: FastAPI, monkeypatch: pytest.MonkeyPatch, tool: str, args: dict[str, Any]
) -> None:
    sent: Sent = []
    monkeypatch.setattr(gh, "TRANSPORT", fake_github(sent))
    async with logged_in_client(gh_app) as client:
        await connect(client, ["me/app"])
        task_id = await run_one(gh_app, client, monkeypatch, tool, args)
    [call] = await tool_calls(gh_app, task_id)
    assert call.status == "denied", (call.status, call.result)
    assert sent == [] and await approvals(gh_app, task_id) == []


async def test_an_empty_allow_list_means_every_repository(
    gh_app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: Sent = []
    monkeypatch.setattr(gh, "TRANSPORT", fake_github(sent))
    args = {"method": "GET", "path": "/repos/other/x/issues"}
    async with logged_in_client(gh_app) as client:
        await connect(client, [])
        task_id = await run_one(gh_app, client, monkeypatch, "github_api", args)
    assert (await tool_calls(gh_app, task_id))[0].status == "succeeded"
    assert sent == [("GET", "/repos/other/x/issues", None)]


async def test_a_job_log_is_its_tail_fetched_without_the_token(
    gh_app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: Sent = []
    monkeypatch.setattr(gh, "TRANSPORT", fake_github(sent))
    args = {"repo": "me/app", "job_id": 5}
    async with logged_in_client(gh_app) as client:
        await connect(client, ["me/app"])
        task_id = await run_one(gh_app, client, monkeypatch, "github_job_log", args)
    [call] = await tool_calls(gh_app, task_id)
    assert call.status == "succeeded", call.result
    result = call.result or ""
    assert result.rstrip().endswith("Error: tests failed")
    assert len(result) <= gh_app.state.settings.tool_output_max_chars


async def test_a_claude_code_task_gets_the_new_tools_over_mcp(
    gh_app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: Sent = []
    monkeypatch.setattr(gh, "TRANSPORT", fake_github(sent))
    monkeypatch.setattr(mock_provider, "_handlers", [scripted("done")])
    settings = gh_app.state.settings
    sessionmaker = gh_app.state.db.sessionmaker
    async with logged_in_client(gh_app) as client:
        await connect(client, ["me/app"])
        agent = await tool_agent(client, autonomy="balanced", tools=NEW)
        task_id = (await run_agent(client, agent["id"], "Go")).json()["task"]["id"]
        await drain(gh_app, gh_app.state.queue)
        async with sessionmaker() as db:
            task = await db.get(Task, uuid.UUID(task_id))
            row = await db.get(Agent, uuid.UUID(agent["id"]))
            access = await gh.access_for(db, settings, row.user_id)
        assert task is not None and row is not None and access is not None and task.run_id
        grant = agent_github.Grant(
            agent_github.TaskKey(row.user_id, task.id, task.run_id), row, access
        )
        assert set(NEW) <= {s.name for s in agent_github.mcp_specs(grant)}
        assert set(NEW) <= agent_github.mcp_names(grant)
        issue = {"repo": "me/app", "title": "From Claude Code"}
        done = await agent_github.call_tool(
            sessionmaker, settings, grant, "github_create_issue", issue
        )
        assert not done.is_error and "#7" in done.content, done.content
        merge = {"repo": "me/app", "number": 3}
        waiting = await agent_github.call_tool(
            sessionmaker, settings, grant, "github_merge_pull", merge
        )
        assert waiting.is_error and "owner's approval" in waiting.content
    assert [(m, p) for m, p, _ in sent] == [("POST", "/repos/me/app/issues")]
