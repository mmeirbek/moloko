"""moloko's git proxy for agents' tasks that Claude Code runs (``services/agent_github.py``).

The claude-code service points ``git`` in the CLI's shell here: ``https://github.com/OWNER/REPO``
becomes ``AGENT_GIT_URL/github.com/OWNER/REPO`` and every request carries the task's key
(``Authorization: Bearer mgt_…``, ``http.<url>.extraHeader``). This adds the owner's GitHub token
on the way to github.com and passes git's smart HTTP protocol through:

* ``info/refs`` and ``git-upload-pack`` (clone, fetch, pull): with the token for the
  repositories the owner allowed, while the task runs; any other repository is fetched without
  the token, so public ones still clone and private ones stay closed;
* ``git-receive-pack`` (push): the ref updates are read from the head of the request and go
  through the approval gate first — the agent's permissions, an approval card for this exact
  push or a standing approval for the repository. Refused or still waiting, git gets
  ``! [remote rejected] … (reason)``, the way a server hook answers. Branches only; deleting a
  branch is refused.

Bearer-only like the chat's MCP (never the session cookie), so CSRF does not apply
(core/middleware.py). Errors are ``text/plain``: git shows them as ``remote: moloko: …``."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Annotated

import httpx2
from fastapi import APIRouter, Header, Query, Request
from fastapi.responses import PlainTextResponse, Response, StreamingResponse
from starlette.background import BackgroundTask

from app.api.deps import SettingsDep, get_database
from app.integrations import github as gh
from app.integrations import github_git as git
from app.services import agent_github
from app.services.audit import AuditService

router = APIRouter(prefix="/git", tags=["agents"])
REPO_PATH = "/github.com/{owner}/{name}"


def _refuse(message: str, status: int = 403) -> PlainTextResponse:
    return PlainTextResponse(f"moloko: {message}\n", status_code=status)


@dataclass
class Opened:
    grant: agent_github.Grant
    repo: str
    allowed: bool  # in the owner's allow-list: the token goes along

    @property
    def token(self) -> str | None:
        return self.grant.access.token if self.allowed else None


async def _open(
    request: Request, settings: SettingsDep, authorization: str | None, owner: str, name: str
) -> Opened | PlainTextResponse:
    """The task's grant for this repository, or the refusal git shows."""
    raw = (authorization or "").removeprefix("Bearer ").strip()
    key = agent_github.read_key(settings, raw) if raw else None
    if key is None:
        # 401 like every route without its credential (git then gives up: no prompts)
        return _refuse(
            "this task's git key is missing, forged or expired. Use the plain "
            "https://github.com/OWNER/REPO URL in this task; never a token.",
            401,
        )
    repo = f"{owner}/{name.removesuffix('.git')}"
    if not gh.REPO_RE.match(repo):
        return _refuse("repository must be github.com/OWNER/REPO", 400)
    async with get_database(request).sessionmaker() as db:
        try:
            grant = await agent_github.grant_for(db, settings, key)
        except agent_github.Refused as exc:
            return _refuse(str(exc))
    return Opened(grant, repo, grant.access.repo_allowed(repo))


def _not_allowed(repo: str) -> str:
    return f"{repo} is not in the repositories the owner allowed moloko to use"


async def _audit(request: Request, opened: Opened, service: str) -> None:
    grant = opened.grant
    async with get_database(request).sessionmaker() as db:
        await AuditService(db).record(
            "agent.git",
            "success",
            actor_type="agent",
            actor_id=grant.agent.id,
            user_id=grant.key.user_id,
            resource_type="github",
            resource_id=opened.repo,
            details={
                "service": service,
                "task_id": str(grant.key.task_id),
                "allowed": opened.allowed,
            },
        )
        await db.commit()


async def _relay(
    request: Request,
    settings: SettingsDep,
    opened: Opened,
    method: str,
    path: str,
    content: AsyncIterator[bytes] | bytes | None = None,
    params: dict[str, str] | None = None,
) -> Response:
    """One request to github.com with the token, its answer streamed back to git."""
    client = git.client(settings)
    upstream = client.build_request(
        method,
        path,
        params=params,
        content=content,
        headers=git.upstream_headers(opened.token, dict(request.headers)),
    )
    try:
        answer = await client.send(upstream, stream=True)
    except httpx2.HTTPError:
        await client.aclose()
        return _refuse("GitHub cannot be reached right now", 502)
    if answer.status_code >= 300:
        await answer.aclose()
        await client.aclose()
        if not opened.allowed and answer.status_code in (401, 403, 404):
            return _refuse(f"{_not_allowed(opened.repo)} (and it is not public)")
        refused = git.upstream_refusal(answer.status_code)
        return _refuse(refused or f"GitHub answered HTTP {answer.status_code}")

    async def close() -> None:
        await answer.aclose()
        await client.aclose()

    headers = {k: v for k, v in answer.headers.items() if k.lower() in git.RESPONSE_HEADERS}
    return StreamingResponse(
        answer.aiter_bytes(),
        status_code=answer.status_code,
        headers=headers,
        background=BackgroundTask(close),
    )


