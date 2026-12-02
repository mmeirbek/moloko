"""Claude Code with the owner's own Claude subscription (service `claude-code`): the service runs
the official CLI, agents' tasks with its models are done by it, its steps show in the task's chat,
the owner's notes continue its session, and a plan limit is named honestly."""

from __future__ import annotations

import json
import stat
import threading
import uuid
from collections.abc import Iterator
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any

import httpx
import httpx2
import pytest
from fastapi import FastAPI
from sqlalchemy import select

from app.claude_code import client as claude_client
from app.claude_service import server
from app.models import Task
from app.models.agent import AgentRun
from app.models.event import AgentEvent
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


def _line(event: dict[str, Any]) -> str:
    return "echo '" + json.dumps(event, separators=(",", ":")) + "'"


RESULT = {
    "type": "result",
    "subtype": "success",
    "is_error": False,
    "result": "Готово: тесты проходят.",
    "session_id": "s-1",
    "usage": {"input_tokens": 100, "output_tokens": 20, "cache_read_input_tokens": 50},
}
TURN: list[dict[str, Any]] = [
    {"type": "system", "subtype": "init", "session_id": "s-1"},
    {
        "type": "assistant",
        "session_id": "s-1",
        "message": {
            "content": [
                {"type": "text", "text": "Запускаю тесты."},
                {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "pytest -q"}},
                {"type": "tool_use", "id": "t2", "name": "TodoWrite", "input": {"todos": []}},
            ]
        },
    },
    {
        "type": "user",
        "message": {
            "content": [
                {"type": "tool_result", "tool_use_id": "t1", "content": "3 passed"},
                {"type": "tool_result", "tool_use_id": "t2", "content": "ok"},
            ]
        },
    },
    {
        "type": "assistant",
        "message": {
            "content": [
                {"type": "tool_use", "id": "t3", "name": "Edit", "input": {"file_path": "a.py"}}
            ]
        },
    },
    {
        "type": "user",
        "message": {"content": [{"type": "tool_result", "tool_use_id": "t3", "is_error": True}]},
    },
    RESULT,
    {"type": "moloko.exit", "code": 0, "stderr": ""},
]

FAKE_CLAUDE = "\n".join(
    [
        "#!/bin/sh",
        'printf \'%s\\n\' "$@" > "$CLAUDE_FAKE_DIR/args"',
        'pwd > "$CLAUDE_FAKE_DIR/cwd"',
        'env > "$CLAUDE_FAKE_DIR/env"',
        'case "$1" in',
        "  auth) "
        + _line(
            {"loggedIn": True, "authMethod": "claude.ai", "loginExpiresAt": "2027-12-01T00:00:00Z"}
        )
        + "; exit 0 ;;",
        '  --version) echo "2.1.334 (Claude Code)"; exit 0 ;;',
        "esac",
        'cat > "$CLAUDE_FAKE_DIR/stdin"',
        _line(TURN[0]),
        _line(RESULT),
        'echo "warning sk-ant-secret1234567890 stays hidden" >&2',
        "",
    ]
)


@pytest.fixture
def claude_server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    fake = tmp_path / "claude"
    fake.write_text(FAKE_CLAUDE)
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    (tmp_path / "ws" / "task1").mkdir(parents=True)
    monkeypatch.setenv("CLAUDE_FAKE_DIR", str(tmp_path))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-must-not-reach-claude")
    monkeypatch.setattr(server, "CLAUDE", str(fake))
    monkeypatch.setattr(server, "WORKSPACES", (tmp_path / "ws").resolve())
    monkeypatch.setattr(server, "TOKEN", "secret-token")
    monkeypatch.setattr(server, "GITHUB_FILE", tmp_path / "home" / "moloko-github.json")
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


def test_the_service_runs_claude_code_and_streams_its_events(
    claude_server: str, tmp_path: Path
) -> None:
    auth = {"Authorization": "Bearer secret-token"}
    assert httpx.get(f"{claude_server}/v1/health").json() == {"ok": True}
    assert httpx.get(f"{claude_server}/v1/status").status_code == 401
    status = httpx.get(f"{claude_server}/v1/status", headers=auth).json()
    assert status == {
        "logged_in": True,
        "mode": "subscription",
        "version": "2.1.334 (Claude Code)",
        "expires_at": "2027-12-01T00:00:00Z",
    }
    escape = httpx.post(
        f"{claude_server}/v1/run", headers=auth, json={"cwd": "../..", "prompt": "x"}
    )
    assert escape.status_code == 400

    resp = httpx.post(
        f"{claude_server}/v1/run",
        headers=auth,
        json={"cwd": "task1", "prompt": "Fix it", "model": "sonnet", "session_id": "s-0"},
    )
    events = [json.loads(line) for line in resp.text.splitlines()]
    assert [e["type"] for e in events] == ["system", "result", "moloko.exit"]
    assert events[-1]["code"] == 0
    assert "sk-ant-secret" not in events[-1]["stderr"] and "[redacted]" in events[-1]["stderr"]
    args = (tmp_path / "args").read_text().split("\n")
    assert args[0] == "-p" and args[args.index("--output-format") + 1] == "stream-json"
    assert args[args.index("--permission-mode") + 1] == "bypassPermissions"
    assert args[args.index("--model") + 1] == "sonnet"
    assert args[args.index("--resume") + 1] == "s-0"
    assert (tmp_path / "cwd").read_text().strip() == str((tmp_path / "ws" / "task1").resolve())
    assert (tmp_path / "stdin").read_text() == "Fix it"
    env = (tmp_path / "env").read_text()
    # An API key would take over from the subscription; the service token is ours.
    assert "ANTHROPIC_API_KEY" not in env and "CLAUDE_CODE_SERVICE_TOKEN" not in env


