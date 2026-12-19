"""Claude Code with the owner's Claude subscription (issue #63): the `claude-code` service runs
Anthropic's Claude Code CLI for agents' tasks; an agent whose model is a Claude Code model has its
task done by it, step by step in the task's chat. No real sign-in exists in tests: a fake CLI
(a shell script) stands in for `claude`."""

from __future__ import annotations

import json
import logging
import os
import stat
import threading
import uuid
from collections.abc import AsyncIterator, Iterator
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any

import httpx
import httpx2
import pytest
from fastapi import FastAPI
from sqlalchemy import select

from app.claude_code import client as cc_client
from app.claude_code_service import server
from app.models import Task
from app.models.agent import AgentRun
from app.models.event import AgentEvent
from app.models.provider import Provider
from app.runtimes.claude_code_run import StreamReader, failure
from tests.cli_helpers import SANDBOX, answering_health, task_containers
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
from tests.test_chat_api import read_sse

SECRET = "sk-ant-oat01-" + "s" * 40  # what a real sign-in token looks like


def _init(source: str = "none") -> dict[str, Any]:
    return {"type": "system", "subtype": "init", "session_id": "ses-1", "apiKeySource": source}


def _tool(i: str, name: str, args: dict[str, Any]) -> dict[str, Any]:
    block = {"type": "tool_use", "id": i, "name": name, "input": args}
    return {"type": "assistant", "message": {"content": [block]}}


def _result_of(i: str, text: str, error: bool = False) -> dict[str, Any]:
    block = {"type": "tool_result", "tool_use_id": i, "content": text, "is_error": error}
    return {"type": "user", "message": {"content": [block]}}


