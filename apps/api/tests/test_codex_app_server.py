"""Sprint 22: Codex driven through `codex app-server` (JSON-RPC over stdio), and the owner's
notes steering a turn in progress."""

from __future__ import annotations

import json
import sys
import threading
import time
import uuid
from collections.abc import Iterator
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any

import httpx
import httpx2
import pytest
from sqlalchemy import select

from app.codex_service import server
from app.models import Task
from app.models.agent import AgentRun
from app.models.event import AgentEvent
from app.services.tasks import deliver_note
from tests.conftest import AppFactory, drain, logged_in_client, run_agent
from tests.test_codex import TURN, _codex_agent, _codex_app

FAKE = Path(__file__).parent / "fixtures" / "fake_codex_app_server.py"


@pytest.fixture
def app_server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[server.AppServer]:
    monkeypatch.setenv("FAKE_LOG", str(tmp_path / "rpc.log"))
    monkeypatch.setattr(server, "WORKSPACES", tmp_path.resolve())
    proc = server.AppServer([sys.executable, "-I", str(FAKE)])
    yield proc
    proc.stop()


def received(tmp_path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in (tmp_path / "rpc.log").read_text().splitlines()]


def turn(proc: server.AppServer, prompt: str, thread: str | None = None) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    server.run_turn(proc, events.append, prompt, "gpt-6-sol", thread, Path("/w/task1"))
    return events


def test_a_turn_is_read_as_codex_exec_events(app_server: server.AppServer, tmp_path: Path) -> None:
    events = turn(app_server, "ok")
    assert events == [
        {"type": "thread.started", "thread_id": "th-1"},
        {
            "type": "item.completed",
            "item": {
                "type": "command_execution",
                "command": "pytest -q",
                "aggregated_output": "3 passed",
                "exit_code": 0,
            },
        },
        {"type": "item.completed", "item": {"type": "agent_message", "text": "done"}},
        {
            "type": "turn.completed",
            # this turn's tokens: the thread's total minus what it held before the turn
            "usage": {
                "input_tokens": 50,
                "cached_input_tokens": 20,
                "output_tokens": 10,
                "reasoning_output_tokens": 0,
            },
        },
    ]
    sent = received(tmp_path)
    assert [m.get("method") for m in sent[:4]] == [
        "initialize",
        "initialized",
        "thread/start",
        "turn/start",
    ]
    start = sent[2]["params"]
    assert start["approvalPolicy"] == "never" and start["sandbox"] == "danger-full-access"
    assert start["cwd"] == "/w/task1" and start["model"] == "gpt-6-sol"
    # Codex asked for an approval: declined, a run has nobody to ask
    declined = {"id": "srv-1", "error": {"code": -32601, "message": "not supported"}}
    deadline = time.monotonic() + 10
    while declined not in received(tmp_path) and time.monotonic() < deadline:
        time.sleep(0.02)  # the answer reaches the fake on its own time
    assert declined in received(tmp_path)

    # The next prompt resumes the thread in the same long-lived process.
    pid = app_server.proc.pid if app_server.proc else None
    assert turn(app_server, "ok", "th-1")[0] == {"type": "thread.started", "thread_id": "th-1"}
    assert app_server.proc is not None and app_server.proc.pid == pid
    resume = [m for m in received(tmp_path) if m.get("method") == "thread/resume"]
    assert resume[0]["params"]["threadId"] == "th-1"


def test_a_failed_turn_is_turn_failed(app_server: server.AppServer) -> None:
    events = turn(app_server, "fail")
    assert events[-1] == {
        "type": "turn.failed",
        "error": {"message": "unexpected status 401 Unauthorized"},
    }


def test_when_the_backend_goes_away_the_turn_is_interrupted_and_codex_stays(
    app_server: server.AppServer, tmp_path: Path
) -> None:
    def emit(event: dict[str, Any]) -> None:
        if event["type"] == "item.completed":
            raise BrokenPipeError  # a stop or a pause closed the stream

    with pytest.raises(BrokenPipeError):
        server.run_turn(app_server, emit, "hang", None, None, Path("/w"))
    interrupt = [m for m in received(tmp_path) if m.get("method") == "turn/interrupt"]
    assert interrupt[0]["params"] == {"threadId": "th-1", "turnId": "tu-1"}
    assert app_server.alive() and app_server.current is None
    assert turn(app_server, "ok")[-1]["type"] == "turn.completed"  # the next turn still works


def test_the_owners_note_joins_the_turn_in_progress(app_server: server.AppServer) -> None:
    assert not app_server.steer("th-1", "late")  # no turn in progress
    events: list[dict[str, Any]] = []
    worker = threading.Thread(
        target=server.run_turn,
        args=(app_server, events.append, "steer", None, None, Path("/w")),
    )
    worker.start()
    deadline = time.monotonic() + 10
    while app_server.current is None and time.monotonic() < deadline:
        time.sleep(0.01)
    assert not app_server.steer("th-other", "x")  # another thread's turn
    assert app_server.steer("th-1", "use pytest")
    worker.join(10)
    assert {
        "type": "item.completed",
        "item": {"type": "agent_message", "text": "heard: use pytest"},
    } in events
    assert events[-1]["type"] == "turn.completed"


