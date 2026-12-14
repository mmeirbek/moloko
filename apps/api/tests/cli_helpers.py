"""Test helpers for agents' tasks with Codex or Claude Code: the sandbox runner's per-task
containers (app/sandbox/cli_runs.py) and the services' health answer."""

from __future__ import annotations

import json
from typing import Any

import httpx2
import pytest

from app.sandbox.client import RunnerSandbox

SANDBOX = {"sandbox_url": "http://sandbox.test", "sandbox_runner_token": "s" * 32}


class TaskContainers:
    """The runner's /v1/cli/*: records which task's container was started and stopped."""

    def __init__(self) -> None:
        self.started: list[dict[str, Any]] = []
        self.stopped: list[str] = []

    def handler(self, request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        if request.url.path == "/v1/cli/start":
            self.started.append(body)
            name = f"moloko-cli-{body['kind']}-{body['workspace_id'][:8]}-{len(self.started):08x}"
            return httpx2.Response(200, json={"name": name, "token": "t"})
        self.stopped.append(body["name"])
        return httpx2.Response(200, json={"ok": True})


def task_containers(monkeypatch: pytest.MonkeyPatch) -> TaskContainers:
    fake = TaskContainers()
    original = RunnerSandbox.__init__

    def with_fake(self: Any, settings: Any, transport: Any = None) -> None:
        original(self, settings, httpx2.MockTransport(fake.handler))

    monkeypatch.setattr(RunnerSandbox, "__init__", with_fake)
    return fake


def answering_health(transport: httpx2.MockTransport) -> httpx2.MockTransport:
    """A fake CLI service that also says it is up (a task's container is waited for)."""

    async def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/v1/health":
            return httpx2.Response(200, json={"ok": True})
        return await transport.handle_async_request(request)

    return httpx2.MockTransport(handler)