def _say(text: str) -> dict[str, Any]:
    return {"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}


DONE = "Готово: тесты проходят."
USAGE = {"input_tokens": 100, "output_tokens": 20, "cache_read_input_tokens": 50}
RESULT = {"type": "result", "is_error": False, "result": DONE, "usage": USAGE}
TURN: list[dict[str, Any]] = [
    _init(),
    _tool("t1", "Bash", {"command": "pytest -q"}),
    _result_of("t1", "3 passed"),
    _tool("t2", "Edit", {"file_path": "a.py", "old_string": "x", "new_string": "y"}),
    _result_of("t2", "ok"),
    _say(DONE),
    RESULT,
    {"type": "moloko.exit", "code": 0, "stderr": ""},
]


# --- the stream ----------------------------------------------------------------------------


def test_each_tool_call_becomes_one_step_when_its_result_comes() -> None:
    reader = StreamReader()
    shown = [item for event in TURN[:-1] for item in reader.feed(event)]
    assert [(what, p.get("kind")) for what, p in shown] == [
        ("step", "command"),
        ("step", "files"),
        ("message", None),
    ]
    command = shown[0][1]
    assert command["title"] == "pytest -q" and command["detail"] == "3 passed"
    assert command["ok"] and command["runtime"] == "claude_code"
    assert shown[1][1]["title"] == "edit a.py"
    assert shown[1][1]["detail"] == "- x\n+ y"  # the change, as a small diff
    assert reader.session_id == "ses-1" and reader.result == RESULT
    # a failed call, a result list of text blocks, an unknown tool, a result nobody asked for
    reader = StreamReader()
    reader.feed(_tool("x", "Grep", {"pattern": "TODO"}))
    [(_, step)] = reader.feed(
        {
            "type": "user",
            "message": {
                "content": [
                    {
                        "type": "tool_result",
                        "tool_use_id": "x",
                        "is_error": True,
                        "content": [{"type": "text", "text": "no such dir"}],
                    }
                ]
            },
        }
    )
    assert step == {
        "runtime": "claude_code",
        "kind": "tool",
        "title": "Grep TODO",
        "detail": "no such dir",
        "ok": False,
    }
    assert reader.feed(_result_of("never-asked", "x")) == []
    assert reader.feed({"type": "assistant", "message": "not a dict"}) == []


def test_errors_are_named_honestly() -> None:
    assert failure("Claude AI usage limit reached|1796250000").kind == "rate_limited"
    assert failure("x", 429).kind == "rate_limited"
    assert failure("Failed to authenticate. API Error: 401 OAuth token", 401).kind == "auth_failed"
    assert failure("Not logged in · Please run /login").kind == "auth_failed"
    assert failure("overloaded").kind == "unavailable"


def test_the_state_the_owner_sees() -> None:
    state = cc_client.state_of
    assert state({"logged_in": False}).state == "not_signed_in"
    assert state({"logged_in": True, "last_check": None}).state == "signed_in"
    ok = {"ok": True, "error": None, "at": 1796240000}
    assert state({"logged_in": True, "last_check": ok}).state == "signed_in"
    refused = {"ok": False, "error": "API Error: 401 OAuth access token is invalid", "at": 1}
    s = state({"logged_in": True, "last_check": refused})
    assert s.state == "expired" and s.error and "401" in s.error and s.checked_at is not None
    other = {"ok": False, "error": "overloaded", "at": 1}
    assert state({"logged_in": True, "last_check": other}).state == "error"


# --- the service, with a fake `claude` -----------------------------------------------------


def _line(event: dict[str, Any]) -> str:
    return "echo '" + json.dumps(event, separators=(",", ":"), ensure_ascii=False) + "'"


FAKE_CLAUDE = "\n".join(
    [
        "#!/bin/sh",
        'D="$CLAUDE_FAKE_DIR"',
        'case "$1" in',
        '  --version) echo "2.1.331 (Claude Code)"; exit 0 ;;',
        '  auth) case "$2" in',
        '    logout) touch "$D/signed-out"; exit 0 ;;',
        '    status) if [ -e "$D/signed-out" ]; then',
        "        " + _line({"loggedIn": False, "authMethod": "none"}) + "; exit 1; fi",
        "      " + _line({"loggedIn": True, "authMethod": "claude.ai"}) + "; exit 0 ;;",
        "  esac ;;",
        "esac",
        'printf \'%s\\n\' "$@" > "$D/args"',
        'env > "$D/env"',
        # whole, once read: a process started ahead is still waiting for its own
        'cat > "$D/stdin.$$"; mv "$D/stdin.$$" "$D/stdin"',
        'pwd > "$D/cwd"',
        'mode=$(cat "$D/mode" 2>/dev/null || echo ok)',
        'case "$mode" in',
        "  apikey) " + _line(_init("ANTHROPIC_API_KEY")) + "; " + _line(RESULT) + "; exit 0 ;;",
        "  expired) "
        + _line(_init())
        + "; "
        + _line(
            {
                "type": "result",
                "is_error": True,
                "api_error_status": 401,
                "result": "Failed to authenticate. API Error: 401 OAuth access token is invalid.",
            }
        )
        + "; exit 1 ;;",
        '  hang) echo $$ > "$D/pid"; ' + _line(_init()) + "; exec sleep 60 ;;",
        "esac",
        *[_line(e) for e in TURN[:-1]],
        f'echo "warning {SECRET} stays hidden" >&2',
        "",
    ]
)


@pytest.fixture
def service(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    fake = tmp_path / "claude"
    fake.write_text(FAKE_CLAUDE)
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    (tmp_path / "ws" / "task1").mkdir(parents=True)
    monkeypatch.setenv("CLAUDE_FAKE_DIR", str(tmp_path))
    # what must never reach the CLI: the service's token and anything that bills the API
    monkeypatch.setenv("CLAUDE_CODE_SERVICE_TOKEN", "secret-token")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-api03-paid")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://elsewhere.example")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "")
    monkeypatch.setattr(server, "CLAUDE", str(fake))
    monkeypatch.setattr(server, "WORKSPACES", (tmp_path / "ws").resolve())
    monkeypatch.setattr(server, "TOKEN", "secret-token")
    monkeypatch.setattr(server, "STATE_FILE", tmp_path / "home" / "moloko-state.json")
    monkeypatch.setattr(server, "_one_at_a_time", server.SignInLine(tmp_path / "run.lock"))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    server.SPARES.clear()


AUTH = {"Authorization": "Bearer secret-token"}


def _run(url: str, **body: Any) -> list[dict[str, Any]]:
    resp = httpx.post(f"{url}/v1/run", headers=AUTH, json={"cwd": "task1", **body}, timeout=30)
    assert resp.status_code == 200, resp.text
    return [json.loads(line) for line in resp.text.splitlines()]


