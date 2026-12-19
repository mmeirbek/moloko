"""What both agent CLIs (Codex, Claude Code) share as runs of moloko: their models, a
restart or a pause in the middle of a turn, a stop while the CLI is silent, and the run's time.
"""

from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx
import httpx2
import pytest
from fastapi import FastAPI

from app.models import Task
from app.models.agent import AgentRun
from app.runtimes.cli_run import RESUME_NOTE
from app.workers.recovery import recover
from tests import test_claude_code as cc
from tests import test_codex as cx
from tests.conftest import AppFactory, csrf_headers, drain, logged_in_client, run_agent, set_agent


class WorkerDied(BaseException):
    pass


def _lines(*events: dict[str, Any]) -> bytes:
    return "".join(json.dumps(e) + "\n" for e in events).encode()


async def _task(app: FastAPI, task_id: str) -> tuple[Task, AgentRun]:
    async with app.state.db.sessionmaker() as db:
        task = await db.get(Task, uuid.UUID(task_id))
        assert task is not None and task.run_id is not None
        run = await db.get(AgentRun, task.run_id)
        assert run is not None
    return task, run


def _service(runs: list[dict[str, Any]], streams: list[Any]) -> httpx2.MockTransport:
    """A codex service whose n-th run streams ``streams[n]()``."""

    async def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/v1/models":
            return httpx2.Response(200, json=[{"id": "gpt-6-sol", "name": "GPT-6 Sol"}])
        if request.url.path == "/v1/status":
            return httpx2.Response(200, json={"logged_in": True, "mode": "chatgpt", "version": "v"})
        if request.url.path == "/v1/steer":
            return httpx2.Response(404)
        runs.append(json.loads(request.content))
        return httpx2.Response(200, content=streams[len(runs) - 1]())

    return httpx2.MockTransport(handler)


def _done() -> AsyncIterator[bytes]:
    async def stream() -> AsyncIterator[bytes]:
        yield _lines(*cx.TURN)

    return stream()


# --- a restart or a pause in the middle of a CLI turn ---------------------------------------


