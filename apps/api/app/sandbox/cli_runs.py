"""Per-task containers of the Codex and Claude Code services (runner side).

An agent's task with a Codex or Claude Code model runs in its own short-lived copy of the
service container: the same image, command, user, limits, networks and sign-in, but with only
that task's folder of the workspaces volume mounted, so a prompt injection read by the CLI
cannot see another task's files. The long-lived services keep only the chat calls and never
mount the workspaces volume.

The copy never gets the service's home: its home is an empty tmpfs, so nothing a task writes
there (hooks, MCP servers, instructions, skills, CLI config) is loaded by a later task or a
chat. From the home volume it gets two files only: the sign-in, which the CLI refreshes (the
server copies it in and every refresh back: ``SignInCopy``), and the lock of ``SignInLine``.
The task's CLI sessions (resumed after a pause or a worker restart) live in a folder of its
own next to the task's folder (``SESSIONS``), which no other task or chat reads.

The copy is made from the running service container itself (found by its compose labels in
the runner's own compose project), so nothing about it is configured twice. It gets a fresh
service token of its own, ends itself when idle (``*_IDLE_EXIT_SECONDS``) and is removed by
Docker when it ends (``AutoRemove``), also when the worker that started it is gone.
"""

from __future__ import annotations

import re
import secrets
import socket
import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.sandbox.docker_api import DockerApi, DockerError

LABEL = "moloko.sandbox"
WORKSPACES = "/data/workspaces"
CliKind = Literal["codex", "claude-code"]
# The task's CLI sessions: <workspaces>/.cli-sessions/<workspace id>, made by the worker,
# mounted at /sessions (the servers link the CLI's session folder there).
SESSIONS = ".cli-sessions"
# The sign-in file in the CLI's home, mounted alone at /sign-in/<name> (the servers' SIGN_IN).
SIGN_IN: dict[str, str] = {"codex": "auth.json", "claude-code": ".claude/.credentials.json"}
LOCK = "moloko-run.lock"  # SignInLine's file in the home


# The services' settings are named alike: CODEX_SERVICE_TOKEN, CLAUDE_CODE_SERVICE_TOKEN…
ENV_PREFIX: dict[str, str] = {"codex": "CODEX", "claude-code": "CLAUDE_CODE"}
NAME = re.compile(r"^moloko-cli-(codex|claude-code)-[0-9a-f]{8}-[0-9a-f]{8}$")


class CliStart(BaseModel):
    model_config = {"extra": "forbid"}

    kind: CliKind
    workspace_id: uuid.UUID


class CliStarted(BaseModel):
    name: str
    token: str


class CliStop(BaseModel):
    model_config = {"extra": "forbid"}

    name: str = Field(pattern=NAME.pattern)


class ServiceMissing(DockerError):
    """The long-lived service to copy is not running."""


def subpath_mount(volume: str | None, subpath: str, target: str) -> dict[str, Any]:
    return {
        "Type": "volume",
        "Source": volume,
        "Target": target,
        "VolumeOptions": {"Subpath": subpath, "NoCopy": True},
    }


def workspaces_mount(
    subpath: str, target: str, volume: str | None, host_path: str | None
) -> dict[str, Any]:
    """A folder of the workspaces volume (or of its host folder in development)."""
    if host_path:
        return {"Type": "bind", "Source": f"{host_path.rstrip('/')}/{subpath}", "Target": target}
    return subpath_mount(volume, subpath, target)


def service_home(service: dict[str, Any]) -> tuple[str, str] | None:
    """The CLI's home and the volume mounted there."""
    env = (service.get("Config") or {}).get("Env") or []
    home = next((e.split("=", 1)[1] for e in env if e.startswith("HOME=")), None)
    for m in service.get("Mounts") or []:
        if home and m.get("Type") == "volume" and m.get("Destination") == home:
            return home, str(m["Name"])
    return None