def test_the_service_runs_claude_code_with_the_plan_and_never_an_api_key(
    service: str, tmp_path: Path
) -> None:
    assert httpx.get(f"{service}/v1/health").json() == {"ok": True}
    assert httpx.get(f"{service}/v1/status").status_code == 401  # the token is required
    status = httpx.get(f"{service}/v1/status", headers=AUTH).json()
    assert status["logged_in"] and status["method"] == "claude.ai"
    assert status["version"] == "2.1.331 (Claude Code)"
    escape = httpx.post(f"{service}/v1/run", headers=AUTH, json={"cwd": "../..", "prompt": "x"})
    assert escape.status_code == 400  # only folders of the workspaces

    events = _run(service, prompt="Fix it", model="opus", session_id="ses-0")
    assert [e["type"] for e in events] == [e["type"] for e in TURN]
    assert events[-1]["code"] == 0
    assert SECRET not in events[-1]["stderr"] and "[redacted]" in events[-1]["stderr"]
    args = (tmp_path / "args").read_text().split("\n")
    assert args[:5] == ["-p", "--output-format", "stream-json", "--verbose", "--permission-mode"]
    assert args[5] == "bypassPermissions"  # the owner gave agents full access (2026-11-04)
    assert args[args.index("--setting-sources") + 1] == "user"  # not the repository's settings
    assert args[args.index("--model") + 1] == "opus"
    assert args[args.index("--resume") + 1] == "ses-0"
    assert (tmp_path / "stdin").read_text() == "Fix it"
    assert (tmp_path / "cwd").read_text().strip() == str((tmp_path / "ws" / "task1").resolve())
    env = dict(
        line.split("=", 1) for line in (tmp_path / "env").read_text().splitlines() if "=" in line
    )
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_BASE_URL", "CLAUDE_CODE_SERVICE_TOKEN"):
        assert name not in env
    assert "CLAUDE_CODE_OAUTH_TOKEN" not in env  # empty in .env = the container's own sign-in
    assert env["CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"] == "1"


def test_a_run_that_would_bill_an_api_key_is_stopped(service: str, tmp_path: Path) -> None:
    (tmp_path / "mode").write_text("apikey")
    events = _run(service, prompt="x")
    assert [e["type"] for e in events] == ["moloko.refused", "moloko.exit"]


def test_a_refused_sign_in_is_remembered_as_expired_and_sign_out_works(
    service: str, tmp_path: Path
) -> None:
    (tmp_path / "mode").write_text("expired")
    events = _run(service, prompt="x")
    assert events[-2]["is_error"] and events[-2]["api_error_status"] == 401
    status = httpx.get(f"{service}/v1/status", headers=AUTH).json()
    assert cc_client.state_of(status).state == "expired"
    (tmp_path / "mode").write_text("ok")
    checked = httpx.post(f"{service}/v1/check", headers=AUTH, timeout=30).json()
    assert checked["ok"] and cc_client.state_of(checked).state == "signed_in"
    args = (tmp_path / "args").read_text().split("\n")
    assert args[args.index("--tools") + 1] == ""  # the check is one answer, no tools
    out = httpx.post(f"{service}/v1/logout", headers=AUTH, timeout=30).json()
    assert cc_client.state_of(out).state == "not_signed_in" and out["last_check"] is None


def test_a_stop_ends_claude_code_at_once_and_a_timeout_ends_it_too(
    service: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "mode").write_text("hang")
    with httpx.stream(
        "POST", f"{service}/v1/run", headers=AUTH, json={"cwd": "task1", "prompt": "x"}
    ) as resp:
        first = next(resp.iter_lines())
    assert json.loads(first)["type"] == "system"
    pid = int((tmp_path / "pid").read_text())
    # the next run gets the service only once the stopped one is gone (one run at a time)
    (tmp_path / "mode").write_text("ok")
    assert _run(service, prompt="y", wait_seconds=30)[-1]["code"] == 0
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)

    (tmp_path / "mode").write_text("hang")
    monkeypatch.setattr(server, "TIMEOUT", 1)
    events = _run(service, prompt="z")
    assert [e["type"] for e in events] == ["system", "moloko.exit"]
    assert events[-1]["code"] != 0


def test_a_spoken_answer_comes_from_a_process_started_ahead_and_never_waits_for_a_task(
    service: str, tmp_path: Path
) -> None:
    warm = httpx.post(f"{service}/v1/warm", headers=AUTH, json={"cwd": "task1", "model": "sonnet"})
    assert warm.json() == {"ok": True}
    key = ((tmp_path / "ws" / "task1").resolve(), "sonnet")
    spare = server.SPARES._ready[key][0]
    args = list(spare.args)  # type: ignore[arg-type]
    # one answer, no tools, no session, no thinking first, the text as it is written
    for flag in ("--no-session-persistence", "--include-partial-messages"):
        assert flag in args
    assert args[args.index("--tools") + 1] == ""
    assert args[args.index("--effort") + 1] == "low"
    assert args[args.index("--input-format") + 1] == "stream-json"
    assert args[args.index("--model") + 1] == "sonnet"

    (tmp_path / "mode").write_text("hang")  # an agent's task holds the main line
    with httpx.stream(
        "POST", f"{service}/v1/run", headers=AUTH, json={"cwd": "task1", "prompt": "x"}
    ) as resp:
        next(resp.iter_lines())
        (tmp_path / "mode").write_text("ok")
        events = _run(service, prompt="Привет", model="sonnet", fast=True, wait_seconds=1)
    assert events[-1]["code"] == 0 and spare.poll() is not None  # the one started ahead
    said = json.loads((tmp_path / "stdin").read_text())
    assert said["type"] == "user" and said["client_composed"] is True
    assert said["message"]["content"] == [{"type": "text", "text": "Привет"}]
    assert server.SPARES._ready[key][0] is not spare  # the next one is ready
    # a sign-out ends the processes started with the old sign-in
    httpx.post(f"{service}/v1/logout", headers=AUTH, timeout=30)
    assert key not in server.SPARES._ready


