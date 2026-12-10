"""What both agent CLIs (Codex, Claude Code) share as runs of moloko: who may use them, a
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
from sqlalchemy import select

from app.models import Agent, Task
from app.models.agent import AgentRun
from app.models.provider import ModelConfig
from app.orchestrator.parts import allowed_pick, cli_agents, owner_agents, owner_models
from app.runtimes.cli_run import RESUME_NOTE
from app.workers.recovery import recover
from tests import test_claude_code as cc
from tests import test_codex as cx
from tests.conftest import AppFactory, csrf_headers, drain, logged_in_client, run_agent
from tests.test_full_access import full_access, full_access_for_all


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


# --- a CLI model only for an agent with full access ----------------------------------------


async def _plain_and_codex_models(client: httpx.AsyncClient) -> tuple[str, str]:
    headers = await csrf_headers(client)
    provider = await client.post(
        "/api/v1/providers", json={"kind": "codex", "name": "Codex (ChatGPT)"}, headers=headers
    )
    assert provider.status_code == 201, provider.text
    await client.post(f"/api/v1/providers/{provider.json()['id']}/sync-models", headers=headers)
    models = (await client.get("/api/v1/models")).json()
    codex = next(m["id"] for m in models if m["provider_kind"] == "codex")
    plain = await client.post(
        "/api/v1/providers", json={"kind": "mock", "name": "Mock"}, headers=headers
    )
    assert plain.status_code == 201, plain.text
    await client.post(f"/api/v1/providers/{plain.json()['id']}/sync-models", headers=headers)
    models = (await client.get("/api/v1/models")).json()
    mock = next(m["id"] for m in models if m["provider_kind"] == "mock")
    return mock, codex


async def test_a_cli_model_works_only_for_an_agent_with_full_access(
    app_factory: AppFactory, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A CLI model gave any agent its own shell, files and web, whatever its allowed tools
    and autonomy level said."""
    runs: list[dict[str, Any]] = []
    app = await cx._codex_app(app_factory, tmp_path, monkeypatch, _service(runs, [_done]))
    async with logged_in_client(app) as client:
        mock, codex = await _plain_and_codex_models(client)
        headers = await csrf_headers(client)
        refused = await client.post(
            "/api/v1/agents", json={"name": "Кодер", "model_config_id": codex}, headers=headers
        )
        assert refused.status_code == 409
        assert refused.json()["error"]["code"] == "cli_model_needs_full_access"
        agent = (
            await client.post(
                "/api/v1/agents", json={"name": "Кодер", "model_config_id": mock}, headers=headers
            )
        ).json()
        to_codex = await client.patch(
            f"/api/v1/agents/{agent['id']}", json={"model_config_id": codex}, headers=headers
        )
        assert to_codex.json()["error"]["code"] == "cli_model_needs_full_access"
        assert (await full_access(client, agent["id"])).status_code == 200
        to_codex = await client.patch(
            f"/api/v1/agents/{agent['id']}", json={"model_config_id": codex}, headers=headers
        )
        assert to_codex.status_code == 200, to_codex.text
        # full access taken away again: the run refuses honestly, Codex is never called
        assert (await full_access(client, agent["id"], enabled=False)).status_code == 200
        task_id = (await run_agent(client, agent["id"], "Почини")).json()["task"]["id"]
        await drain(app, app.state.queue)
    task, _ = await _task(app, task_id)
    assert (task.status, task.error_code) == ("failed", "cli_model_needs_full_access")
    assert runs == []


async def test_the_orchestrator_gives_a_cli_model_only_to_agents_with_full_access(
    app_factory: AppFactory, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = await cx._codex_app(app_factory, tmp_path, monkeypatch, _service([], []))
    async with logged_in_client(app) as client:
        mock, codex = await _plain_and_codex_models(client)
        headers = await csrf_headers(client)
        plain = await client.post(
            "/api/v1/agents", json={"name": "Писатель", "model_config_id": mock}, headers=headers
        )
        trusted = await client.post(
            "/api/v1/agents", json={"name": "Кодер", "model_config_id": mock}, headers=headers
        )
        user_id = None
        async with app.state.db.sessionmaker() as db:
            config = await db.get(ModelConfig, uuid.UUID(codex))
            assert config is not None
            user_id = config.user_id
            roster = await owner_agents(db, user_id)
            listed = await owner_models(db, user_id, 40, await cli_agents(db, user_id, roster))
        assert all("gpt-6-sol" not in name for name in listed)  # nobody may use it
        assert (await full_access(client, trusted.json()["id"])).status_code == 200
        async with app.state.db.sessionmaker() as db:
            roster = await owner_agents(db, user_id)
            listed = await owner_models(db, user_id, 40, await cli_agents(db, user_id, roster))
            [line] = [line for line, model_id in listed.values() if model_id == codex]
            assert line.endswith("runs only for agents with full access: Кодер")
            by_id = {str(a.id): a for a in (await db.execute(select(Agent))).scalars()}
            assert await allowed_pick(db, by_id[plain.json()["id"]], codex) == ""
            assert await allowed_pick(db, by_id[trusted.json()["id"]], codex) == codex
        assert (await full_access_for_all(client)).status_code == 200
        async with app.state.db.sessionmaker() as db:
            assert await cli_agents(db, user_id, roster) == ["*"]