def _fake_service(runs: list[dict[str, Any]], replies: list[list[dict[str, Any]]]) -> Any:
    def handler(request: httpx2.Request) -> httpx2.Response:
        assert request.headers["authorization"] == "Bearer t"
        if request.url.path == "/v1/status":
            return httpx2.Response(
                200, json={"logged_in": True, "mode": "subscription", "version": "v"}
            )
        if request.url.path == "/v1/github":
            return httpx2.Response(200, json={"ok": True, "github": False})
        runs.append(json.loads(request.content))
        events = replies[min(len(runs) - 1, len(replies) - 1)]
        body = "".join(json.dumps(e) + "\n" for e in events)
        return httpx2.Response(200, text=body, headers={"content-type": "application/x-ndjson"})

    return httpx2.MockTransport(handler)


async def _app(
    app_factory: AppFactory, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, transport: Any
) -> FastAPI:
    from app.services.users import UserService

    original = claude_client.ClaudeCodeClient.__init__

    def with_transport(self: Any, settings: Any, transport_: Any = None) -> None:
        original(self, settings, transport)

    monkeypatch.setattr(claude_client.ClaudeCodeClient, "__init__", with_transport)
    app = await app_factory(
        claude_code_url="http://claude-code.test",
        claude_code_service_token="t",
        claude_code_models="sonnet,opus",
        workspace_root=str(tmp_path / "ws"),
    )
    async with app.state.db.sessionmaker() as db:
        await UserService(db).create_owner(OWNER_USERNAME, OWNER_PASSWORD, "Owner")
    app.state.queue = RecordingQueue()
    return app


async def _agent(client: httpx.AsyncClient) -> dict[str, Any]:
    headers = await csrf_headers(client)
    provider = await client.post(
        "/api/v1/providers", json={"kind": "claude_code", "name": "Claude Code"}, headers=headers
    )
    assert provider.status_code == 201, provider.text
    assert provider.json()["api_key_source"] == "environment"  # signed in on the server
    synced = await client.post(
        f"/api/v1/providers/{provider.json()['id']}/sync-models", headers=headers
    )
    assert synced.json()["added"] == 2, synced.text
    models = (await client.get("/api/v1/models")).json()
    model = next(m for m in models if m["model"] == "sonnet")
    agent = await client.post(
        "/api/v1/agents", json={"name": "Кодер", "model_config_id": model["id"]}, headers=headers
    )
    assert agent.status_code == 201, agent.text
    return dict(agent.json())


async def test_an_agent_with_a_claude_code_model_has_its_task_done_by_claude_code(
    app_factory: AppFactory, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runs: list[dict[str, Any]] = []
    app = await _app(app_factory, tmp_path, monkeypatch, _fake_service(runs, [TURN]))
    async with logged_in_client(app) as client:
        status = (await client.get("/api/v1/claude-code/status")).json()
        assert status["logged_in"] and status["mode"] == "subscription"
        assert "claude auth login" in status["login_command"]
        assert "claude_code" in (await client.get("/api/v1/providers/kinds")).json()
        agent = await _agent(client)
        task_id = (await run_agent(client, agent["id"], "Почини тесты")).json()["task"]["id"]
        await drain(app, app.state.queue)

    async with app.state.db.sessionmaker() as db:
        task = await db.get(Task, uuid.UUID(task_id))
        assert task is not None and task.run_id is not None
        run = await db.get(AgentRun, task.run_id)
        assert run is not None
        shown = [
            (e.type, e.payload.get("kind"), e.payload.get("ok"))
            for e in (
                await db.execute(
                    select(AgentEvent).where(AgentEvent.task_id == task.id).order_by(AgentEvent.seq)
                )
            ).scalars()
            if e.type in ("agent.cli_step", "agent.message")
        ]
    assert task.status == "completed" and task.result == RESULT["result"]
    # its own to-do notes are not a step; a failed edit is shown as failed
    assert shown == [
        ("agent.message", None, None),
        ("agent.cli_step", "command", True),
        ("agent.cli_step", "files", False),
    ]
    assert run.state["claude_session_id"] == "s-1"
    assert run.usage["input_tokens"] == 100 and run.usage["output_tokens"] == 20
    [call] = runs
    assert call["model"] == "sonnet" and call["session_id"] is None
    assert "Почини тесты" in call["prompt"] and (tmp_path / "ws" / call["cwd"]).is_dir()


async def test_the_owners_note_continues_the_session_and_a_plan_limit_is_named(
    app_factory: AppFactory, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runs: list[dict[str, Any]] = []
    limit: list[dict[str, Any]] = [
        {
            "type": "result",
            "subtype": "success",
            "is_error": True,
            "result": "You've hit your session limit · resets 5pm",
            "session_id": "s-1",
            "usage": {},
        },
        {"type": "moloko.exit", "code": 1, "stderr": ""},
    ]
    app = await _app(app_factory, tmp_path, monkeypatch, _fake_service(runs, [TURN, limit]))
    async with logged_in_client(app) as client:
        agent = await _agent(client)
        task_id = (await run_agent(client, agent["id"], "Почини тесты")).json()["task"]["id"]
        resp = await client.post(
            f"/api/v1/tasks/{task_id}/message",
            json={"text": "И обнови README"},
            headers=await csrf_headers(client),
        )
        assert resp.status_code == 200, resp.text
        await drain(app, app.state.queue)
    async with app.state.db.sessionmaker() as db:
        task = await db.get(Task, uuid.UUID(task_id))
        assert task is not None
    assert len(runs) == 2
    assert runs[1]["session_id"] == "s-1" and "И обнови README" in runs[1]["prompt"]
    assert (task.status, task.error_code) == ("failed", "provider_rate_limited")