def cli_run_spec(
    service: dict[str, Any],
    kind: CliKind,
    workspace_id: uuid.UUID,
    token: str,
    *,
    workspaces_volume: str | None,
    workspaces_host_path: str | None,
    idle_seconds: int,
    signed_in: bool,
) -> dict[str, Any]:
    """The task's container, from ``docker inspect`` of the running service. ``signed_in``:
    the sign-in file exists (not with a token in the environment, or before signing in)."""
    config, host = service.get("Config") or {}, service.get("HostConfig") or {}
    own = {
        f"{ENV_PREFIX[kind]}_SERVICE_TOKEN": token,
        f"{ENV_PREFIX[kind]}_WORKSPACES": WORKSPACES,
        f"{ENV_PREFIX[kind]}_IDLE_EXIT_SECONDS": str(idle_seconds),
    }
    env = [e for e in config.get("Env") or [] if e.split("=", 1)[0] not in own]
    env += [f"{key}={value}" for key, value in own.items()]
    found = service_home(service)
    if found is None:
        raise ServiceMissing(f"the {kind} service has no home volume to share")
    home, volume = found
    # Never the home volume itself: a task (open internet, prompt injection) could plant config
    # there that every later task and chat would load. Only these two files of it, writable.
    mounts = [subpath_mount(volume, LOCK, f"{home}/{LOCK}")]
    if signed_in:
        name = SIGN_IN[kind]
        mounts.append(subpath_mount(volume, name, f"/sign-in/{name.rsplit('/', 1)[-1]}"))
    ws = str(workspace_id)
    mounts.append(
        workspaces_mount(ws, f"{WORKSPACES}/{ws}", workspaces_volume, workspaces_host_path)
    )
    mounts.append(
        workspaces_mount(f"{SESSIONS}/{ws}", "/sessions", workspaces_volume, workspaces_host_path)
    )
    tmpfs = dict(host.get("Tmpfs") or {"/tmp": "rw,nosuid,nodev,size=1g"})  # noqa: S108
    tmpfs[home] = "rw,exec,nosuid,nodev,size=1g,mode=1777"  # the CLI's own, gone at the end
    networks = list((service.get("NetworkSettings") or {}).get("Networks") or {})
    if not networks:
        raise ServiceMissing(f"the {kind} service is on no network")
    return {
        "Image": service["Image"],  # the very image the service runs
        "Cmd": config.get("Cmd"),
        "Entrypoint": config.get("Entrypoint"),
        "User": config.get("User") or "",
        "WorkingDir": f"{WORKSPACES}/{workspace_id}",
        "Env": env,
        "Labels": {
            LABEL: "1",
            f"{LABEL}.kind": f"cli-{kind}",
            f"{LABEL}.workspace": str(workspace_id),
        },
        "HostConfig": {
            "NetworkMode": networks[0],
            "Memory": host.get("Memory") or 0,
            "MemorySwap": host.get("MemorySwap") or host.get("Memory") or 0,
            "NanoCpus": host.get("NanoCpus") or 0,
            "PidsLimit": host.get("PidsLimit") or 1024,
            "ReadonlyRootfs": True,
            "CapDrop": ["ALL"],
            "SecurityOpt": ["no-new-privileges:true"],
            "Privileged": False,
            "Init": True,
            "IpcMode": "private",
            "Tmpfs": tmpfs,
            "Mounts": mounts,
            "AutoRemove": True,
            "LogConfig": {"Type": "json-file", "Config": {"max-size": "1m"}},
        },
        "NetworkingConfig": {"EndpointsConfig": {net: {} for net in networks}},
    }


class CliRuns:
    def __init__(
        self,
        docker: DockerApi,
        *,
        workspaces_volume: str | None,
        workspaces_host_path: str | None,
        idle_seconds: int,
    ) -> None:
        self.docker = docker
        self.workspaces_volume = workspaces_volume
        self.workspaces_host_path = workspaces_host_path
        self.idle_seconds = idle_seconds

    async def _service(self, kind: CliKind) -> dict[str, Any]:
        """The running service container of this compose project."""
        me = await self.docker.inspect(socket.gethostname())
        project = ((me.get("Config") or {}).get("Labels") or {}).get("com.docker.compose.project")
        if not project:
            raise ServiceMissing("the sandbox runner is not part of a compose project")
        found = await self.docker.containers(
            {
                "label": [
                    f"com.docker.compose.project={project}",
                    f"com.docker.compose.service={kind}",
                ],
                "status": ["running"],
            }
        )
        if not found:
            raise ServiceMissing(f"the {kind} service is not running")
        return await self.docker.inspect(str(found[0]["Id"]))

    async def start(self, req: CliStart) -> CliStarted:
        service = await self._service(req.kind)
        found = service_home(service)
        if found is None:
            raise ServiceMissing(f"the {req.kind} service has no home volume to share")
        home = found[0]
        if not await self.docker.path_exists(str(service["Id"]), f"{home}/{LOCK}"):
            raise ServiceMissing(f"the {req.kind} service is still starting")
        signed_in = await self.docker.path_exists(str(service["Id"]), f"{home}/{SIGN_IN[req.kind]}")
        token = secrets.token_urlsafe(32)
        spec = cli_run_spec(
            service,
            req.kind,
            req.workspace_id,
            token,
            workspaces_volume=self.workspaces_volume,
            workspaces_host_path=self.workspaces_host_path,
            idle_seconds=self.idle_seconds,
            signed_in=signed_in,
        )
        name = f"moloko-cli-{req.kind}-{str(req.workspace_id)[:8]}-{secrets.token_hex(4)}"
        cid = await self.docker.create(name, spec)
        try:
            await self.docker.start(cid)
        except DockerError:
            await self.docker.remove(cid)
            raise
        return CliStarted(name=name, token=token)

    async def stop(self, req: CliStop) -> None:
        """Ends a task's container — only one of these, never another container."""
        try:
            info = await self.docker.inspect(req.name)
        except DockerError:
            return  # already gone (it ended itself and Docker removed it)
        labels = (info.get("Config") or {}).get("Labels") or {}
        if not str(labels.get(f"{LABEL}.kind", "")).startswith("cli-"):
            raise DockerError("not a task container")
        await self.docker.remove(req.name)