@router.get(REPO_PATH + "/info/refs", summary="git proxy: refs (clone, fetch, push)")
async def info_refs(
    owner: str,
    name: str,
    request: Request,
    settings: SettingsDep,
    service: Annotated[str, Query()] = "",
    authorization: Annotated[str | None, Header()] = None,
) -> Response:
    opened = await _open(request, settings, authorization, owner, name)
    if isinstance(opened, Response):
        return opened
    if service not in git.SERVICES:
        return _refuse("only git's smart HTTP protocol is served here")
    if service == "git-receive-pack" and not opened.allowed:
        return _refuse(_not_allowed(opened.repo))
    await _audit(request, opened, service)
    path = f"/{opened.repo}.git/info/refs"
    return await _relay(request, settings, opened, "GET", path, params={"service": service})


@router.post(REPO_PATH + "/git-upload-pack", summary="git proxy: clone and fetch")
async def upload_pack(
    owner: str,
    name: str,
    request: Request,
    settings: SettingsDep,
    authorization: Annotated[str | None, Header()] = None,
) -> Response:
    opened = await _open(request, settings, authorization, owner, name)
    if isinstance(opened, Response):
        return opened
    path = f"/{opened.repo}.git/git-upload-pack"
    return await _relay(request, settings, opened, "POST", path, request.stream())


async def _drain(stream: AsyncIterator[bytes]) -> None:
    async for _ in stream:
        pass


@router.post(REPO_PATH + "/git-receive-pack", summary="git proxy: push (with approval)")
async def receive_pack(
    owner: str,
    name: str,
    request: Request,
    settings: SettingsDep,
    authorization: Annotated[str | None, Header()] = None,
) -> Response:
    opened = await _open(request, settings, authorization, owner, name)
    if isinstance(opened, Response):
        return opened
    if not opened.allowed:
        return _refuse(_not_allowed(opened.repo))
    grant, repo = opened.grant, opened.repo
    if request.headers.get("content-encoding"):
        return _refuse("a compressed push is not supported", 400)
    stream = request.stream()
    head = b""
    found: git.Commands | None = None
    try:
        async for chunk in stream:
            head += chunk
            found = git.read_commands(head)
            if found is not None or len(head) > git.COMMANDS_MAX_BYTES:
                break
    except git.ProtocolError as exc:
        return _refuse(str(exc), 400)
    if found is None:
        return _refuse("not a git push", 400)

    def answer(reason: str) -> Response:
        return Response(
            git.refusal(found, reason),
            media_type="application/x-git-receive-pack-result",
            headers={"Cache-Control": "no-cache"},
        )

    async def rest() -> AsyncIterator[bytes]:
        yield head
        async for chunk in stream:
            yield chunk

    path = f"/{repo}.git/git-receive-pack"
    if not found.commands:  # git's probe before a large push: changes nothing
        return await _relay(request, settings, opened, "POST", path, rest())
    branches: dict[str, str] = {}
    for command in found.commands:
        if not command.ref.startswith("refs/heads/"):
            await _drain(stream)
            return answer("only branches can be pushed through moloko (no tags or other refs)")
        if command.new == git.ZERO:
            await _drain(stream)
            return answer("deleting a branch is not allowed through moloko")
        branches[command.ref.removeprefix("refs/heads/")] = command.new
    sessionmaker = get_database(request).sessionmaker
    decided = await agent_github.gate(
        grant,
        settings,
        sessionmaker,
        agent_github.PUSH,
        {"repo": repo, "branches": branches},
        wait_seconds=settings.agent_git_approval_wait_seconds,
    )
    if decided.outcome != "allow":
        await _drain(stream)
        return answer(decided.message)
    await _audit(request, opened, "git-receive-pack")
    client = git.client(settings)
    try:
        upstream = await client.post(
            path,
            content=rest(),
            headers=git.upstream_headers(grant.access.token, dict(request.headers)),
        )
    except httpx2.HTTPError:
        await agent_github.finish(sessionmaker, grant, decided.call_id, False, "unreachable")
        return answer("GitHub cannot be reached right now")
    finally:
        await client.aclose()
    refused = git.upstream_refusal(upstream.status_code)
    ok = upstream.status_code == 200 and git.pushed(upstream.content)
    summary = ", ".join(f"{b} → {sha[:10]}" for b, sha in branches.items())
    await agent_github.finish(
        sessionmaker,
        grant,
        decided.call_id,
        ok,
        f"Pushed to {repo}: {summary}." if ok else f"GitHub did not take the push to {repo}.",
    )
    if refused or upstream.status_code != 200:
        return answer(refused or f"GitHub answered HTTP {upstream.status_code}")
    return Response(
        upstream.content,
        media_type=upstream.headers.get("content-type", "application/x-git-receive-pack-result"),
        headers={"Cache-Control": "no-cache"},
    )