def test_a_spare_nobody_used_is_ended(service: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(server, "SPARE_SECONDS", 0)
    spares = server.Spares()
    cwd = server.WORKSPACES / "task1"
    spares.warm(cwd, None)
    proc, timer = spares._ready[(cwd, None)]
    timer.join()  # the expiry ran: the process is gone and forgotten
    assert proc.poll() is not None and (cwd, None) not in spares._ready


# --- the backend ---------------------------------------------------------------------------


def _fake_service(
    runs: list[dict[str, Any]], replies: list[list[dict[str, Any]]], status: dict[str, Any]
) -> Any:
    def handler(request: httpx2.Request) -> httpx2.Response:
        assert request.headers["authorization"] == "Bearer t"
        if request.url.path in ("/v1/status", "/v1/check", "/v1/logout"):
            return httpx2.Response(200, json=status)
        if request.url.path == "/v1/warm":
            return httpx2.Response(200, json={"ok": True})
        runs.append(json.loads(request.content))
        events = replies[min(len(runs) - 1, len(replies) - 1)]
        body = "".join(json.dumps(e) + "\n" for e in events)
        return httpx2.Response(200, text=body, headers={"content-type": "application/x-ndjson"})

    return httpx2.MockTransport(handler)


SIGNED_IN = {"logged_in": True, "method": "claude.ai", "version": "2.1.331", "last_check": None}


async def _app(
    app_factory: AppFactory, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, transport: Any
) -> FastAPI:
    from app.services.users import UserService

    original = cc_client.ClaudeCodeClient.__init__
    transport = answering_health(transport)

    def with_transport(self: Any, settings: Any, transport_: Any = None) -> None:
        original(self, settings, transport)

    monkeypatch.setattr(cc_client.ClaudeCodeClient, "__init__", with_transport)
    containers = task_containers(monkeypatch)
    app = await app_factory(
        claude_code_url="http://claude-code.test",
        claude_code_service_token="t",
        workspace_root=str(tmp_path / "ws"),
        **SANDBOX,
    )
    app.state.task_containers = containers
    async with app.state.db.sessionmaker() as db:
        await UserService(db).create_owner(OWNER_USERNAME, OWNER_PASSWORD, "Owner")
    app.state.queue = RecordingQueue()
    return app


async def _agent(client: httpx.AsyncClient) -> dict[str, Any]:
    """An agent working with a Claude Code model: it needs full access (check_cli_model)."""
    from tests.test_full_access import full_access_for_all

    assert (await full_access_for_all(client)).status_code == 200
    headers = await csrf_headers(client)
    provider = await client.post(
        "/api/v1/providers", json={"kind": "claude_code", "name": "Claude Code"}, headers=headers
    )
    assert provider.status_code == 201, provider.text
    synced = await client.post(
        f"/api/v1/providers/{provider.json()['id']}/sync-models", headers=headers
    )
    assert synced.json()["added"] == 4, synced.text  # the CLI's aliases
    models = (await client.get("/api/v1/models")).json()
    model = next(m for m in models if m["model"] == "opus")
    agent = await client.post(
        "/api/v1/agents", json={"name": "Кодер", "model_config_id": model["id"]}, headers=headers
    )
    assert agent.status_code == 201, agent.text
    return dict(agent.json())


async def _events(app: FastAPI, task_id: str) -> tuple[Task, AgentRun, list[AgentEvent]]:
    async with app.state.db.sessionmaker() as db:
        task = await db.get(Task, uuid.UUID(task_id))
        assert task is not None and task.run_id is not None
        run = await db.get(AgentRun, task.run_id)
        assert run is not None
        events = list(
            (
                await db.execute(
                    select(AgentEvent).where(AgentEvent.task_id == task.id).order_by(AgentEvent.seq)
                )
            ).scalars()
        )
    return task, run, events


async def test_an_agent_with_a_claude_code_model_has_its_task_done_by_claude_code(
    app_factory: AppFactory, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runs: list[dict[str, Any]] = []
    app = await _app(app_factory, tmp_path, monkeypatch, _fake_service(runs, [TURN], SIGNED_IN))
    async with logged_in_client(app) as client:
        assert "claude_code" in (await client.get("/api/v1/providers/kinds")).json()
        agent = await _agent(client)
        task_id = (await run_agent(client, agent["id"], "Почини тесты")).json()["task"]["id"]
        await drain(app, app.state.queue)
    task, run, events = await _events(app, task_id)
    shown = [
        (e.type, e.payload.get("kind"), e.payload.get("runtime"))
        for e in events
        if e.type in ("agent.codex_step", "agent.message")
    ]
    assert task.status == "completed" and task.result == DONE
    assert shown == [
        ("agent.codex_step", "command", "claude_code"),
        ("agent.codex_step", "files", "claude_code"),
        ("agent.message", None, None),
    ]
    assert run.state["claude_session_id"] == "ses-1"
    assert run.usage["input_tokens"] == 100 and run.usage["output_tokens"] == 20
    [call] = runs
    assert call["model"] == "opus" and call["session_id"] is None
    assert "Почини тесты" in call["prompt"]
    assert (tmp_path / "ws" / call["cwd"]).is_dir()  # the task's own workspace
    # in the task's own container, which sees only that folder, removed after the run
    containers = app.state.task_containers
    assert containers.started == [{"kind": "claude-code", "workspace_id": call["cwd"]}]
    assert len(containers.stopped) == 1


async def test_the_owners_note_continues_the_session_and_a_plan_limit_is_named(
    app_factory: AppFactory, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runs: list[dict[str, Any]] = []
    limit: list[dict[str, Any]] = [
        _init(),
        {"type": "result", "is_error": True, "result": "Claude AI usage limit reached|1796250000"},
        {"type": "moloko.exit", "code": 1, "stderr": ""},
    ]
    transport = _fake_service(runs, [TURN, limit], SIGNED_IN)
    app = await _app(app_factory, tmp_path, monkeypatch, transport)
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
    task, _, _ = await _events(app, task_id)
    assert len(runs) == 2
    assert runs[1]["session_id"] == "ses-1" and "И обнови README" in runs[1]["prompt"]
    assert (task.status, task.error_code) == ("failed", "provider_rate_limited")


@pytest.mark.parametrize(
    ("reply", "error_code"),
    [
        # the service refused a run that would have billed an API key
        ([{"type": "moloko.refused", "message": "API key"}], "provider_auth_failed"),
        # killed at the time limit (or the container went away): no result at all
        ([_init(), {"type": "moloko.exit", "code": -15, "stderr": ""}], "provider_unavailable"),
    ],
)
async def test_a_run_without_an_honest_result_fails(
    app_factory: AppFactory,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    reply: list[dict[str, Any]],
    error_code: str,
) -> None:
    app = await _app(app_factory, tmp_path, monkeypatch, _fake_service([], [reply], SIGNED_IN))
    async with logged_in_client(app) as client:
        agent = await _agent(client)
        task_id = (await run_agent(client, agent["id"], "Почини")).json()["task"]["id"]
        await drain(app, app.state.queue)
    task, _, _ = await _events(app, task_id)
    assert (task.status, task.error_code) == ("failed", error_code)
    assert task.result in (None, "")


async def test_a_stop_leaves_the_stream_and_the_task_is_cancelled(
    app_factory: AppFactory, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    holder: dict[str, Any] = {}
    closed: list[bool] = []

    async def stream() -> AsyncIterator[bytes]:
        try:
            yield (json.dumps(_init()) + "\n").encode()
            # the owner presses «Stop» while Claude Code works
            async with logged_in_client(holder["app"]) as owner:
                stop = await owner.post(
                    f"/api/v1/tasks/{holder['task']}/cancel", headers=await csrf_headers(owner)
                )
                assert stop.status_code == 200, stop.text
            for event in TURN[1:]:
                yield (json.dumps(event) + "\n").encode()
        finally:
            closed.append(True)

    async def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/v1/status":
            return httpx2.Response(200, json=SIGNED_IN)
        return httpx2.Response(200, content=stream())

    app = await _app(app_factory, tmp_path, monkeypatch, httpx2.MockTransport(handler))
    holder["app"] = app
    async with logged_in_client(app) as client:
        agent = await _agent(client)
        holder["task"] = (await run_agent(client, agent["id"], "Почини")).json()["task"]["id"]
        await drain(app, app.state.queue)
    task, _, events = await _events(app, holder["task"])
    assert task.status == "cancelled" and task.result != DONE
    assert not [e for e in events if e.type == "agent.codex_step"]  # nothing after the stop
    assert closed == [True]  # the connection to the service was closed: it ends the CLI


async def test_the_settings_never_see_or_store_a_claude_sign_in(
    app_factory: AppFactory,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    refused = {
        **SIGNED_IN,
        "last_check": {"ok": False, "error": "API Error: 401 OAuth token invalid", "at": 1},
    }
    app = await _app(app_factory, tmp_path, monkeypatch, _fake_service([], [TURN], refused))
    caplog.set_level(logging.DEBUG)
    async with logged_in_client(app) as client:
        status = await client.get("/api/v1/claude-code/status")
        assert status.status_code == 200
        assert status.json()["state"] == "expired"
        assert "claude auth login" in status.json()["login_command"]
        headers = await csrf_headers(client)
        checked = await client.post("/api/v1/claude-code/check", headers=headers)
        assert checked.status_code == 200 and checked.json()["state"] == "expired"
        out = await client.post("/api/v1/claude-code/logout", headers=headers)
        assert out.status_code == 200
        # moloko does not take a Claude token, even through the generic provider form
        pasted = await client.post(
            "/api/v1/providers",
            json={"kind": "claude_code", "name": "Claude", "api_key": SECRET},
            headers=headers,
        )
        assert pasted.status_code == 422 and pasted.json()["error"]["code"] == "sign_in_on_server"
        provider = await client.post(
            "/api/v1/providers", json={"kind": "claude_code", "name": "CC"}, headers=headers
        )
        patched = await client.patch(
            f"/api/v1/providers/{provider.json()['id']}", json={"api_key": SECRET}, headers=headers
        )
        assert patched.status_code == 422
        listed = (await client.get("/api/v1/providers")).text
    assert SECRET not in listed and SECRET not in caplog.text
    async with app.state.db.sessionmaker() as db:
        stored = (await db.execute(select(Provider.api_key_encrypted))).scalars().all()
    assert stored == [None]


def _streamed(*pieces: str) -> list[dict[str, Any]]:
    """A chat answer as Claude Code streams it with --include-partial-messages."""
    start = {"type": "content_block_start", "index": 0, "content_block": {"type": "text"}}
    deltas = [
        {
            "type": "stream_event",
            "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text": p}},
        }
        for p in pieces
    ]
    return [
        _init(),
        {"type": "stream_event", "event": start},
        *deltas,
        _say("".join(pieces)),
        {**RESULT, "result": "".join(pieces)},
        {"type": "moloko.exit", "code": 0, "stderr": ""},
    ]


async def test_a_chat_answer_streams_as_written_and_a_spoken_one_is_fast(
    app_factory: AppFactory, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runs: list[dict[str, Any]] = []
    reply = _streamed("При", "вет!")
    app = await _app(app_factory, tmp_path, monkeypatch, _fake_service(runs, [reply], SIGNED_IN))
    async with logged_in_client(app) as client:
        opus = (await _agent(client))["model_config_id"]
        headers = await csrf_headers(client)
        chat = (
            await client.post("/api/v1/chats", json={"model_config_id": opus}, headers=headers)
        ).json()
        path = f"/api/v1/chats/{chat['id']}/messages"
        for body in ({"content": "привет"}, {"content": "привет", "voice": True}):
            async with client.stream("POST", path, json=body, headers=headers) as resp:
                events = await read_sse(resp)
            # the pieces as written, and the whole message is not added again after them
            assert "".join(d["text"] for n, d in events if n == "message.delta") == "Привет!"
        typed, spoken = runs
        assert typed["partial"] and "fast" not in typed and typed["model"] == "opus"
        assert "own_tools" not in typed  # the chat keeps Claude Code's own tools
        assert spoken["partial"] and spoken["fast"]
        assert spoken["model"] == "sonnet"  # CHAT_VOICE_MODEL
        page = (await client.get(path)).json()["items"]
        assert [m["content"] for m in page if m["role"] == "assistant"] == ["Привет!", "Привет!"]
        warm = f"/api/v1/chats/{chat['id']}/voice/warm"
        warmed = await client.post(warm, json={}, headers=headers)
        assert warmed.json() == {"provider_kind": "claude_code", "model": "sonnet", "warmed": True}


# --- pictures in the chat ------------------------------------------------------------------

CHAT_TURN: list[dict[str, Any]] = [
    _init(),
    _say("Red on the left, blue on the right."),
    RESULT,
    {"type": "moloko.exit", "code": 0, "stderr": ""},
]


def test_pictures_go_to_claude_code_as_image_blocks_of_one_user_message(
    service: str, tmp_path: Path
) -> None:
    """The owner attached a photo: it goes to the model itself, not as a path to a folder."""
    picture = {"media_type": "image/jpeg", "data": "/9j/4AAQ"}
    events = _run(service, prompt="What is in it? @secrets.txt /login", images=[picture, picture])
    assert events[-1]["code"] == 0
    args = (tmp_path / "args").read_text().split("\n")
    assert args[args.index("--input-format") + 1] == "stream-json"
    assert args[args.index("--setting-sources") + 1] == "user"  # the same rules as without
    assert args[args.index("--permission-mode") + 1] == "bypassPermissions"
    [line] = (tmp_path / "stdin").read_text().splitlines()
    message = json.loads(line)
    assert message["type"] == "user" and message["parent_tool_use_id"] is None
    assert message["client_composed"] is True  # no @file expansion, no slash commands
    blocks = message["message"]["content"]
    assert message["message"]["role"] == "user"
    assert [b["type"] for b in blocks] == ["text", "text", "image", "text", "image"]
    assert blocks[0]["text"] == "What is in it? @secrets.txt /login"
    assert blocks[1]["text"] == "Picture 1:" and blocks[3]["text"] == "Picture 2:"
    assert blocks[2]["source"] == {"type": "base64", "media_type": "image/jpeg", "data": "/9j/4AAQ"}
    assert not list((tmp_path / "ws").rglob("*.jp*g"))  # nothing written to the workspaces

    # without pictures the prompt stays plain text
    _run(service, prompt="Hello")
    assert "--input-format" not in (tmp_path / "args").read_text().split("\n")
    assert (tmp_path / "stdin").read_text() == "Hello"


def test_a_run_with_a_bad_picture_is_refused(service: str) -> None:
    for bad in (
        [{"media_type": "image/svg+xml", "data": "PHN2Zz4="}],
        [{"media_type": "image/png", "data": "not base64!"}],
        [{"media_type": "image/png"}],
        "image",
    ):
        resp = httpx.post(
            f"{service}/v1/run", headers=AUTH, json={"cwd": "task1", "prompt": "x", "images": bad}
        )
        assert resp.status_code == 400, bad


async def test_the_chat_sends_claude_code_the_owners_photos_and_keeps_them_on_follow_ups(
    app_factory: AppFactory, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import base64

    from tests.test_chat_api import new_chat
    from tests.test_chat_attachments import png, send, upload

    runs: list[dict[str, Any]] = []
    transport = _fake_service(runs, [CHAT_TURN], SIGNED_IN)
    app = await _app(app_factory, tmp_path, monkeypatch, transport)
    async with logged_in_client(app) as client:
        headers = await csrf_headers(client)
        kind = {"kind": "claude_code", "name": "Claude Code"}
        provider = await client.post("/api/v1/providers", json=kind, headers=headers)
        await client.post(f"/api/v1/providers/{provider.json()['id']}/sync-models", headers=headers)
        models = (await client.get("/api/v1/models")).json()
        sonnet = next(m for m in models if m["model"] == "sonnet")
        chat = await new_chat(client, model_config_id=sonnet["id"])
        first = (await upload(client, chat["id"], "photo.png", png(40, 30))).json()
        status, _ = await send(client, chat["id"], "What is in the photo?", [first["id"]])
        assert status == 200
        with_pictures = [r for r in runs if r.get("images")]
        assert len(with_pictures) == 1
        call = with_pictures[0]
        assert call["model"] == "sonnet" and call["cwd"] == ".claude-code-chat"
        [image] = call["images"]
        assert image["media_type"] == "image/png"
        assert base64.b64decode(image["data"]) == png(40, 30)
        assert "Owner: [attached picture 1: see the images after the text]" in call["prompt"]
        assert "What is in the photo?" in call["prompt"]

        # a follow-up without a new photo still shows the earlier one
        second = (await upload(client, chat["id"], "two.png", png(20, 20, (0, 0, 255)))).json()
        await send(client, chat["id"], "And this one?", [second["id"]])
        await send(client, chat["id"], "What colour was the first?", [])
    last = runs[-1]
    assert "What colour was the first?" in last["prompt"]
    decoded = [base64.b64decode(i["data"]) for i in last["images"]]
    assert decoded == [png(40, 30), png(20, 20, (0, 0, 255))]  # in the order they were sent
    assert last["prompt"].index("picture 1") < last["prompt"].index("picture 2")


def test_a_streamed_chat_answer_and_a_spoken_one_take_pictures_too(
    service: str, tmp_path: Path
) -> None:
    picture = {"media_type": "image/png", "data": "iVBORw0KGgo="}
    events = _run(service, prompt="Что на фото?", images=[picture], partial=True)
    assert events[-1]["code"] == 0
    args = (tmp_path / "args").read_text().split("\n")
    assert "--include-partial-messages" in args
    assert args[args.index("--input-format") + 1] == "stream-json"
    blocks = json.loads((tmp_path / "stdin").read_text())["message"]["content"]
    assert [b["type"] for b in blocks] == ["text", "text", "image"]

    # voice mode: the process started ahead gets the same message, picture and all
    events = _run(service, prompt="Это что?", model="sonnet", images=[picture], fast=True)
    assert events[-1]["code"] == 0
    message = json.loads((tmp_path / "stdin").read_text())
    assert message["client_composed"] is True
    assert message["message"]["content"][0]["text"] == "Это что?"
    assert message["message"]["content"][2]["source"]["data"] == picture["data"]


# --- Claude Code's own tools only in a chat answer ------------------------------------------


async def test_only_a_chat_answer_gets_claude_codes_own_tools(
    app_factory: AppFactory, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The Orchestrator's plan went through Claude Code with its shell: asked to check GitHub,
    it ran `gh auth status` and answered «нет доступа» instead of planning. Only a chat answer
    may use the CLI's own tools; every other request is a plain model reply."""
    from app.providers.base import ChatMessage, ChatRequest
    from app.providers.claude_code_provider import ClaudeCodeProvider

    runs: list[dict[str, Any]] = []
    turn = [_init(), _say("ok"), RESULT, {"type": "moloko.exit", "code": 0, "stderr": ""}]
    app = await _app(app_factory, tmp_path, monkeypatch, _fake_service(runs, [turn], SIGNED_IN))
    provider = ClaudeCodeProvider(app.state.settings)
    asked = (ChatMessage(role="user", content="Проверь доступ к GitHub"),)
    await provider.complete(ChatRequest(model="opus", messages=asked))  # a plan, a summary…
    await provider.complete(ChatRequest(model="opus", messages=asked, chat=True))  # Telegram
    plan, chat = runs
    assert plan["own_tools"] is False
    assert "own_tools" not in chat


def test_a_run_without_own_tools_gets_none(service: str, tmp_path: Path) -> None:
    _run(service, prompt="Plan it", partial=True, own_tools=False)
    args = (tmp_path / "args").read_text().split("\n")
    assert args[args.index("--tools") + 1] == ""
    _run(service, prompt="Hello", partial=True)
    assert "--tools" not in (tmp_path / "args").read_text().split("\n")


def test_a_chat_answer_does_not_wait_behind_an_agents_task_and_keeps_no_transcript(
    service: str, tmp_path: Path
) -> None:
    """An agent's task holds the service for an hour: a chat answer (a provider call) has a
    line of its own, and a run that keeps no session leaves no transcript of the owner's
    chat in the CLI's home."""
    with server._one_at_a_time:  # an agent's task is running
        _run(service, prompt="Привет", partial=True, wait_seconds=1)
        args = (tmp_path / "args").read_text().split("\n")
        assert "--no-session-persistence" in args
        busy = httpx.post(
            f"{service}/v1/run",
            headers=AUTH,
            json={"cwd": "task1", "prompt": "Fix it", "wait_seconds": 1},
            timeout=30,
        )
        assert busy.status_code == 409
    _run(service, prompt="Fix it", session_id="ses-0")  # a task resumes its session
    args = (tmp_path / "args").read_text().split("\n")
    assert "--no-session-persistence" not in args and "--resume" in args


async def test_busy_is_said_as_busy_and_never_retried() -> None:
    from app.providers.base import ProviderError
    from tests.conftest import make_settings

    calls: list[str] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        calls.append(request.url.path)
        return httpx2.Response(409, json={"error": "busy"})

    settings = make_settings(
        claude_code_url="http://claude-code.test", claude_code_service_token="t"
    )
    client = cc_client.ClaudeCodeClient(settings, httpx2.MockTransport(handler))
    with pytest.raises(ProviderError) as caught:
        async for _ in client.run(cwd="chat", prompt="Привет", model=None, session_id=None):
            pass
    assert caught.value.kind == "busy" and not caught.value.retryable
    assert "busy" in caught.value.message
