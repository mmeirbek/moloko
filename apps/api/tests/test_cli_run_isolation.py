"""An agent's task with Codex or Claude Code runs in its own copy of the CLI service, which
sees only that task's folder (app/sandbox/cli_runs.py); the long-lived services no longer
mount the agents' workspaces at all."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

import httpx2
import pytest
import yaml  # type: ignore[import-untyped]
from pydantic import SecretStr

from app.claude_code_service import server as claude_server
from app.codex_service import server as codex_server
from app.sandbox.base import SandboxUnavailable
from app.sandbox.client import RunnerSandbox
from app.sandbox.docker_api import DockerApi
from app.sandbox.runner import RunnerSettings, create_runner_app
from tests.conftest import make_settings

COMPOSE: dict[str, Any] = yaml.safe_load(
    (Path(__file__).resolve().parents[3] / "docker-compose.yml").read_text()
)
TASK = uuid.UUID("11111111-1111-4111-8111-111111111111")


def test_the_cli_services_do_not_mount_the_agents_workspaces() -> None:
    workspaces = "workspaces:"
    for name in ("codex", "claude-code"):
        mounts = COMPOSE["services"][name].get("volumes") or []
        assert not [m for m in mounts if str(m).startswith(workspaces)], name


def service_inspect(kind: str = "codex", home: str = "/codex-home") -> dict[str, Any]:
    """``docker inspect`` of a running CLI service — as it was before: the whole workspaces
    volume mounted next to its home."""
    return {
        "Id": "svc",
        "Image": "sha256:cli",
        "Config": {
            "Image": f"moloko-{kind}:local",
            "Cmd": ["python", "/opt/moloko/server.py"],
            "Entrypoint": None,
            "User": "app",
            "Env": [
                f"HOME={home}",
                "CODEX_SERVICE_TOKEN=the-service-token",
                "CODEX_WORKSPACES=/codex-home/chat",
                "HTTPS_PROXY=http://egress-cli:3128",
            ],
            "Labels": {"com.docker.compose.project": "moloko"},
        },
        "HostConfig": {"Memory": 4 << 30, "NanoCpus": 4_000_000_000, "PidsLimit": 1024},
        "Mounts": [
            {"Type": "volume", "Name": "moloko_workspaces", "Destination": "/data/workspaces"},
            {"Type": "volume", "Name": "moloko_codex-home", "Destination": home},
        ],
        "NetworkSettings": {"Networks": {"moloko_codex-rpc": {}, "moloko_codex-egress": {}}},
    }


class Docker:
    """The runner's Docker API: one running service, records what is created and removed."""

    def __init__(self, service: dict[str, Any]) -> None:
        self.service = service
        self.created: list[tuple[str, dict[str, Any]]] = []
        self.removed: list[str] = []
        self.labels: dict[str, dict[str, str]] = {}

    def handler(self, request: httpx2.Request) -> httpx2.Response:
        path, method = request.url.path.removeprefix("/v1.45"), request.method
        if method == "GET" and path == "/containers/json":
            filters = json.loads(request.url.params["filters"])
            assert "com.docker.compose.service=codex" in filters["label"]
            return httpx2.Response(200, json=[{"Id": "svc"}])
        if method == "GET" and path == "/containers/svc/json":
            return httpx2.Response(200, json=self.service)
        if method == "GET" and path.endswith("/json"):  # the runner itself, or a task's copy
            name = path.split("/")[2]
            labels = self.labels.get(name, {"com.docker.compose.project": "moloko"})
            return httpx2.Response(200, json={"Config": {"Labels": labels}})
        if method == "POST" and path == "/containers/create":
            name = request.url.params["name"]
            spec = json.loads(request.content)
            self.created.append((name, spec))
            self.labels[name] = spec["Labels"]
            return httpx2.Response(201, json={"Id": name})
        if method == "POST" and path.endswith("/start"):
            return httpx2.Response(204)
        if method == "DELETE":
            self.removed.append(path.split("/")[2])
            return httpx2.Response(204)
        return httpx2.Response(404, json={"message": f"unexpected {method} {path}"})


def sandbox(docker: Docker, token: str = "t" * 32) -> RunnerSandbox:
    runner = create_runner_app(
        RunnerSettings(sandbox_runner_token=SecretStr("t" * 32)),
        DockerApi("/nowhere", transport=httpx2.MockTransport(docker.handler)),
    )
    settings = make_settings(
        sandbox_url="http://sandbox:8090", sandbox_runner_token=SecretStr(token)
    )
    return RunnerSandbox(settings, transport=httpx2.ASGITransport(app=runner))


async def test_a_tasks_container_sees_only_its_own_folder_and_the_sign_in() -> None:
    docker = Docker(service_inspect())
    name, token = await sandbox(docker).start_cli("codex", TASK)
    [(created, spec)] = docker.created
    assert created == name and name.startswith("moloko-cli-codex-")
    mounts = spec["HostConfig"]["Mounts"]
    assert mounts == [
        {
            "Type": "volume",
            "Source": "moloko_codex-home",
            "Target": "/codex-home",
            "ReadOnly": False,
        },
        {
            "Type": "volume",
            "Source": "moloko_workspaces",
            "Target": f"/data/workspaces/{TASK}",
            "VolumeOptions": {"Subpath": str(TASK), "NoCopy": True},
        },
    ]
    env = spec["Env"]
    assert f"CODEX_SERVICE_TOKEN={token}" in env and "the-service-token" not in str(env)
    assert "CODEX_WORKSPACES=/data/workspaces" in env
    assert "HTTPS_PROXY=http://egress-cli:3128" in env  # the service's way out, as it is
    host = spec["HostConfig"]
    assert host["ReadonlyRootfs"] and host["CapDrop"] == ["ALL"] and host["AutoRemove"]
    assert host["SecurityOpt"] == ["no-new-privileges:true"] and not host["Privileged"]
    assert (host["Memory"], host["NanoCpus"], host["PidsLimit"]) == (4 << 30, 4_000_000_000, 1024)
    assert set(spec["NetworkingConfig"]["EndpointsConfig"]) == {
        "moloko_codex-rpc",
        "moloko_codex-egress",
    }
    assert spec["Image"] == "sha256:cli"


async def test_only_a_tasks_container_can_be_stopped_and_only_with_the_token() -> None:
    docker = Docker(service_inspect())
    name, _ = await sandbox(docker).start_cli("codex", TASK)
    with pytest.raises(SandboxUnavailable):
        await sandbox(docker, token="x" * 32).start_cli("codex", TASK)
    await sandbox(docker).stop_cli(name)
    assert docker.removed == [name]
    docker.labels["moloko-cli-codex-22222222-deadbeef"] = {"com.docker.compose.service": "db"}
    with pytest.raises(SandboxUnavailable):  # named like one, but not a task's container
        await sandbox(docker).stop_cli("moloko-cli-codex-22222222-deadbeef")
    with pytest.raises(SandboxUnavailable):  # not even named like one
        await sandbox(docker).stop_cli("moloko-postgres-1")
    assert docker.removed == [name]


@pytest.mark.parametrize("server", [codex_server, claude_server])
def test_one_run_at_a_time_holds_across_containers_sharing_the_sign_in(
    server: Any, tmp_path: Path
) -> None:
    """Two containers share one home volume: the second waits for the first's run."""
    here, there = server.SignInLine(tmp_path / "run.lock"), server.SignInLine(tmp_path / "run.lock")
    assert here.acquire(timeout=0)
    assert not there.acquire(timeout=0)
    here.release()
    assert there.acquire(timeout=0)
    there.release()