@pytest.fixture
def service(
    app_server: server.AppServer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[str]:
    (tmp_path / "task1").mkdir()
    monkeypatch.setattr(server, "SERVER", app_server)
    monkeypatch.setattr(server, "MODE", "app-server")
    monkeypatch.setattr(server, "TOKEN", "secret-token")
    monkeypatch.setattr(server, "_one_at_a_time", server.SignInLine(tmp_path / "run.lock"))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


def test_the_service_streams_app_server_turns(service: str) -> None:
    auth = {"Authorization": "Bearer secret-token"}
    resp = httpx.post(f"{service}/v1/run", headers=auth, json={"cwd": "task1", "prompt": "ok"})
    events = [json.loads(line) for line in resp.text.splitlines()]
    assert [e["type"] for e in events] == [
        "thread.started",
        "item.completed",
        "item.completed",
        "turn.completed",
        "moloko.exit",
    ]
    assert events[-1]["code"] == 0
    failed = httpx.post(f"{service}/v1/run", headers=auth, json={"cwd": "task1", "prompt": "fail"})
    assert [json.loads(line)["type"] for line in failed.text.splitlines()][-2:] == [
        "turn.failed",
        "moloko.exit",
    ]
    steer = httpx.post(f"{service}/v1/steer", headers=auth, json={"thread_id": "th-1", "text": "x"})
    assert steer.json() == {"steered": False}  # nothing runs now
    assert httpx.post(f"{service}/v1/steer", json={}).status_code == 401
    bad = httpx.post(f"{service}/v1/steer", headers=auth, json={"text": "x"})
    assert bad.status_code == 400


@pytest.mark.parametrize("steers", [True, False])
async def test_a_note_written_while_codex_works_steers_its_turn(
    app_factory: AppFactory, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, steers: bool
) -> None:
    runs: list[dict[str, Any]] = []
    steered: list[dict[str, Any]] = []
    holder: dict[str, Any] = {}

    async def handler(request: httpx2.Request) -> httpx2.Response:
        path = request.url.path
        if path == "/v1/models":
            return httpx2.Response(200, json=[{"id": "gpt-6-sol", "name": "GPT-6 Sol"}])
        if path == "/v1/steer":
            steered.append(json.loads(request.content))
            return httpx2.Response(200, json={"steered": steers})
        runs.append(json.loads(request.content))
        if len(runs) == 1:  # the owner writes while the first turn runs
            async with holder["app"].state.db.sessionmaker() as db:
                task = (await db.execute(select(Task))).scalars().one()
                await deliver_note(db, task, {"text": "Use pytest", "at": "now"})
                await db.commit()
        body = "".join(json.dumps(e) + "\n" for e in TURN)
        return httpx2.Response(200, text=body, headers={"content-type": "application/x-ndjson"})

    app = await _codex_app(app_factory, tmp_path, monkeypatch, httpx2.MockTransport(handler))
    holder["app"] = app
    async with logged_in_client(app) as client:
        agent = await _codex_agent(client)
        task_id = (await run_agent(client, agent["id"], "Почини тесты")).json()["task"]["id"]
        await drain(app, app.state.queue)

    async with app.state.db.sessionmaker() as db:
        task = await db.get(Task, uuid.UUID(task_id))
        assert task is not None and task.status == "completed"
        run = await db.get(AgentRun, task.run_id)
        assert run is not None and run.state["owner_inbox"] == []
        read = (
            await db.execute(
                select(AgentEvent).where(
                    AgentEvent.task_id == task.id, AgentEvent.type == "task.owner_message_read"
                )
            )
        ).scalars()
        assert len(list(read)) == 1
    assert steered and steered[0]["thread_id"] == "th-9" and "Use pytest" in steered[0]["text"]
    if steers:  # it reached the turn in progress: no second turn for it
        assert len(runs) == 1
    else:  # an older service: the note goes as the next turn, in the same thread
        assert len(runs) == 2 and "Use pytest" in runs[1]["prompt"]
        assert runs[1]["thread_id"] == "th-9"


def test_pictures_go_into_the_turn_as_image_inputs(
    app_server: server.AppServer, tmp_path: Path
) -> None:
    images = [{"media_type": "image/jpeg", "data": "/9j/AAAA"}]
    events: list[dict[str, Any]] = []
    server.run_turn(app_server, events.append, "ok", "gpt-6-sol", None, Path("/w/task1"), images)
    assert events[-1]["type"] == "turn.completed"
    [start] = [m for m in received(tmp_path) if m.get("method") == "turn/start"]
    assert start["params"]["input"] == [
        {"type": "text", "text": "ok"},
        {"type": "text", "text": "Picture 1:"},
        {"type": "image", "url": "data:image/jpeg;base64,/9j/AAAA"},
    ]