async def test_after_a_restart_mid_turn_the_cli_goes_on_in_its_thread_with_a_note(
    app_factory: AppFactory, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The run never marked its turn in flight, so a restart re-queued it and the task was sent
    again: pushes, pull requests and new repositories could happen twice."""

    async def dies() -> AsyncIterator[bytes]:
        yield _lines(
            {"type": "thread.started", "thread_id": "th-9"},
            {"type": "item.completed", "item": cx.COMMAND},
        )
        raise WorkerDied

    runs: list[dict[str, Any]] = []
    app = await cx._codex_app(app_factory, tmp_path, monkeypatch, _service(runs, [dies, _done]))
    async with logged_in_client(app) as client:
        agent = await cx._codex_agent(client)
        task_id = (await run_agent(client, agent["id"], "Запушь фикс")).json()["task"]["id"]
        with pytest.raises(WorkerDied):
            await drain(app, app.state.queue)
        stats = await recover(app.state.db.sessionmaker, app.state.queue)
        assert stats["resumed"] == 1
        await drain(app, app.state.queue)
    task, _ = await _task(app, task_id)
    assert len(runs) == 2
    assert runs[1]["thread_id"] == "th-9" and runs[1]["prompt"] == RESUME_NOTE
    assert "Запушь фикс" not in runs[1]["prompt"]
    assert task.status == "completed"


async def test_without_a_session_to_go_on_in_the_task_waits_for_the_owner(
    app_factory: AppFactory, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def dies() -> AsyncIterator[bytes]:
        raise WorkerDied
        yield b""  # pragma: no cover — an async generator

    runs: list[dict[str, Any]] = []
    app = await cx._codex_app(app_factory, tmp_path, monkeypatch, _service(runs, [dies, _done]))
    async with logged_in_client(app) as client:
        agent = await cx._codex_agent(client)
        task_id = (await run_agent(client, agent["id"], "Создай репозиторий")).json()["task"]["id"]
        with pytest.raises(WorkerDied):
            await drain(app, app.state.queue)
        stats = await recover(app.state.db.sessionmaker, app.state.queue)
        assert stats["needs_decision"] == 1
        task, _ = await _task(app, task_id)
        assert (task.status, task.status_reason) == ("waiting", "unknown_outcome")
        await drain(app, app.state.queue)
        assert len(runs) == 1  # nothing was sent again by itself
        # the owner checked and resumes: the task is sent again, on the owner's word
        resumed = await client.post(
            f"/api/v1/agents/{agent['id']}/resume", headers=await csrf_headers(client)
        )
        assert resumed.status_code == 200, resumed.text
        await drain(app, app.state.queue)
    task, _ = await _task(app, task_id)
    assert len(runs) == 2 and "Создай репозиторий" in runs[1]["prompt"]
    assert task.status == "completed"


async def test_a_pause_reaches_a_silent_cli_and_the_resume_never_repeats_the_task(
    app_factory: AppFactory, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Pause and stop were seen only when the CLI sent an event: a long silent command kept
    the run going. And going on after a pause sent the whole task again."""
    holder: dict[str, Any] = {}
    closed: list[bool] = []

    async def silent() -> AsyncIterator[bytes]:
        try:
            yield _lines({"type": "thread.started", "thread_id": "th-9"})
            async with logged_in_client(holder["app"]) as owner:
                paused = await owner.post(
                    f"/api/v1/agents/{holder['agent']}/pause", headers=await csrf_headers(owner)
                )
                assert paused.status_code == 200, paused.text
            await asyncio.Event().wait()  # a long command: Codex says nothing meanwhile
            yield b""  # pragma: no cover
        finally:
            closed.append(True)

    runs: list[dict[str, Any]] = []
    app = await cx._codex_app(app_factory, tmp_path, monkeypatch, _service(runs, [silent, _done]))
    holder["app"] = app
    async with logged_in_client(app) as client:
        agent = await cx._codex_agent(client)
        holder["agent"] = agent["id"]
        task_id = (await run_agent(client, agent["id"], "Запушь фикс")).json()["task"]["id"]
        async with asyncio.timeout(30):  # a bound for the failure, not a wait
            await drain(app, app.state.queue)
        assert closed == [True]  # the connection was closed: the service ends the turn
        task, _ = await _task(app, task_id)
        assert task.status == "waiting"
        resumed = await client.post(
            f"/api/v1/agents/{agent['id']}/resume", headers=await csrf_headers(client)
        )
        assert resumed.status_code == 200, resumed.text
        await drain(app, app.state.queue)
    task, _ = await _task(app, task_id)
    assert runs[1]["thread_id"] == "th-9" and runs[1]["prompt"] == RESUME_NOTE
    assert task.status == "completed"


async def test_a_stop_reaches_a_silent_claude_code(
    app_factory: AppFactory, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    holder: dict[str, Any] = {}
    closed: list[bool] = []

    async def stream() -> AsyncIterator[bytes]:
        try:
            yield _lines(cc._init())
            async with logged_in_client(holder["app"]) as owner:
                stop = await owner.post(
                    f"/api/v1/tasks/{holder['task']}/cancel", headers=await csrf_headers(owner)
                )
                assert stop.status_code == 200, stop.text
            await asyncio.Event().wait()  # a long silent command
            yield b""  # pragma: no cover
        finally:
            closed.append(True)

    async def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/v1/status":
            return httpx2.Response(200, json=cc.SIGNED_IN)
        return httpx2.Response(200, content=stream())

    app = await cc._app(app_factory, tmp_path, monkeypatch, httpx2.MockTransport(handler))
    holder["app"] = app
    async with logged_in_client(app) as client:
        agent = await cc._agent(client)
        holder["task"] = (await run_agent(client, agent["id"], "Почини")).json()["task"]["id"]
        async with asyncio.timeout(30):
            await drain(app, app.state.queue)
    task, _ = await _task(app, holder["task"])
    assert task.status == "cancelled" and closed == [True]


# --- the run's time -------------------------------------------------------------------------


async def test_the_time_a_cli_ran_is_kept_when_it_is_stopped(
    app_factory: AppFactory, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The time was saved only at the end: each pause or restart gave the run its time back."""
    holder: dict[str, Any] = {}

    async def stream() -> AsyncIterator[bytes]:
        yield _lines(*cc.TURN[:3])  # one command done
        async with logged_in_client(holder["app"]) as owner:
            await owner.post(
                f"/api/v1/agents/{holder['agent']}/pause", headers=await csrf_headers(owner)
            )
        yield _lines(*cc.TURN[3:])

    async def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/v1/status":
            return httpx2.Response(200, json=cc.SIGNED_IN)
        return httpx2.Response(200, content=stream())

    app = await cc._app(app_factory, tmp_path, monkeypatch, httpx2.MockTransport(handler))
    holder["app"] = app
    async with logged_in_client(app) as client:
        agent = await cc._agent(client)
        holder["agent"] = agent["id"]
        task_id = (await run_agent(client, agent["id"], "Почини")).json()["task"]["id"]
        await drain(app, app.state.queue)
    task, run = await _task(app, task_id)
    assert task.status == "waiting"
    assert run.state.get("elapsed_seconds", 0) > 0


# --- the two agents and their models ------------------------------------------------------


async def _models(client: httpx.AsyncClient, *kinds: str) -> dict[str, str]:
    headers = await csrf_headers(client)
    for kind in kinds:
        provider = await client.post(
            "/api/v1/providers", json={"kind": kind, "name": kind}, headers=headers
        )
        assert provider.status_code == 201, provider.text
        await client.post(f"/api/v1/providers/{provider.json()['id']}/sync-models", headers=headers)
    models = (await client.get("/api/v1/models")).json()
    return {m["provider_kind"]: m["id"] for m in models}


async def _codex(client: httpx.AsyncClient) -> dict[str, Any]:
    agents = (await client.get("/api/v1/agents")).json()
    return dict(next(a for a in agents if a["runtime"] == "codex"))


async def test_an_agent_works_only_with_its_own_clis_models(
    app_factory: AppFactory, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = await cx._codex_app(app_factory, tmp_path, monkeypatch, _service([], []))
    async with logged_in_client(app) as client:
        models = await _models(client, "codex", "mock")
        agent = await _codex(client)
        headers = await csrf_headers(client)
        refused = await client.patch(
            f"/api/v1/agents/{agent['id']}",
            json={"model_config_id": models["mock"]},
            headers=headers,
        )
        assert refused.status_code == 409, refused.text
        chosen = await client.patch(
            f"/api/v1/agents/{agent['id']}",
            json={"model_config_id": models["codex"]},
            headers=headers,
        )
        assert chosen.status_code == 200, chosen.text
        assert chosen.json()["model_config_id"] == models["codex"]


async def test_without_full_access_the_cli_never_runs(
    app_factory: AppFactory, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A CLI has its own shell, files and web, whatever allowed_tools and the autonomy level
    say: an agent whose full access was taken away fails honestly, Codex is never called."""
    runs: list[dict[str, Any]] = []
    app = await cx._codex_app(app_factory, tmp_path, monkeypatch, _service(runs, [_done]))
    async with logged_in_client(app) as client:
        await _models(client, "codex")
        agent = await _codex(client)
        await set_agent(client, agent["id"], full_access_since=None)
        task_id = (await run_agent(client, agent["id"], "Почини")).json()["task"]["id"]
        await drain(app, app.state.queue)
    task, _ = await _task(app, task_id)
    assert (task.status, task.error_code) == ("failed", "cli_model_needs_full_access")
    assert runs == []


async def test_a_cli_that_is_not_signed_in_fails_honestly(
    app_factory: AppFactory, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No Codex model: the task fails with what to do — never a mock or another model (the
    mock stands in only on a server with the offline mock switched on and no mock model
    is there either here)."""
    app = await cx._codex_app(app_factory, tmp_path, monkeypatch, _service([], []))
    async with logged_in_client(app) as client:
        agent = await _codex(client)
        task_id = (await run_agent(client, agent["id"], "Почини")).json()["task"]["id"]
        await drain(app, app.state.queue)
    task, _ = await _task(app, task_id)
    assert (task.status, task.error_code) == ("failed", "cli_not_connected")
